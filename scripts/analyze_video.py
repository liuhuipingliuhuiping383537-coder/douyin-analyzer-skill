#!/usr/bin/env python3
"""
抖音视频分析一体化脚本
功能：通过 TikHub API 下载抖音视频，再用火山引擎豆包 AI 进行多模态分析
用法：python3 analyze_video.py <抖音视频URL> [--output-dir /path/to/dir]
"""

import sys
import os
import json
import time
import argparse
import requests
import subprocess
import base64
import tempfile
import shutil
from pathlib import Path
from typing import Optional


# ============================================================
# 配置区（通过环境变量注入，也可直接填写）
# ============================================================
TIKHUB_API_KEY = os.environ.get("TIKHUB_API_KEY", "")
ARK_API_KEY = os.environ.get("ARK_API_KEY", "")          # 火山引擎方舟 API Key
ARK_MODEL_ID = os.environ.get("ARK_MODEL_ID", "doubao-1-5-vision-pro-32k-250115")  # 豆包视觉模型
ARK_ASR_APP_ID = os.environ.get("ARK_ASR_APP_ID", "")   # 豆包 ASR App ID（可选）
ARK_ASR_TOKEN = os.environ.get("ARK_ASR_TOKEN", "")     # 豆包 ASR Token（可选）


# ============================================================
# Step 1: 通过 TikHub API 获取视频信息和下载链接
# ============================================================

def get_video_info_tikhub(url: str) -> dict:
    """调用 TikHub API 获取抖音视频信息（含无水印下载链接）"""
    if not TIKHUB_API_KEY:
        raise ValueError("请设置环境变量 TIKHUB_API_KEY")

    headers = {
        "Authorization": f"Bearer {TIKHUB_API_KEY}",
        "Content-Type": "application/json",
    }

    # 优先用分享链接方式（更稳定），支持短链和完整链接
    import re
    is_short_url = bool(re.search(r'v\.douyin\.com', url))
    is_long_url = bool(re.search(r'douyin\.com/video/\d+', url))

    aweme = None

    if is_short_url or is_long_url:
        # 方法1：用分享链接方式（app v3 接口，最稳定）
        api_url = "https://api.tikhub.io/api/v1/douyin/app/v3/fetch_one_video_by_share_url"
        params = {"share_url": url}
        resp = requests.get(api_url, headers=headers, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") == 200 and data.get("data"):
            aweme = data["data"].get("aweme_detail")

    # 方法2：如果方法1失败，尝试用视频ID直接查询
    if aweme is None:
        try:
            video_id = extract_video_id(url)
            api_url2 = "https://api.tikhub.io/api/v1/douyin/app/v3/fetch_one_video"
            params2 = {"aweme_id": video_id}
            resp2 = requests.get(api_url2, headers=headers, params=params2, timeout=30)
            resp2.raise_for_status()
            data2 = resp2.json()
            if data2.get("code") == 200 and data2.get("data"):
                details = data2["data"].get("aweme_details") or data2["data"].get("aweme_detail")
                if isinstance(details, list) and details:
                    aweme = details[0]
                elif isinstance(details, dict):
                    aweme = details
        except Exception:
            pass

    if aweme is None:
        raise RuntimeError("无法获取视频信息，请检查链接是否有效或视频是否已被删除")
    video_info = {
        "video_id": aweme.get("aweme_id", ""),
        "title": aweme.get("desc", ""),
        "author": aweme.get("author", {}).get("nickname", ""),
        "author_id": aweme.get("author", {}).get("uid", ""),
        "create_time": aweme.get("create_time", 0),
        "duration": aweme.get("video", {}).get("duration", 0),
        "cover_url": aweme.get("video", {}).get("cover", {}).get("url_list", [""])[0],
        "play_url": "",
        "download_url": "",
        "statistics": {
            "digg_count": aweme.get("statistics", {}).get("digg_count", 0),
            "comment_count": aweme.get("statistics", {}).get("comment_count", 0),
            "share_count": aweme.get("statistics", {}).get("share_count", 0),
            "collect_count": aweme.get("statistics", {}).get("collect_count", 0),
        },
        "tags": [tag.get("hashtag_name", "") for tag in aweme.get("text_extra", []) if tag.get("type") == 1],
    }

    # 获取无水印视频下载链接
    video = aweme.get("video", {})
    # 优先使用 bit_rate 中的最高质量
    bit_rate_list = video.get("bit_rate", [])
    if bit_rate_list:
        best = max(bit_rate_list, key=lambda x: x.get("bit_rate", 0))
        urls = best.get("play_addr", {}).get("url_list", [])
        if urls:
            video_info["download_url"] = urls[0]

    # 备用：play_addr
    if not video_info["download_url"]:
        play_urls = video.get("play_addr", {}).get("url_list", [])
        if play_urls:
            video_info["download_url"] = play_urls[0]

    return video_info


def extract_video_id(url: str) -> str:
    """从抖音链接中提取视频 ID"""
    import re
    # 标准链接：https://www.douyin.com/video/7321516955980568842
    match = re.search(r'/video/(\d+)', url)
    if match:
        return match.group(1)
    # discover 页：https://www.douyin.com/discover?modal_id=7321516955980568842
    match = re.search(r'modal_id=(\d+)', url)
    if match:
        return match.group(1)
    # 纯数字 ID
    if url.isdigit():
        return url
    raise ValueError(f"无法从链接中提取视频 ID: {url}")


# ============================================================
# Step 2: 下载视频文件
# ============================================================

def download_video(download_url: str, output_path: str) -> str:
    """下载视频到本地文件"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.douyin.com/",
    }
    resp = requests.get(download_url, headers=headers, stream=True, timeout=120)
    resp.raise_for_status()

    with open(output_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)

    size_mb = os.path.getsize(output_path) / 1024 / 1024
    print(f"  视频下载完成: {output_path} ({size_mb:.1f} MB)")
    return output_path


# ============================================================
# Step 3: 提取视频帧（用于豆包视觉理解）
# ============================================================

def extract_frames(video_path: str, output_dir: str, num_frames: int = 8) -> list:
    """使用 ffmpeg 从视频中均匀提取帧"""
    frames = []
    os.makedirs(output_dir, exist_ok=True)

    # 获取视频时长
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", video_path],
        capture_output=True, text=True
    )
    duration = 0
    try:
        probe_data = json.loads(result.stdout)
        for stream in probe_data.get("streams", []):
            if stream.get("codec_type") == "video":
                duration = float(stream.get("duration", 0))
                break
    except Exception:
        duration = 30  # 默认假设30秒

    if duration <= 0:
        duration = 30

    # 均匀提取帧
    interval = duration / (num_frames + 1)
    for i in range(num_frames):
        timestamp = interval * (i + 1)
        frame_path = os.path.join(output_dir, f"frame_{i+1:02d}.jpg")
        subprocess.run(
            ["ffmpeg", "-ss", str(timestamp), "-i", video_path,
             "-vframes", "1", "-q:v", "2", frame_path, "-y"],
            capture_output=True
        )
        if os.path.exists(frame_path):
            frames.append(frame_path)

    print(f"  提取了 {len(frames)} 帧图像")
    return frames


def image_to_base64(image_path: str) -> str:
    """将图片转为 base64 字符串"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


# ============================================================
# Step 4: 豆包 AI 多模态分析（视觉理解）
# ============================================================

def analyze_with_doubao_vision(video_info: dict, frames: list) -> dict:
    """使用豆包视觉大模型分析视频帧"""
    if not ARK_API_KEY:
        return {"error": "请设置环境变量 ARK_API_KEY（火山引擎方舟 API Key）"}

    from openai import OpenAI

    client = OpenAI(
        api_key=ARK_API_KEY,
        base_url="https://ark.cn-beijing.volces.com/api/v3",
    )

    # 构造多模态消息
    content = [
        {
            "type": "text",
            "text": f"""请对以下抖音视频进行深度分析。

视频基本信息：
- 标题/描述：{video_info.get('title', '未知')}
- 作者：{video_info.get('author', '未知')}
- 时长：{video_info.get('duration', 0) // 1000} 秒
- 标签：{', '.join(video_info.get('tags', []))}
- 点赞：{video_info.get('statistics', {}).get('digg_count', 0)}
- 评论：{video_info.get('statistics', {}).get('comment_count', 0)}
- 分享：{video_info.get('statistics', {}).get('share_count', 0)}

以下是从视频中均匀提取的 {len(frames)} 帧截图，请结合这些画面进行分析。

请按以下格式输出分析结果（JSON格式）：
{{
  "content_summary": "视频内容概要（100字以内）",
  "content_type": "内容类型（如：知识科普/娱乐搞笑/生活记录/产品推广/教程教学/新闻资讯/其他）",
  "target_audience": "目标受众描述",
  "key_highlights": ["爆点1", "爆点2", "爆点3"],
  "hook_analysis": "开头3秒钩子分析",
  "visual_style": "视觉风格描述（画面质量、剪辑风格、特效使用等）",
  "emotion_tone": "情感基调（如：励志/搞笑/感动/干货/猎奇等）",
  "viral_potential": "爆款潜力评分（1-10分）及理由",
  "improvement_suggestions": ["改进建议1", "改进建议2"],
  "replication_points": ["可复制的创作要素1", "可复制的创作要素2"]
}}"""
        }
    ]

    # 添加视频帧图片（最多6帧，避免超出token限制）
    for frame_path in frames[:6]:
        b64 = image_to_base64(frame_path)
        content.append({
            "type": "image_url",
            "image_url": {
                "url": f"data:image/jpeg;base64,{b64}"
            }
        })

    response = client.chat.completions.create(
        model=ARK_MODEL_ID,
        messages=[{"role": "user", "content": content}],
        max_tokens=2000,
        temperature=0.3,
    )

    raw_text = response.choices[0].message.content

    # 尝试解析 JSON
    try:
        # 提取 JSON 部分
        import re
        json_match = re.search(r'\{.*\}', raw_text, re.DOTALL)
        if json_match:
            analysis = json.loads(json_match.group())
        else:
            analysis = {"raw_analysis": raw_text}
    except json.JSONDecodeError:
        analysis = {"raw_analysis": raw_text}

    return analysis


# ============================================================
# Step 5: 豆包 ASR 语音转文字（可选）
# ============================================================

def transcribe_with_doubao_asr(video_path: str) -> str:
    """使用豆包 ASR 对视频进行语音转文字"""
    if not ARK_ASR_APP_ID or not ARK_ASR_TOKEN:
        print("  [跳过] 未配置 ARK_ASR_APP_ID 和 ARK_ASR_TOKEN，跳过语音转文字")
        return ""

    # 提取音频
    audio_path = video_path.replace(".mp4", ".mp3")
    subprocess.run(
        ["ffmpeg", "-i", video_path, "-vn", "-acodec", "mp3", "-ar", "16000", audio_path, "-y"],
        capture_output=True
    )

    if not os.path.exists(audio_path):
        return ""

    # 调用豆包 ASR API（大模型版）
    try:
        import base64
        with open(audio_path, "rb") as f:
            audio_b64 = base64.b64encode(f.read()).decode()

        url = "https://openspeech.bytedance.com/api/v3/asr/submit"
        headers = {
            "Authorization": f"Bearer {ARK_ASR_TOKEN}",
            "Content-Type": "application/json",
        }
        payload = {
            "app": {"appid": ARK_ASR_APP_ID, "cluster": "volcano_asr_common"},
            "user": {"uid": "openclaw"},
            "audio": {
                "format": "mp3",
                "rate": 16000,
                "channel": 1,
                "bits": 16,
                "data": audio_b64,
            },
            "request": {"reqid": str(int(time.time())), "nbest": 1, "workflow": "audio_in,resample,partition,vad,fe,decode,itn,nlu_punctuation"},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        result = resp.json()

        if result.get("code") == 1000:
            utterances = result.get("result", [{}])[0].get("utterances", [])
            transcript = " ".join([u.get("text", "") for u in utterances])
            return transcript
    except Exception as e:
        print(f"  [警告] ASR 转写失败: {e}")
    finally:
        if os.path.exists(audio_path):
            os.remove(audio_path)

    return ""


# ============================================================
# 主流程
# ============================================================

def analyze_douyin_video(url: str, output_dir: str = None, keep_video: bool = False) -> dict:
    """
    完整的抖音视频分析流程
    
    Args:
        url: 抖音视频链接
        output_dir: 输出目录（默认为临时目录）
        keep_video: 是否保留下载的视频文件
    
    Returns:
        包含视频信息和 AI 分析结果的字典
    """
    use_temp = output_dir is None
    if use_temp:
        output_dir = tempfile.mkdtemp(prefix="douyin_")

    try:
        print(f"\n[1/5] 获取视频信息: {url}")
        video_info = get_video_info_tikhub(url)
        print(f"  标题: {video_info['title'][:50]}")
        print(f"  作者: {video_info['author']}")
        print(f"  时长: {video_info['duration'] // 1000} 秒")

        print(f"\n[2/5] 下载视频...")
        video_path = os.path.join(output_dir, f"{video_info['video_id']}.mp4")
        if video_info.get("download_url"):
            download_video(video_info["download_url"], video_path)
        else:
            print("  [警告] 未获取到下载链接，跳过下载")
            video_path = None

        print(f"\n[3/5] 提取视频帧...")
        frames = []
        if video_path and os.path.exists(video_path):
            frames_dir = os.path.join(output_dir, "frames")
            frames = extract_frames(video_path, frames_dir)

        print(f"\n[4/5] 豆包 AI 视觉分析...")
        analysis = {}
        if frames:
            analysis = analyze_with_doubao_vision(video_info, frames)
        else:
            print("  [跳过] 无视频帧，跳过视觉分析")

        print(f"\n[5/5] 豆包 ASR 语音转文字...")
        transcript = ""
        if video_path and os.path.exists(video_path):
            transcript = transcribe_with_doubao_asr(video_path)
            if transcript:
                print(f"  转写完成: {transcript[:100]}...")

        # 整合结果
        result = {
            "video_info": video_info,
            "ai_analysis": analysis,
            "transcript": transcript,
            "analyzed_at": int(time.time()),
        }

        # 保存结果 JSON
        result_path = os.path.join(output_dir, f"{video_info['video_id']}_analysis.json")
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\n✅ 分析完成！结果已保存至: {result_path}")

        # 清理临时文件
        if not keep_video and video_path and os.path.exists(video_path):
            os.remove(video_path)
        frames_dir = os.path.join(output_dir, "frames")
        if os.path.exists(frames_dir):
            shutil.rmtree(frames_dir)

        return result

    except Exception as e:
        print(f"\n❌ 分析失败: {e}")
        raise
    finally:
        if use_temp and not keep_video:
            # 只清理临时目录中的临时文件，保留结果 JSON
            pass


def main():
    parser = argparse.ArgumentParser(description="抖音视频 AI 分析工具")
    parser.add_argument("url", help="抖音视频链接")
    parser.add_argument("--output-dir", "-o", default=None, help="输出目录（默认为当前目录）")
    parser.add_argument("--keep-video", action="store_true", help="保留下载的视频文件")
    parser.add_argument("--json-only", action="store_true", help="只输出 JSON 结果")
    args = parser.parse_args()

    output_dir = args.output_dir or os.getcwd()
    os.makedirs(output_dir, exist_ok=True)

    result = analyze_douyin_video(args.url, output_dir=output_dir, keep_video=args.keep_video)

    if args.json_only:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("\n" + "="*60)
        print("📊 分析摘要")
        print("="*60)
        info = result["video_info"]
        analysis = result["ai_analysis"]
        print(f"视频ID: {info['video_id']}")
        print(f"标题: {info['title'][:80]}")
        print(f"作者: {info['author']}")
        print(f"点赞: {info['statistics']['digg_count']:,} | 评论: {info['statistics']['comment_count']:,} | 分享: {info['statistics']['share_count']:,}")
        if analysis and not analysis.get("error"):
            print(f"\n内容类型: {analysis.get('content_type', 'N/A')}")
            print(f"内容概要: {analysis.get('content_summary', 'N/A')}")
            print(f"爆款潜力: {analysis.get('viral_potential', 'N/A')}")
            highlights = analysis.get("key_highlights", [])
            if highlights:
                print(f"核心爆点: {' | '.join(highlights[:3])}")
        if result.get("transcript"):
            print(f"\n语音转文字: {result['transcript'][:200]}...")


if __name__ == "__main__":
    main()

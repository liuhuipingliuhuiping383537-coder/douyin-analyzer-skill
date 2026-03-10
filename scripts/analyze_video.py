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
import re
from pathlib import Path
from typing import Optional

# ============================================================
# 配置区（通过环境变量注入，也可直接填写）
# ============================================================
TIKHUB_API_KEY = os.environ.get("TIKHUB_API_KEY", "")
ARK_API_KEY = os.environ.get("ARK_API_KEY", "")          # 火山引擎方舟 API Key
ARK_MODEL_ID = os.environ.get("ARK_MODEL_ID", "doubao-seed-1-8-251228")  # 豆包多模态模型
ARK_ASR_APP_ID = os.environ.get("ARK_ASR_APP_ID", "")   # 豆包 ASR App ID（可选）
ARK_ASR_TOKEN = os.environ.get("ARK_ASR_TOKEN", "")     # 豆包 ASR Token（可选）

# ============================================================
# Step 1: 通过 TikHub API 获取视频信息和下载链接
# ============================================================
def extract_video_id(url: str) -> str:
    """从抖音链接中提取视频 ID"""
    match = re.search(r'/video/(\d+)', url)
    if match:
        return match.group(1)
    match = re.search(r'item_id=(\d+)', url)
    if match:
        return match.group(1)
    return ""

def get_video_info_tikhub(url: str) -> dict:
    """调用 TikHub API 获取抖音视频信息（含无水印下载链接）"""
    if not TIKHUB_API_KEY:
        raise ValueError("请设置环境变量 TIKHUB_API_KEY")
    headers = {
        "Authorization": f"Bearer {TIKHUB_API_KEY}",
        "Content-Type": "application/json",
    }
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
            if video_id:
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
    # 提取下载链接（无水印）
    play_url = ""
    download_url = ""
    video_data = aweme.get("video", {})
    # 优先取 play_addr 的无水印地址
    play_addr = video_data.get("play_addr", {})
    url_list = play_addr.get("url_list", [])
    if url_list:
        play_url = url_list[0]
    # 尝试 download_addr
    download_addr = video_data.get("download_addr", {})
    dl_url_list = download_addr.get("url_list", [])
    if dl_url_list:
        download_url = dl_url_list[0]
    if not download_url:
        download_url = play_url
    video_info = {
        "video_id": aweme.get("aweme_id", ""),
        "title": aweme.get("desc", ""),
        "author": aweme.get("author", {}).get("nickname", ""),
        "author_id": aweme.get("author", {}).get("uid", ""),
        "create_time": aweme.get("create_time", 0),
        "duration": aweme.get("video", {}).get("duration", 0),
        "cover_url": aweme.get("video", {}).get("cover", {}).get("url_list", [""])[0],
        "play_url": play_url,
        "download_url": download_url,
        "statistics": {
            "digg_count": aweme.get("statistics", {}).get("digg_count", 0),
            "comment_count": aweme.get("statistics", {}).get("comment_count", 0),
            "share_count": aweme.get("statistics", {}).get("share_count", 0),
            "collect_count": aweme.get("statistics", {}).get("collect_count", 0),
        },
        "tags": [tag.get("hashtag_name", "") for tag in aweme.get("text_extra", []) if tag.get("type") == 1],
    }
    return video_info

# ============================================================
# Step 2: 下载视频
# ============================================================
def download_video(url: str, save_path: str) -> str:
    """下载视频到本地"""
    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15",
        "Referer": "https://www.douyin.com/",
    }
    resp = requests.get(url, headers=headers, stream=True, timeout=60)
    resp.raise_for_status()
    with open(save_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)
    size_mb = os.path.getsize(save_path) / 1024 / 1024
    print(f"  下载完成: {save_path} ({size_mb:.1f} MB)")
    return save_path

# ============================================================
# Step 3: 提取视频帧
# ============================================================
def extract_frames(video_path: str, output_dir: str, num_frames: int = 8) -> list:
    """使用 ffmpeg 均匀提取视频帧"""
    os.makedirs(output_dir, exist_ok=True)
    # 获取视频时长
    probe_cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_streams", video_path
    ]
    try:
        result = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=30)
        probe_data = json.loads(result.stdout)
        duration = float(probe_data["streams"][0].get("duration", 30))
    except Exception:
        duration = 30.0
    # 均匀提取帧
    interval = max(duration / num_frames, 0.5)
    frame_pattern = os.path.join(output_dir, "frame_%03d.jpg")
    extract_cmd = [
        "ffmpeg", "-i", video_path,
        "-vf", f"fps=1/{interval:.2f}",
        "-vframes", str(num_frames),
        "-q:v", "2",
        frame_pattern, "-y", "-loglevel", "quiet"
    ]
    try:
        subprocess.run(extract_cmd, timeout=60, check=True)
    except subprocess.CalledProcessError as e:
        print(f"  [警告] ffmpeg 提取帧失败: {e}")
        return []
    frames = sorted(Path(output_dir).glob("frame_*.jpg"))
    print(f"  提取了 {len(frames)} 帧")
    return [str(f) for f in frames]

# ============================================================
# Step 4: 图像转 Base64
# ============================================================
def image_to_base64(image_path: str) -> str:
    """将图片文件转换为 Base64 字符串"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

# ============================================================
# Step 5: 豆包 AI 多模态分析（视觉理解）
# ============================================================
def analyze_with_doubao_vision(video_info: dict, frames: list) -> dict:
    """使用豆包视觉大模型分析视频帧，进行通用抖音视频内容分析"""
    if not ARK_API_KEY:
        return {"error": "请设置环境变量 ARK_API_KEY（火山引擎方舟 API Key）"}
    from openai import OpenAI
    client = OpenAI(
        api_key=ARK_API_KEY,
        base_url="https://ark.cn-beijing.volces.com/api/v3",
    )
    title = video_info.get("title", "")
    author = video_info.get("author", "")
    stats = video_info.get("statistics", {})
    tags = video_info.get("tags", [])
    duration_sec = video_info.get("duration", 0) // 1000

    # 构造多模态消息（通用抖音视频分析提示词）
    content = [
        {
            "type": "text",
            "text": f"""你是一位专业的短视频内容分析师。以下是从一个抖音视频中均匀提取的 {len(frames)} 帧截图。

视频基本信息：
- 标题：{title}
- 作者：{author}
- 时长：{duration_sec} 秒
- 点赞：{stats.get('digg_count', 0):,}  评论：{stats.get('comment_count', 0):,}  分享：{stats.get('share_count', 0):,}
- 标签：{', '.join(tags) if tags else '无'}

请结合这些视频帧，对该视频进行全面分析，并严格按以下 JSON 格式输出（不要输出任何 JSON 以外的内容）：

{{
  "content_summary": "视频内容的简要概述（2-3句话）",
  "content_type": "视频类型，如：知识科普、搞笑娱乐、生活技巧、美食探店、旅行vlog、产品测评、情感故事、才艺展示、新闻资讯等",
  "key_highlights": ["爆点或亮点1", "爆点或亮点2", "爆点或亮点3"],
  "hook_analysis": "视频开头钩子分析：如何在前3秒吸引用户",
  "visual_style": "视觉风格描述：画面质量、剪辑风格、字幕特点等",
  "target_audience": "目标受众群体描述",
  "viral_potential": "爆款潜力评估：高/中/低，并说明原因",
  "improvement_suggestions": ["改进建议1", "改进建议2"],
  "replication_points": ["可复制的创作要素1", "可复制的创作要素2"]
}}"""
        }
    ]
    # 添加视频帧图片（最多8帧，避免超出token限制）
    for frame_path in frames[:8]:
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
        json_match = re.search(r'\{.*\}', raw_text, re.DOTALL)
        if json_match:
            analysis = json.loads(json_match.group())
        else:
            analysis = {"raw_analysis": raw_text}
    except json.JSONDecodeError:
        analysis = {"raw_analysis": raw_text}
    return analysis

# ============================================================
# Step 6: 豆包 ASR 语音转文字（可选）
# ============================================================
def transcribe_with_doubao_asr(video_path: str) -> str:
    """使用豆包 ASR 将视频音频转为文字（需要配置 ARK_ASR_APP_ID 和 ARK_ASR_TOKEN）"""
    if not ARK_ASR_APP_ID or not ARK_ASR_TOKEN:
        return ""
    audio_path = video_path.replace(".mp4", "_audio.wav")
    try:
        # 提取音频
        cmd = [
            "ffmpeg", "-i", video_path,
            "-ar", "16000", "-ac", "1", "-f", "wav",
            audio_path, "-y", "-loglevel", "quiet"
        ]
        subprocess.run(cmd, timeout=60, check=True)
        # 调用豆包流式 ASR
        import asyncio
        import websockets
        import hmac
        import hashlib
        from datetime import datetime
        async def run_asr():
            url = f"wss://openspeech.bytedance.com/api/v1/asr/streaming?appid={ARK_ASR_APP_ID}"
            headers = {
                "Authorization": f"Bearer; {ARK_ASR_TOKEN}",
            }
            full_transcript = ""
            with open(audio_path, "rb") as f:
                audio_data = f.read()
            chunk_size = 3200  # 100ms @ 16kHz 16bit mono
            async with websockets.connect(url, extra_headers=headers) as ws:
                # 发送配置
                config = {
                    "app": {"appid": ARK_ASR_APP_ID, "token": ARK_ASR_TOKEN, "cluster": "volcengine_input_common"},
                    "user": {"uid": "douyin_analyzer"},
                    "audio": {"format": "wav", "sample_rate": 16000, "channel": 1, "bits": 16, "codec": "raw"},
                    "request": {"reqid": f"req_{int(time.time())}", "sequence": 1, "nbest": 1, "workflow": "audio_in,resample,partition,vad,fe,decode,itn,nlu_punctuation"}
                }
                await ws.send(json.dumps(config))
                # 发送音频数据
                for i in range(0, len(audio_data), chunk_size):
                    chunk = audio_data[i:i+chunk_size]
                    await ws.send(chunk)
                    await asyncio.sleep(0.05)
                # 接收结果
                while True:
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=10)
                        data = json.loads(msg)
                        if data.get("code", 1000) != 1000:
                            break
                        if data.get("result", {}).get("is_final"):
                            for utt in data.get("result", {}).get("utterances", []):
                                full_transcript += utt.get("text", "") + " "
                        if data.get("is_end"):
                            break
                    except asyncio.TimeoutError:
                        break
            return full_transcript.strip()
        transcript = asyncio.run(run_asr())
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
        output_dir: 输出目录（默认为当前目录）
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

        print(f"\n[5/5] 豆包 ASR 语音转文字（可选）...")
        transcript = ""
        if video_path and os.path.exists(video_path) and ARK_ASR_APP_ID:
            transcript = transcribe_with_doubao_asr(video_path)
            if transcript:
                print(f"  转写完成: {transcript[:100]}...")
        else:
            print("  [跳过] 未配置 ASR，跳过语音转文字")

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

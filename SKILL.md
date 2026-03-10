---
name: douyin-analyzer
description: 抖音视频下载与豆包AI多模态分析技能。功能：通过TikHub API获取抖音无水印视频，使用火山引擎豆包视觉大模型分析视频内容（爆点、受众、风格、改进建议），可选豆包ASR语音转文字。适用场景：分析抖音爆款视频、竞品研究、内容创作参考、批量视频分析。技术栈：TikHub API（视频获取）+ 火山引擎方舟豆包（AI分析）+ ffmpeg（帧提取）。
---

# 抖音视频分析技能

## 快速开始

### 环境要求

| 依赖 | 安装命令 |
|------|---------|
| ffmpeg | `sudo apt-get install -y ffmpeg` |
| Python 依赖 | `sudo pip3 install requests openai` |

### 必需的 API Key

| 变量名 | 来源 | 用途 |
|--------|------|------|
| `TIKHUB_API_KEY` | [TikHub 注册](https://user.tikhub.io/users/signup?referral_code=1wRL8eQk) | 抖音视频下载（0.001 USD/次，每日前1000次免费） |
| `ARK_API_KEY` | [火山引擎方舟控制台](https://console.volcengine.com/ark) | 豆包视觉分析（约0.003元/千tokens） |
| `ARK_MODEL_ID` | 默认 `doubao-1-5-vision-pro-32k-250115` | 豆包视觉模型 ID |

可选（语音转文字）：`ARK_ASR_APP_ID` + `ARK_ASR_TOKEN`（豆包语音识别，2元/小时）

### 安装

```bash
bash /home/ubuntu/skills/douyin-analyzer/scripts/setup.sh
```

## 使用方法

### 单视频分析

```bash
export TIKHUB_API_KEY="your_key"
export ARK_API_KEY="your_key"

python3 /home/ubuntu/skills/douyin-analyzer/scripts/analyze_video.py \
  "https://www.douyin.com/video/7321516955980568842" \
  --output-dir ./results
```

### 批量分析

```bash
# urls.txt：每行一个抖音链接
python3 /home/ubuntu/skills/douyin-analyzer/scripts/batch_analyze.py \
  urls.txt --output-dir ./results --delay 2
```

## 输出格式

分析结果 JSON 包含：

```json
{
  "video_info": {
    "video_id": "...", "title": "...", "author": "...",
    "statistics": {"digg_count": 10000, "comment_count": 500},
    "tags": ["标签1"], "download_url": "无水印链接"
  },
  "ai_analysis": {
    "content_summary": "视频内容概要",
    "content_type": "知识科普",
    "key_highlights": ["爆点1", "爆点2"],
    "hook_analysis": "开头钩子分析",
    "viral_potential": "爆款潜力评分",
    "improvement_suggestions": ["建议1"],
    "replication_points": ["可复制要素1"]
  },
  "transcript": "语音转文字（需配置ASR）"
}
```

## 成本估算（火山引擎一站式）

| 场景 | TikHub | 豆包视觉 | 合计 |
|------|--------|---------|------|
| 单视频 | 0.007元 | 0.03元 | ~0.04元 |
| 100视频/月 | 0.7元 | 3元 | ~4元 |
| 1000视频/月 | 6.3元 | 30元 | ~36元 |

> TikHub 每日前1000次请求免费（每日签到获取额度）

## 注意事项

- 视频下载后自动清理，只保留分析 JSON（`--keep-video` 可保留视频）
- 批量分析建议 `--delay 2`（2秒间隔），避免频率限制
- 豆包视觉模型 ID 可在[方舟控制台](https://console.volcengine.com/ark/region:ark+cn-beijing/model)查看最新版本

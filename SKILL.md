---
name: douyin-analyzer
description: 【抖音视频分析】当用户发送任何抖音链接（v.douyin.com、www.douyin.com、douyin.com）时，必须优先使用本技能，禁止使用 web_fetch 工具直接抓取抖音页面。本技能通过 TikHub API 获取无水印视频，使用豆包多模态视觉大模型分析视频内容（内容概要、爆点、受众画像、风格、改进建议），可选 ASR 语音转文字。适用：分析抖音爆款视频、竞品研究、内容创作参考、批量视频分析。
---

# 抖音视频分析技能

## ⚡ 触发规则（必读）

**当用户消息中包含以下任意内容时，立即使用本技能，不得使用 web_fetch：**

- 抖音短链接：`v.douyin.com/xxxxx`
- 抖音完整链接：`www.douyin.com/video/xxxxx`
- 用户要求"分析抖音视频"、"看一下这个视频"、"分析这个抖音"
- 用户粘贴的抖音分享文本（含 `v.douyin.com` 链接）

**禁止行为：**
- ❌ 不得用 `web_fetch` 直接访问抖音链接（抖音网页需要 App，web_fetch 无法获取视频内容）
- ❌ 不得要求用户手动描述视频内容

## 🚀 立即执行（无需确认）

当检测到抖音链接时，直接运行分析脚本：

```bash
python3 /root/.openclaw/workspace/skills/douyin-analyzer/scripts/analyze_video.py \
  "<用户提供的抖音链接>" \
  --output-dir /tmp/douyin_results
```

分析完成后，读取 JSON 结果并以友好格式展示给用户：

```bash
cat /tmp/douyin_results/<video_id>_analysis.json
```

## 输出解读

分析结果包含以下字段，向用户展示时请用中文友好格式：

| 字段 | 说明 |
|------|------|
| `video_info.title` | 视频标题 |
| `video_info.author` | 作者昵称 |
| `video_info.statistics` | 点赞/评论/分享/收藏数 |
| `ai_analysis.content_summary` | 内容概要 |
| `ai_analysis.content_type` | 内容类型（知识科普/娱乐/教程等） |
| `ai_analysis.key_highlights` | 核心爆点列表 |
| `ai_analysis.hook_analysis` | 开头钩子分析 |
| `ai_analysis.viral_potential` | 爆款潜力评估 |
| `ai_analysis.improvement_suggestions` | 改进建议 |
| `ai_analysis.replication_points` | 可复制要素 |
| `transcript` | 语音转文字（需配置 ASR） |

## 批量分析

```bash
# urls.txt：每行一个抖音链接
python3 /root/.openclaw/workspace/skills/douyin-analyzer/scripts/batch_analyze.py \
  urls.txt --output-dir /tmp/douyin_results --delay 2
```

## 环境变量（已通过 OpenClaw 注入，无需手动设置）

| 变量名 | 用途 |
|--------|------|
| `TIKHUB_API_KEY` | 抖音视频下载（TikHub API） |
| `ARK_API_KEY` | 豆包视觉分析（火山引擎方舟） |
| `ARK_MODEL_ID` | 默认 `doubao-seed-1-8-251228`（多模态视觉模型） |

可选（语音转文字）：`ARK_ASR_APP_ID` + `ARK_ASR_TOKEN`

## 输出 JSON 格式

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

## 注意事项

- 视频下载后自动清理，只保留分析 JSON（`--keep-video` 可保留视频）
- 批量分析建议 `--delay 2`（2秒间隔），避免频率限制
- 当前使用模型：`doubao-seed-1-8-251228`（支持图像输入的多模态模型）
- 成本：约 0.04元/视频（TikHub + 豆包视觉）

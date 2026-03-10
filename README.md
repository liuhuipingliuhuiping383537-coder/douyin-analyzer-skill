# douyin-analyzer — OpenClaw 抖音视频分析技能

基于 **TikHub API + 火山引擎豆包大模型** 的抖音视频多模态分析技能，专为 [OpenClaw](https://github.com/liuhuipingliuhuiping383537-coder/openclaw-deployer) 设计。

## 功能特性

- 自动获取抖音无水印视频（支持分享链接格式）
- 均匀提取 8 帧关键画面
- 豆包视觉大模型多模态分析（爆点识别、受众分析、风格判断）
- 豆包 ASR 语音转文字（可选）
- 输出结构化 JSON 分析报告

## 技术栈

| 组件 | 服务 | 说明 |
|------|------|------|
| 视频获取 | TikHub API | 国内团队维护，稳定可靠 |
| 视频分析 | 火山引擎豆包大模型 | 字节跳动同源，对短视频理解效果佳 |
| 语音识别 | 火山引擎豆包 ASR | 2元/小时，性价比极高 |
| 存储 | 本地临时目录 | 分析完成后自动清理 |

## 安装部署

### 1. 将技能文件放入 OpenClaw workspace

```bash
# 克隆到 OpenClaw 的 skills 目录
cd /root/.openclaw/workspace/skills
git clone https://github.com/liuhuipingliuhuiping383537-coder/douyin-analyzer-skill.git douyin-analyzer
```

### 2. 安装依赖

```bash
bash douyin-analyzer/scripts/setup.sh
```

### 3. 配置 API Key

在服务器环境变量中添加（或写入 `/etc/environment`）：

```bash
TIKHUB_API_KEY=your_tikhub_api_key
ARK_API_KEY=your_volcengine_ark_api_key
ARK_MODEL_ID=doubao-seed-2-0-pro-260215
```

### 4. 重启 OpenClaw

```bash
systemctl restart openclaw-gateway
```

## 使用方式

在 OpenClaw 对话中发送：

```
分析这个抖音视频：https://v.douyin.com/VIDEO_ID/
```

或直接调用脚本：

```bash
python3 scripts/analyze_video.py "https://v.douyin.com/VIDEO_ID/"
```

## 费用参考（每月100个视频）

| 服务 | 费用 |
|------|------|
| TikHub API（视频下载） | 约 0.7 元 |
| 豆包视觉模型（帧分析） | 约 30 元 |
| 豆包 ASR（语音转文字） | 约 20 元 |
| **合计** | **约 50 元** |

## API Key 获取

- **TikHub**：[注册地址](https://user.tikhub.io/users/signup?referral_code=1wRL8eQk)（每日1000次免费）
- **火山引擎方舟**：[控制台](https://console.volcengine.com/ark)（新用户有免费额度）

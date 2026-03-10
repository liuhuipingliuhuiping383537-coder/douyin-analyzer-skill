#!/bin/bash
# 抖音视频分析环境安装脚本
# 适用于火山引擎 ECS（Ubuntu 20.04/22.04）

set -e

echo "=== 安装系统依赖 ==="
sudo apt-get update -q
sudo apt-get install -y ffmpeg python3-pip python3-venv

echo "=== 安装 Python 依赖 ==="
sudo pip3 install requests openai 2>/dev/null || pip3 install requests openai

echo "=== 验证安装 ==="
python3 -c "import requests, openai; print('✅ Python 依赖安装成功')"
ffmpeg -version 2>&1 | head -1 && echo "✅ ffmpeg 安装成功"

echo ""
echo "=== 配置环境变量 ==="
echo "请将以下内容添加到 ~/.bashrc 或 ~/.profile："
echo ""
echo "# 抖音视频分析配置"
echo "export TIKHUB_API_KEY='your_tikhub_api_key_here'"
echo "export ARK_API_KEY='your_ark_api_key_here'"
echo "export ARK_MODEL_ID='doubao-1-5-vision-pro-32k-250115'"
echo ""
echo "# 可选：豆包 ASR 语音转文字"
echo "export ARK_ASR_APP_ID='your_asr_app_id'"
echo "export ARK_ASR_TOKEN='your_asr_token'"
echo ""
echo "=== 安装完成！==="
echo ""
echo "使用方法："
echo "  python3 analyze_video.py 'https://www.douyin.com/video/VIDEO_ID'"
echo "  python3 batch_analyze.py urls.txt --output-dir ./results"

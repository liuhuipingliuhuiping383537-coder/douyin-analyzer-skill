#!/usr/bin/env python3
"""
批量分析抖音视频
用法：python3 batch_analyze.py urls.txt --output-dir ./results
urls.txt 格式：每行一个抖音视频链接
"""

import sys
import os
import json
import time
import argparse
from pathlib import Path

# 添加脚本目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_video import analyze_douyin_video


def batch_analyze(urls: list, output_dir: str, delay: float = 2.0) -> list:
    """
    批量分析多个抖音视频
    
    Args:
        urls: 视频链接列表
        output_dir: 输出目录
        delay: 每次请求间隔秒数（避免频率限制）
    
    Returns:
        分析结果列表
    """
    os.makedirs(output_dir, exist_ok=True)
    results = []
    total = len(urls)

    for i, url in enumerate(urls, 1):
        url = url.strip()
        if not url or url.startswith("#"):
            continue

        print(f"\n{'='*60}")
        print(f"[{i}/{total}] 处理: {url}")
        print(f"{'='*60}")

        try:
            result = analyze_douyin_video(url, output_dir=output_dir)
            results.append({"url": url, "status": "success", "data": result})
        except Exception as e:
            print(f"  ❌ 失败: {e}")
            results.append({"url": url, "status": "error", "error": str(e)})

        if i < total:
            print(f"\n等待 {delay} 秒...")
            time.sleep(delay)

    # 保存汇总报告
    summary_path = os.path.join(output_dir, "batch_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump({
            "total": total,
            "success": sum(1 for r in results if r["status"] == "success"),
            "failed": sum(1 for r in results if r["status"] == "error"),
            "results": results,
            "generated_at": int(time.time()),
        }, f, ensure_ascii=False, indent=2)

    print(f"\n\n{'='*60}")
    print(f"批量分析完成！")
    print(f"成功: {sum(1 for r in results if r['status'] == 'success')}/{total}")
    print(f"汇总报告: {summary_path}")

    return results


def main():
    parser = argparse.ArgumentParser(description="批量分析抖音视频")
    parser.add_argument("input", help="包含视频链接的文本文件（每行一个链接）")
    parser.add_argument("--output-dir", "-o", default="./douyin_analysis_results", help="输出目录")
    parser.add_argument("--delay", "-d", type=float, default=2.0, help="请求间隔秒数（默认2秒）")
    args = parser.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    print(f"共读取 {len(urls)} 个视频链接")
    batch_analyze(urls, args.output_dir, args.delay)


if __name__ == "__main__":
    main()

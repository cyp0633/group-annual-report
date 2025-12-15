#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generate topic category and sentiment labels using LLM.

Input: Topic title and summary
Output: topics_labels_extra.json with category and sentiment_score
"""

import argparse
import json
from pathlib import Path
from typing import Any, Dict

from .io import load_topic_stats, write_json
from .llm_client import LLMClient


def generate_topic_label(
    client: LLMClient,
    topic_id: int,
    title: str,
    summary: str,
) -> Dict[str, Any]:
    """Generate category and sentiment for a topic using LLM."""
    prompt = f"""话题标题：{title}

话题摘要：{summary}

请对这个话题进行分类和情绪打分。

分类类别（选择一个）：
- 生活
- 游戏
- 工作
- 情感
- 时政
- 沙雕

情绪分数：1-10 的整数
- 1-3: 极丧/负面
- 4-6: 中性/平淡
- 7-10: 极乐/正面

请以 JSON 格式返回，包含以下字段：
- "category": 分类类别
- "sentiment_score": 情绪分数（整数）

示例：
{{
  "category": "情感",
  "sentiment_score": 7
}}"""

    system_prompt = "你是一个话题分类和情绪分析助手，能够准确判断话题类别和情绪倾向。"

    try:
        result = client.call_json(prompt=prompt, system_prompt=system_prompt)
        return {
            "topic_id": topic_id,
            "category": result.get("category", "生活"),
            "sentiment_score": int(result.get("sentiment_score", 5)),
        }
    except Exception as e:
        print(f"  Error generating label for topic {topic_id}: {e}")
        return {
            "topic_id": topic_id,
            "category": "生活",
            "sentiment_score": 5,
        }


def main():
    ap = argparse.ArgumentParser(description="Generate topic labels using LLM")
    ap.add_argument(
        "--topics",
        default="analysis/out_topics/topic_stats.json",
        help="Path to topic_stats.json",
    )
    ap.add_argument(
        "--out",
        default="analysis/out_frontend/topics_labels_extra.json",
        help="Output path for labels JSON",
    )
    ap.add_argument(
        "--resume",
        action="store_true",
        help="Resume from existing output (skip completed topics)",
    )
    ap.add_argument(
        "--max-topics",
        type=int,
        default=None,
        help="Maximum number of topics to process (for testing)",
    )
    ap.add_argument(
        "--skip-noise",
        action="store_true",
        help="Skip noise topics (topic_id == -1)",
    )
    ap.add_argument(
        "--api-key",
        default=None,
        help="OpenAI API key (or set OPENAI_API_KEY)",
    )
    ap.add_argument(
        "--base-url",
        default=None,
        help="OpenAI-compatible API base URL (or set OPENAI_BASE_URL)",
    )
    ap.add_argument(
        "--model",
        default=None,
        help="Model name (or set OPENAI_MODEL, default: Moonshot-Kimi-K2-Instruct)",
    )
    ap.add_argument(
        "--rate-limit-delay",
        type=float,
        default=None,
        help="Rate limit delay in seconds (or set via LLMClient default: 0.1)",
    )
    ap.add_argument(
        "--max-retries",
        type=int,
        default=None,
        help="Maximum retry attempts (or set via LLMClient default: 3)",
    )
    ap.add_argument(
        "--retry-delay",
        type=float,
        default=None,
        help="Base retry delay in seconds (or set via LLMClient default: 1.0)",
    )

    args = ap.parse_args()

    print("[1] Loading topics...")
    topic_stats = load_topic_stats(args.topics)

    # Filter topics
    topics_to_process = []
    topics_missing_labels = []
    for topic_id, stats in topic_stats.items():
        if args.skip_noise and topic_id == -1:
            continue
        if "title" not in stats or "summary" not in stats:
            topics_missing_labels.append(topic_id)
            continue  # Skip topics without labels
        topics_to_process.append((topic_id, stats))
    
    # Warn if topics are missing labels
    if topics_missing_labels:
        print(f"[WARNING] {len(topics_missing_labels)} topics missing title/summary (skipped):")
        print(f"    Topic IDs: {topics_missing_labels[:10]}{'...' if len(topics_missing_labels) > 10 else ''}")
        print("    Hint: Re-run chat_topics_dashscope.py without --no-labels to generate topic labels.")

    if args.max_topics:
        topics_to_process = topics_to_process[:args.max_topics]

    print(f"[2] Processing {len(topics_to_process)} topics...")

    # Load existing labels if resuming
    existing_labels = {}
    if args.resume and Path(args.out).exists():
        with open(args.out, "r", encoding="utf-8") as f:
            existing_labels = {t["topic_id"]: t for t in json.load(f)}
        print(f"    Resuming: {len(existing_labels)} labels already exist")

    # Initialize LLM client
    client = LLMClient(
        api_key=args.api_key,
        base_url=args.base_url,
        model=args.model,
        max_retries=args.max_retries,
        retry_delay=args.retry_delay,
        rate_limit_delay=args.rate_limit_delay,
    )

    # Generate labels
    labels = list(existing_labels.values())
    for idx, (topic_id, stats) in enumerate(topics_to_process, 1):
        if topic_id in existing_labels:
            print(f"[{idx}/{len(topics_to_process)}] Skipping topic {topic_id} (already done)")
            continue

        print(f"[{idx}/{len(topics_to_process)}] Processing topic {topic_id}: {stats.get('title', '')[:30]}...")
        label = generate_topic_label(
            client,
            topic_id,
            stats.get("title", ""),
            stats.get("summary", ""),
        )
        labels.append(label)

        # Save incrementally
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        write_json(args.out, labels)

    print(f"[done] Labels written to {args.out}")
    print(f"    Total labels: {len(labels)}")


if __name__ == "__main__":
    main()


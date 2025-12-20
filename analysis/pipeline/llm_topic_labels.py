#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generate topic category and sentiment labels using LLM.

Input: Topic title and summary
Output: topics_labels_extra.json with category and sentiment_score
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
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
- 学术工作（论文、读研、博士、求职、工作相关话题）
- 生活日常（旅游、聚会、宿舍、健身、日常生活）
- 游戏娱乐（游戏、桌游、影视、动漫作品讨论）
- 情感关系（恋爱、脱单、相亲、人际关系、冲突）
- 时事八卦（新闻评论、校园八卦、同学八卦、社会事件）
- 消费购物（美食、电子产品、购物、消费讨论）

情绪分数：1-10 的整数
- 1-3: 极丧/负面（吐槽、抱怨、悲观）
- 4-6: 中性/平淡（客观讨论、争论）
- 7-10: 极乐/正面（开心、庆祝、安利推荐）

请以 JSON 格式返回，包含以下字段：
- "category": 分类类别（必须从上述6个类别中选择一个）
- "sentiment_score": 情绪分数（整数）

示例：
{{
  "category": "学术工作",
  "sentiment_score": 3
}}"""

    system_prompt = "你是一个话题分类和情绪分析助手，能够准确判断话题类别和情绪倾向。"

    try:
        result = client.call_json(prompt=prompt, system_prompt=system_prompt)
        return {
            "topic_id": topic_id,
            "category": result.get("category", "生活日常"),
            "sentiment_score": int(result.get("sentiment_score", 5)),
        }
    except Exception as e:
        print(f"  Error generating label for topic {topic_id}: {e}")
        return {
            "topic_id": topic_id,
            "category": "生活日常",
            "sentiment_score": 5,
        }


def main(argv=None):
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
        "--max-workers",
        type=int,
        default=4,
        help="Concurrency for labeling",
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
        default="qwen3-vl-plus",
        help="Model name (or set OPENAI_MODEL, default: qwen3-vl-plus)",
    )
    ap.add_argument(
        "--rate-limit-delay",
        type=float,
        default=None,
        help="Rate limit delay in seconds (or set via LLMClient default: 0.1)",
    )
    ap.add_argument(
        "--rpm",
        type=int,
        default=1200,
        help="Requests per minute limit (shared across threads)",
    )
    ap.add_argument(
        "--tpm",
        type=int,
        default=1_000_000,
        help="Tokens per minute limit (rough estimate)",
    )
    ap.add_argument(
        "--max-output-tokens",
        type=int,
        default=None,
        help="Max output tokens per request",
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
    ap.add_argument(
        "--use-responses",
        action="store_true",
        help="Use OpenAI responses API (recommended for reasoning models)",
    )
    ap.add_argument(
        "--reasoning-effort",
        default=None,
        help="Reasoning effort level for reasoning models (e.g. low/medium/high)",
    )
    ap.add_argument(
        "--reasoning-max-tokens",
        type=int,
        default=None,
        help="Reasoning token budget for reasoning models",
    )
    ap.add_argument(
        "--enable-thinking",
        action="store_true",
        help="Enable thinking mode (default: disabled for qwen3-vl-plus)",
    )

    args = ap.parse_args(argv)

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
    extra_body = {}
    if args.enable_thinking or str(args.model or "").lower().startswith("qwen3"):
        extra_body["enable_thinking"] = bool(args.enable_thinking)

    client = LLMClient(
        api_key=args.api_key,
        base_url=args.base_url,
        model=args.model,
        max_retries=args.max_retries,
        retry_delay=args.retry_delay,
        rate_limit_delay=args.rate_limit_delay,
        rpm=args.rpm,
        tpm=args.tpm,
        max_output_tokens=args.max_output_tokens,
        use_responses=args.use_responses if args.use_responses else None,
        reasoning_effort=args.reasoning_effort,
        reasoning_max_tokens=args.reasoning_max_tokens,
        extra_body=extra_body,
    )

    # Generate labels
    labels = list(existing_labels.values())
    pending = []
    for topic_id, stats in topics_to_process:
        if topic_id in existing_labels:
            continue
        pending.append((topic_id, stats))

    if not pending:
        print("[done] No new topics to process.")
        return

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    total = len(pending)
    print(f"[3] Concurrent labeling: workers={args.max_workers}, total={total}")

    with ThreadPoolExecutor(max_workers=args.max_workers) as executor:
        futures = {}
        for topic_id, stats in pending:
            title = stats.get("title", "")
            futures[
                executor.submit(
                    generate_topic_label,
                    client,
                    topic_id,
                    title,
                    stats.get("summary", ""),
                )
            ] = (topic_id, title)
        for idx, fut in enumerate(as_completed(futures), 1):
            topic_id, title = futures[fut]
            label = fut.result()
            labels.append(label)
            snippet = (title or "")[:30]
            print(f"[{idx}/{total}] Completed topic {topic_id}: {snippet}...")
            write_json(args.out, labels)

    print(f"[done] Labels written to {args.out}")
    print(f"    Total labels: {len(labels)}")


def run_llm_topic_labels(
    topics_path: str,
    out_path: str,
    api_key: str | None = None,
    extra_args: list[str] | None = None,
) -> None:
    """
    Programmatic runner for topic labeling.
    """
    argv = [
        "--topics",
        str(topics_path),
        "--out",
        str(out_path),
    ]
    if api_key:
        argv.extend(["--api-key", api_key])
    if extra_args:
        argv.extend(extra_args)
    
    main(argv)


if __name__ == "__main__":
    main()

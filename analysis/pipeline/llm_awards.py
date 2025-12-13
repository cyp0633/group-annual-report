#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generate user awards using LLM.

Input: User's top topics and top quoted messages
Output: users_awards.json with title and comment for each user
"""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

from .io import load_topic_stats, write_json
from .llm_client import LLMClient


def load_enriched_messages_jsonl(path: str) -> List[Dict[str, Any]]:
    """Load enriched_messages.jsonl."""
    messages = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                messages.append(json.loads(line))
    return messages


def get_user_topics_and_quotes(
    user_id: int,
    enriched_messages: List[Dict],
    topic_stats: Dict[int, Dict[str, Any]],
    top_n_topics: int = 3,
    top_n_quotes: int = 5,
) -> Dict[str, Any]:
    """
    Get user's top topics and most quoted messages.

    Returns:
        {
            "top_topics": [{"topic_id": ..., "title": ..., "message_count": ...}],
            "top_quotes": [{"content": ..., "quote_count": ...}]
        }
    """
    # Count messages per topic
    topic_counts: Counter[int] = Counter()
    user_messages = [m for m in enriched_messages if m.get("sender_qq") == user_id]

    for msg in user_messages:
        topic_id = msg.get("topic_id")
        if topic_id and topic_id != -1:
            topic_counts[topic_id] += 1

    # Get top topics
    top_topics = []
    for topic_id, count in topic_counts.most_common(top_n_topics):
        topic_info = topic_stats.get(topic_id, {})
        top_topics.append({
            "topic_id": topic_id,
            "title": topic_info.get("title", f"Topic {topic_id}"),
            "message_count": count,
        })

    # Count quotes (messages that reference this user's messages)
    seq_to_msg: Dict[int, Dict] = {m.get("seq"): m for m in user_messages if m.get("seq")}
    quote_counts: Counter[int] = Counter()

    for msg in enriched_messages:
        for ref_field in ["reply_seq", "quote_seq"]:
            ref_seq = msg.get(ref_field)
            if ref_seq and ref_seq in seq_to_msg:
                quote_counts[ref_seq] += 1

    # Get top quoted messages
    top_quotes = []
    for seq, count in quote_counts.most_common(top_n_quotes):
        msg = seq_to_msg[seq]
        top_quotes.append({
            "content": msg.get("content", "")[:100],  # Truncate
            "quote_count": count,
        })

    return {
        "top_topics": top_topics,
        "top_quotes": top_quotes,
    }


def generate_award(
    client: LLMClient,
    user_id: int,
    nickname: str,
    top_topics: List[Dict],
    top_quotes: List[Dict],
) -> Dict[str, Any]:
    """Generate award for a user using LLM."""
    topics_str = ", ".join([t["title"] for t in top_topics])
    quotes_str = "\n".join([f"- {q['content']} (被引用 {q['quote_count']} 次)" for q in top_quotes])

    prompt = f"""这是用户 {nickname} (ID: {user_id}) 的年度高光数据。

参与的主要话题：
{topics_str}

年度金句（被引用最多的发言）：
{quotes_str}

请根据他参与的话题和他的名言，给他颁发一个由三个四字词语组成的称号，并写一段 50 字以内的毒舌/幽默评价。

请以 JSON 格式返回，包含以下字段：
- "title": 三个四字词语组成的称号（用空格分隔）
- "comment": 50字以内的评价文字

示例：
{{
  "title": "二次元纯爱战神",
  "comment": "在游戏和情感话题中反复横跳，金句频出但总是被群友无情引用，堪称群内话题制造机。"
}}"""

    system_prompt = "你是一个幽默的群聊年度总结生成器，擅长用毒舌但友好的方式评价群友。"

    try:
        result = client.call_json(prompt=prompt, system_prompt=system_prompt)
        return {
            "user_id": user_id,
            "title": result.get("title", ""),
            "comment": result.get("comment", ""),
        }
    except Exception as e:
        print(f"  Error generating award for user {user_id}: {e}")
        return {
            "user_id": user_id,
            "title": "群聊活跃分子",
            "comment": "数据生成失败，但依然活跃在群聊中。",
        }


def main():
    ap = argparse.ArgumentParser(description="Generate user awards using LLM")
    ap.add_argument(
        "--enriched",
        default="analysis/out_frontend/enriched_messages.jsonl",
        help="Path to enriched_messages.jsonl",
    )
    ap.add_argument(
        "--topics",
        default="analysis/out_topics/topic_stats.json",
        help="Path to topic_stats.json",
    )
    ap.add_argument(
        "--out",
        default="analysis/out_frontend/users_awards.json",
        help="Output path for awards JSON",
    )
    ap.add_argument(
        "--resume",
        action="store_true",
        help="Resume from existing output (skip completed users)",
    )
    ap.add_argument(
        "--max-users",
        type=int,
        default=None,
        help="Maximum number of users to process (for testing)",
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
        help="Model name (or set OPENAI_MODEL, default: deepseek-v3.2)",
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

    print("[1] Loading data...")
    enriched_messages = load_enriched_messages_jsonl(args.enriched)
    topic_stats = load_topic_stats(args.topics)

    # Get unique users with message counts
    user_counts: Counter[int] = Counter()
    user_nicknames: Dict[int, str] = {}
    for msg in enriched_messages:
        user_id = msg.get("sender_qq")
        if user_id:
            user_counts[user_id] += 1
            if user_id not in user_nicknames:
                user_nicknames[user_id] = msg.get("sender_nickname", f"User_{user_id}")

    # Filter users with sufficient activity (at least 10 messages)
    active_users = [
        (uid, count)
        for uid, count in user_counts.items()
        if count >= 10
    ]
    active_users.sort(key=lambda x: x[1], reverse=True)

    if args.max_users:
        active_users = active_users[:args.max_users]

    print(f"[2] Processing {len(active_users)} active users...")

    # Load existing awards if resuming
    existing_awards = {}
    if args.resume and Path(args.out).exists():
        with open(args.out, "r", encoding="utf-8") as f:
            existing_awards = {a["user_id"]: a for a in json.load(f)}
        print(f"    Resuming: {len(existing_awards)} awards already exist")

    # Initialize LLM client
    client = LLMClient(
        api_key=args.api_key,
        base_url=args.base_url,
        model=args.model,
        max_retries=args.max_retries,
        retry_delay=args.retry_delay,
        rate_limit_delay=args.rate_limit_delay,
    )

    # Generate awards
    awards = list(existing_awards.values())
    for idx, (user_id, msg_count) in enumerate(active_users, 1):
        if user_id in existing_awards:
            print(f"[{idx}/{len(active_users)}] Skipping user {user_id} (already done)")
            continue

        print(f"[{idx}/{len(active_users)}] Processing user {user_id} ({msg_count} messages)...")
        user_data = get_user_topics_and_quotes(user_id, enriched_messages, topic_stats)
        nickname = user_nicknames.get(user_id, f"User_{user_id}")

        award = generate_award(
            client,
            user_id,
            nickname,
            user_data["top_topics"],
            user_data["top_quotes"],
        )
        awards.append(award)

        # Save incrementally
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        write_json(args.out, awards)

    print(f"[done] Awards written to {args.out}")
    print(f"    Total awards: {len(awards)}")


if __name__ == "__main__":
    main()


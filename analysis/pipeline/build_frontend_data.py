#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Build frontend-ready JSON files from enriched data.
"""

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from .io import (
    ensure_dir,
    load_messages,
    load_segments,
    load_topic_stats,
    parse_ts,
    write_json,
)
from .stats import build_social_graph, compute_user_stats, enrich_topics


def load_enriched_messages(path: str) -> List[Dict[str, Any]]:
    """Load enriched_messages.jsonl."""
    messages = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                messages.append(json.loads(line))
    return messages


def build_meta(
    group_id: int,
    messages: List[Dict],
    topic_stats: Dict[int, Dict[str, Any]],
    enriched_messages: List[Dict],
) -> Dict[str, Any]:
    """Build meta.json."""
    if not messages:
        return {"group_id": group_id}

    timestamps = [parse_ts(m.get("timestamp", "")) for m in messages if m.get("timestamp")]
    start_ts = min(timestamps) if timestamps else None
    end_ts = max(timestamps) if timestamps else None

    # Count topics (excluding -1)
    valid_topics = {tid for tid in topic_stats.keys() if tid != -1}

    # Count unique users
    users = set(m.get("sender_qq") for m in messages if m.get("sender_qq"))

    return {
        "group_id": group_id,
        "total_messages": len(messages),
        "start_timestamp": start_ts.isoformat(sep=" ") if start_ts else None,
        "end_timestamp": end_ts.isoformat(sep=" ") if end_ts else None,
        "total_topics": len(valid_topics),
        "total_users": len(users),
    }


def build_timeline(
    enriched_topics: Dict[int, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build timeline.json: topics sorted by start_ts."""
    timeline = []
    for topic_id, topic in enriched_topics.items():
        timeline.append(topic)

    # Sort by start_ts
    timeline.sort(key=lambda t: parse_ts(t.get("start_ts", "")))
    return timeline


def build_users(
    user_stats: Dict[int, Dict[str, Any]],
    awards_path: str = None,
) -> Dict[str, Any]:
    """Build users.json, optionally merging LLM awards."""
    users = {}
    awards = {}
    if awards_path and Path(awards_path).exists():
        with open(awards_path, "r", encoding="utf-8") as f:
            awards_list = json.load(f)
            awards = {a["user_id"]: a for a in awards_list}

    for user_id, stats in user_stats.items():
        users[str(user_id)] = {
            **stats,
            "award": awards.get(user_id),
        }

    return users


def build_search_index(
    enriched_topics: Dict[int, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build search_index.json for Fuse.js."""
    index = []
    for topic_id, topic in enriched_topics.items():
        index.append({
            "topic_id": topic_id,
            "title": topic.get("title", ""),
            "summary": topic.get("summary", ""),
        })
    return index


def main():
    ap = argparse.ArgumentParser(description="Build frontend-ready JSON files")
    ap.add_argument(
        "--input",
        default="messages.json",
        help="Path to messages.json",
    )
    ap.add_argument(
        "--enriched",
        default="analysis/out_frontend/enriched_messages.jsonl",
        help="Path to enriched_messages.jsonl",
    )
    ap.add_argument(
        "--segments",
        default="analysis/out_topics/segments_with_topics.json",
        help="Path to segments_with_topics.json",
    )
    ap.add_argument(
        "--topics",
        default="analysis/out_topics/topic_stats.json",
        help="Path to topic_stats.json",
    )
    ap.add_argument(
        "--awards",
        default="analysis/out_frontend/users_awards.json",
        help="Path to users_awards.json (optional)",
    )
    ap.add_argument(
        "--topic-labels",
        default="analysis/out_frontend/topics_labels_extra.json",
        help="Path to topics_labels_extra.json (optional)",
    )
    ap.add_argument(
        "--out",
        default="analysis/out_frontend",
        help="Output directory",
    )

    args = ap.parse_args()

    print("[1] Loading data...")
    group_id, messages = load_messages(args.input)
    enriched_messages = load_enriched_messages(args.enriched)
    segments = load_segments(args.segments)
    topic_stats = load_topic_stats(args.topics)

    print("[2] Computing statistics...")
    enriched_topics = enrich_topics(topic_stats, enriched_messages, segments)
    user_stats = compute_user_stats(enriched_messages, topic_stats)
    graph_data = build_social_graph(enriched_messages)

    # Merge topic labels if available
    if args.topic_labels and Path(args.topic_labels).exists():
        print(f"[3] Merging topic labels from {args.topic_labels}...")
        with open(args.topic_labels, "r", encoding="utf-8") as f:
            topic_labels = {t["topic_id"]: t for t in json.load(f)}
        for topic_id, labels in topic_labels.items():
            if topic_id in enriched_topics:
                enriched_topics[topic_id].update(labels)

    print("[4] Building frontend files...")
    ensure_dir(args.out)

    meta = build_meta(group_id, messages, topic_stats, enriched_messages)
    write_json(f"{args.out}/meta.json", meta)

    timeline = build_timeline(enriched_topics)
    write_json(f"{args.out}/timeline.json", timeline)

    users = build_users(user_stats, args.awards)
    write_json(f"{args.out}/users.json", users)

    write_json(f"{args.out}/graph_data.json", graph_data)

    search_index = build_search_index(enriched_topics)
    write_json(f"{args.out}/search_index.json", search_index)

    print(f"[done] Frontend data written to {args.out}/")
    print("    - meta.json")
    print("    - timeline.json")
    print("    - users.json")
    print("    - graph_data.json")
    print("    - search_index.json")


if __name__ == "__main__":
    main()


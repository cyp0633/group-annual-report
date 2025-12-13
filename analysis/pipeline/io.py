#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
IO utilities for loading messages, segments, and topic stats.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


def parse_ts(ts: str) -> datetime:
    """Parse timestamp string to datetime."""
    return datetime.fromisoformat(ts)  # "YYYY-mm-dd HH:MM:SS"


def load_messages(path: str) -> Tuple[int, List[Dict[str, Any]]]:
    """Load messages from JSON file."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return int(data.get("group_id", -1)), list(data.get("messages", []))


def load_segments(path: str) -> List[Dict[str, Any]]:
    """Load segments_with_topics.json."""
    with open(path, "r", encoding="utf-8") as f:
        segments = json.load(f)
    # Sort by utter_seq_min for efficient scanning
    segments.sort(key=lambda s: s.get("utter_seq_min", 0))
    return segments


def load_topic_stats(path: str) -> Dict[int, Dict[str, Any]]:
    """Load topic_stats.json and return as dict keyed by topic_id."""
    with open(path, "r", encoding="utf-8") as f:
        stats_list = json.load(f)
    return {int(s["topic_id"]): s for s in stats_list}


def write_jsonl(path: str, items: List[Dict[str, Any]]):
    """Write items as JSONL (one JSON object per line)."""
    with open(path, "w", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")


def write_json(path: str, data: Any, indent: int = 2):
    """Write data as formatted JSON."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)


def ensure_dir(path: str):
    """Ensure directory exists."""
    Path(path).mkdir(parents=True, exist_ok=True)


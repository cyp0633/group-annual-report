#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
IO utilities for loading messages, segments, and topic stats.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .chatlab import is_chatlab_file, load_chatlab


def parse_ts(ts: str) -> datetime:
    """Parse timestamp string to datetime."""
    return datetime.fromisoformat(ts)  # "YYYY-mm-dd HH:MM:SS"


def load_messages(
    path: str,
    year: Optional[int] = None,
) -> Tuple[int, List[Dict[str, Any]]]:
    """
    Load messages from a ChatLab JSONL export or a messages.json of extract/extract.py.

    With `year`, only messages sent in that year are returned.
    """
    if is_chatlab_file(path):
        group_id, messages = load_chatlab(path, year=year)
    else:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        group_id = int(data.get("group_id", -1))
        messages = list(data.get("messages", []))
        if year is not None:
            messages = [m for m in messages if str(m.get("timestamp", "")).startswith(f"{year}-")]

    years = sorted({str(m["timestamp"])[:4] for m in messages if m.get("timestamp")})
    if year is not None and not messages:
        raise ValueError(f"No messages from {year} in {path}")
    if len(years) > 1:
        print(f"[warn] {path} spans {years[0]}-{years[-1]}; use --year to limit the report to one year")
    return group_id, messages


def load_previous_year_messages(path: str, year: Optional[int]) -> Optional[List[Dict[str, Any]]]:
    """
    Messages of the year before `year` from the same input, for year-on-year comparisons.

    None when no year was chosen, or when the input holds nothing from the year before.
    """
    if year is None:
        return None
    try:
        _, messages = load_messages(path, year=year - 1)
    except ValueError:
        print(f"[info] No messages from {year - 1} in {path}; skipping year-on-year comparison")
        return None
    return messages


def is_withdrawn(msg: Dict[str, Any]) -> bool:
    """True if the message was withdrawn, whether or not the time it took is known."""
    return bool(msg.get("withdrawn")) or msg.get("withdrawn_after") is not None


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


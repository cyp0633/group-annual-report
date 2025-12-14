#!/usr/bin/env python3
"""
Usage:
  python metric.py /path/to/messages.json

Supported input formats:
- NDJSON/JSONL (one message per line):
    {"timestamp": "2025-01-01 00:00:31", "sender_qq": 1207728869, "sender_nickname": "dd", "content": "新年快乐"}
- JSON object with messages array (like messages_1213.json):
    {"group_id": 489984069, "messages": [ { ... }, { ... } ]}
"""

import argparse
import json
import math
from collections import defaultdict
from datetime import datetime


def iter_messages(path):
    """Yield message dicts from either NDJSON or a JSON object with messages array."""
    with open(path, "r", encoding="utf-8") as f:
        prefix = f.read(256)
        f.seek(0)
        if prefix.lstrip().startswith("{"):
            try:
                obj = json.load(f)
                msgs = obj.get("messages")
                if isinstance(msgs, list):
                    for m in msgs:
                        if isinstance(m, dict):
                            yield m
                    return
            except Exception:
                f.seek(0)  # fall back to NDJSON if structured load fails

        # Fallback: NDJSON / JSONL
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                continue


def main(path):
    stats = defaultdict(
        lambda: {
            "qq_id": None,
            "nickname": None,
            "messages": 0,
            "active_days": set(),
            "total_chars": 0,
        }
    )
    first_ts = None
    last_ts = None

    for msg in iter_messages(path):
        qq_id = msg.get("sender_qq")
        if qq_id is None:
            continue  # skip messages without QQ ID
        
        nick = msg.get("sender_nickname", "").strip()
        ts_raw = msg.get("timestamp", "")
        txt = msg.get("content", "")
        
        try:
            # Parse timestamp format: "2025-01-01 00:00:31"
            ts = datetime.strptime(ts_raw, "%Y-%m-%d %H:%M:%S")
        except Exception:
            continue  # skip malformed timestamps

        if first_ts is None or ts < first_ts:
            first_ts = ts
        if last_ts is None or ts > last_ts:
            last_ts = ts

        rec = stats[qq_id]
        rec["qq_id"] = qq_id
        # Update nickname (use most recent one if it exists)
        if nick:
            rec["nickname"] = nick
        rec["messages"] += 1
        rec["active_days"].add(ts.date())
        rec["total_chars"] += len(txt)

    if first_ts is None or last_ts is None:
        print("No valid messages found.")
        return

    span_days = max(1, (last_ts.date() - first_ts.date()).days + 1)

    rows = []
    for qq_id, rec in stats.items():
        m = rec["messages"]
        d = len(rec["active_days"])
        c = rec["total_chars"]
        nick = rec["nickname"] or f"QQ_{qq_id}"
        # Normalize by window length so scores are comparable across timespans
        messages_per_day = m / span_days
        chars_per_day = c / span_days
        active_day_ratio = d / span_days  # 0..1
        # activity_score balances volume, consistency, and substance
        score = (
            0.5 * math.log1p(messages_per_day * 7)  # emphasize weekly cadence
            + 0.3 * (active_day_ratio * 10)        # up to ~3 when very consistent
            + 0.2 * math.log1p(chars_per_day / 50.0)
        )
        rows.append(
            {
                "qq_id": qq_id,
                "nickname": nick,
                "messages": m,
                "active_days": d,
                "span_days": span_days,
                "msgs_per_day": messages_per_day,
                "avg_len": c / m if m else 0,
                "score": score,
            }
        )

    rows.sort(key=lambda r: r["score"], reverse=True)
    
    # Output as Markdown table
    print(f"窗口天数: {span_days}")
    print("| QQ ID | 昵称 | 消息数 | 活跃天数 | 平均长度 | 日均消息 | 活跃度分数 |")
    print("|-------|------|--------|----------|----------|----------|------------|")
    for r in rows:
        # Escape pipe characters in nickname for markdown
        nick = r['nickname'].replace('|', '\\|')
        print(
            f"| {r['qq_id']} | {nick} | {r['messages']} | {r['active_days']} "
            f"| {r['avg_len']:.1f} | {r['msgs_per_day']:.2f} | {r['score']:.3f} |"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", help="NDJSON/JSONL chat log")
    args = parser.parse_args()
    main(args.path)

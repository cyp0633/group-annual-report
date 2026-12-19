#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Enrich messages with topic_id and segment_id labels.

This script maps messages to segments/topics based on utter_seq_min/utter_seq_max ranges.
"""

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .io import (
    ensure_dir,
    load_messages,
    load_segments,
    write_jsonl,
)


def _enrich_messages(
    messages: List[Dict],
    segments: List[Dict],
) -> Tuple[List[Dict], Dict[str, int]]:
    """Core enrichment logic shared by CLI and pipeline."""
    # Build segment lookup: segment_idx -> (topic_id, utter_seq_min, utter_seq_max)
    segment_lookup: List[Tuple[int, int, int]] = []
    for idx, seg in enumerate(segments):
        topic_id = seg.get("topic_id", -1)
        seq_min = seg.get("utter_seq_min")
        seq_max = seg.get("utter_seq_max")
        if seq_min is not None and seq_max is not None:
            segment_lookup.append((topic_id, seq_min, seq_max))

    # Sort messages by seq
    messages_sorted = sorted(messages, key=lambda m: m.get("seq", 0))

    # Two-pointer scan: for each message, find matching segment
    enriched = []
    seg_idx = 0
    unmatched_count = 0
    noise_count = 0

    for msg in messages_sorted:
        seq = msg.get("seq")
        if seq is None:
            enriched.append({**msg, "topic_id": None, "segment_id": None})
            unmatched_count += 1
            continue

        # Advance segment pointer until we find a segment that could contain this seq
        while seg_idx < len(segment_lookup) and segment_lookup[seg_idx][2] < seq:
            seg_idx += 1

        # Check if current segment contains this seq
        found = False
        if seg_idx < len(segment_lookup):
            topic_id, seq_min, seq_max = segment_lookup[seg_idx]
            if seq_min <= seq <= seq_max:
                enriched.append(
                    {
                        **msg,
                        "topic_id": topic_id,
                        "segment_id": seg_idx,
                        "is_noise": topic_id == -1,
                    }
                )
                if topic_id == -1:
                    noise_count += 1
                found = True

        if not found:
            # Try next segment (in case of overlap)
            if seg_idx + 1 < len(segment_lookup):
                topic_id, seq_min, seq_max = segment_lookup[seg_idx + 1]
                if seq_min <= seq <= seq_max:
                    enriched.append(
                        {
                            **msg,
                            "topic_id": topic_id,
                            "segment_id": seg_idx + 1,
                            "is_noise": topic_id == -1,
                        }
                    )
                    if topic_id == -1:
                        noise_count += 1
                    found = True

        if not found:
            enriched.append({**msg, "topic_id": None, "segment_id": None})
            unmatched_count += 1

    stats = {
        "total_messages": len(messages),
        "enriched_messages": len(enriched),
        "unmatched_messages": unmatched_count,
        "noise_messages": noise_count,
    }
    return enriched, stats


def _sanitize_enriched(enriched: List[Dict]) -> List[Dict]:
    """Drop sensitive fields before writing enriched_messages.jsonl."""
    keep_fields = [
        "seq",
        "sender_qq",
        "timestamp",
        "topic_id",
        "segment_id",
        "is_noise",
        "msg_type",
    ]
    return [{k: msg.get(k) for k in keep_fields if k in msg} for msg in enriched]


def enrich_messages(
    messages: List[Dict],
    segments: List[Dict],
    out_path: str,
    sanitize_for_output: bool = True,
) -> Dict[str, int]:
    """
    Enrich messages with topic_id and segment_id.

    Returns stats dict with counts. The written JSONL is sanitized by default.
    """
    enriched, stats = _enrich_messages(messages, segments)

    # Write enriched messages (sanitized by default)
    ensure_dir(str(Path(out_path).parent))
    payload = _sanitize_enriched(enriched) if sanitize_for_output else enriched
    write_jsonl(out_path, payload)

    return stats


def enrich_messages_with_data(
    messages: List[Dict],
    segments: List[Dict],
    out_path: str,
    sanitize_for_output: bool = True,
) -> Tuple[List[Dict], Dict[str, int]]:
    """
    Enrich messages and return the in-memory data for downstream stats, while
    writing a sanitized JSONL to disk.
    """
    enriched, stats = _enrich_messages(messages, segments)

    ensure_dir(str(Path(out_path).parent))
    payload = _sanitize_enriched(enriched) if sanitize_for_output else enriched
    write_jsonl(out_path, payload)

    return enriched, stats


def main():
    ap = argparse.ArgumentParser(
        description="Enrich messages with topic_id and segment_id"
    )
    ap.add_argument(
        "--input",
        required=True,
        help="Path to a ChatLab JSONL export or messages.json",
    )
    ap.add_argument(
        "--year",
        type=int,
        default=None,
        help="Only use messages sent in this year (default: all messages)",
    )
    ap.add_argument(
        "--segments",
        default="analysis/out_topics/segments_with_topics.json",
        help="Path to segments_with_topics.json",
    )
    ap.add_argument(
        "--out",
        default="analysis/out_frontend/enriched_messages.jsonl",
        help="Output path for enriched messages (JSONL)",
    )

    args = ap.parse_args()

    print(f"[1] Loading messages from {args.input}")
    group_id, messages = load_messages(args.input, year=args.year)
    print(f"    Group ID: {group_id}, Messages: {len(messages)}")

    print(f"[2] Loading segments from {args.segments}")
    segments = load_segments(args.segments)
    print(f"    Segments: {len(segments)}")

    print(f"[3] Enriching messages...")
    stats = enrich_messages(messages, segments, args.out)

    print(f"[done] Enriched messages written to {args.out}")
    print(f"    Stats: {stats}")


if __name__ == "__main__":
    main()

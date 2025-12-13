#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Compute statistics: topic enrichment, user stats, and social graph.
"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from .io import parse_ts


def enrich_topics(
    topic_stats: Dict[int, Dict[str, Any]],
    enriched_messages: List[Dict[str, Any]],
    segments: List[Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    """
    Enrich topic stats with:
    - top_speaker: user_id with most messages in this topic
    - intensity: messages / duration_minutes
    - hot_reply: most referenced message seq (with text and author)
    - top_segments: top N segments by message_count
    """
    # Build topic -> messages mapping
    topic_messages: Dict[int, List[Dict]] = defaultdict(list)
    for msg in enriched_messages:
        topic_id = msg.get("topic_id")
        if topic_id is not None and topic_id != -1:
            topic_messages[topic_id].append(msg)

    # Build topic -> segments mapping
    topic_segments: Dict[int, List[Dict]] = defaultdict(list)
    for seg in segments:
        topic_id = seg.get("topic_id", -1)
        if topic_id != -1:
            topic_segments[topic_id].append(seg)

    enriched = {}
    for topic_id, stats in topic_stats.items():
        if topic_id == -1:
            continue  # Skip noise topic

        msgs = topic_messages.get(topic_id, [])
        segs = topic_segments.get(topic_id, [])

        # top_speaker
        speaker_counts = Counter(msg.get("sender_qq") for msg in msgs if msg.get("sender_qq"))
        top_speaker = speaker_counts.most_common(1)[0][0] if speaker_counts else None

        # intensity
        start_ts = parse_ts(stats["start_ts"])
        end_ts = parse_ts(stats["end_ts"])
        duration_minutes = max(1, (end_ts - start_ts).total_seconds() / 60)
        intensity = len(msgs) / duration_minutes

        # hot_reply: count references (reply_seq or quote_seq)
        reply_targets: Counter[int] = Counter()
        reply_info: Dict[int, Dict[str, Any]] = {}  # seq -> {text, sender_qq, sender_nickname}
        for msg in msgs:
            for ref_field in ["reply_seq", "quote_seq"]:
                ref_seq = msg.get(ref_field)
                if ref_seq:
                    reply_targets[ref_seq] += 1
                    # Try to find the referenced message
                    if ref_seq not in reply_info:
                        for m in enriched_messages:
                            if m.get("seq") == ref_seq:
                                reply_info[ref_seq] = {
                                    "text": m.get("content", ""),
                                    "sender_qq": m.get("sender_qq"),
                                    "sender_nickname": m.get("sender_nickname", ""),
                                }
                                break

        hot_reply_seq = reply_targets.most_common(1)[0][0] if reply_targets else None
        hot_reply = None
        if hot_reply_seq and hot_reply_seq in reply_info:
            hot_reply = {
                "seq": hot_reply_seq,
                **reply_info[hot_reply_seq],
                "reference_count": reply_targets[hot_reply_seq],
            }

        # top_segments: top 5 by message_count
        top_segments = sorted(
            segs,
            key=lambda s: s.get("message_count", 0),
            reverse=True,
        )[:5]
        top_segments_data = [
            {
                "text_preview": s.get("text_preview", "")[:200],  # Truncate
                "start_ts": s.get("start_ts"),
                "end_ts": s.get("end_ts"),
                "message_count": s.get("message_count", 0),
                "participants_count": s.get("participants_count", 0),
            }
            for s in top_segments
        ]

        enriched[topic_id] = {
            **stats,
            "top_speaker": top_speaker,
            "intensity": round(intensity, 2),
            "hot_reply": hot_reply,
            "top_segments": top_segments_data,
        }

    return enriched


def compute_user_stats(
    enriched_messages: List[Dict[str, Any]],
    topic_stats: Dict[int, Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    """
    Compute per-user statistics:
    - message_count
    - topic_participation_count (excluding -1)
    - reply_received_count
    - reply_sent_count
    - longest_gap_break: max time gap between consecutive messages
    """
    user_stats: Dict[int, Dict[str, Any]] = defaultdict(
        lambda: {
            "message_count": 0,
            "topics": set(),
            "reply_received": 0,
            "reply_sent": 0,
            "messages": [],
        }
    )

    # Build seq -> message lookup for reply tracking
    seq_to_msg: Dict[int, Dict] = {}
    for msg in enriched_messages:
        seq = msg.get("seq")
        if seq:
            seq_to_msg[seq] = msg

    # First pass: collect basic stats
    for msg in enriched_messages:
        user_id = msg.get("sender_qq")
        if not user_id:
            continue

        stats = user_stats[user_id]
        stats["message_count"] += 1
        stats["messages"].append(msg)

        topic_id = msg.get("topic_id")
        if topic_id is not None and topic_id != -1:
            stats["topics"].add(topic_id)

        # Count reply/quote sent
        if msg.get("reply_seq") or msg.get("quote_seq"):
            stats["reply_sent"] += 1

        # Count reply/quote received (others replying to this message)
        seq = msg.get("seq")
        if seq:
            # This will be counted in second pass
            pass

    # Second pass: count replies received
    for msg in enriched_messages:
        for ref_field in ["reply_seq", "quote_seq"]:
            ref_seq = msg.get(ref_field)
            if ref_seq and ref_seq in seq_to_msg:
                target_user = seq_to_msg[ref_seq].get("sender_qq")
                if target_user:
                    user_stats[target_user]["reply_received"] += 1

    # Compute longest_gap_break for each user
    result = {}
    for user_id, stats in user_stats.items():
        messages = sorted(stats["messages"], key=lambda m: m.get("timestamp", ""))
        longest_gap = timedelta(0)
        gap_start = None
        gap_end = None

        for i in range(1, len(messages)):
            prev_ts = parse_ts(messages[i - 1].get("timestamp", ""))
            curr_ts = parse_ts(messages[i].get("timestamp", ""))
            gap = curr_ts - prev_ts
            if gap > longest_gap:
                longest_gap = gap
                gap_start = prev_ts
                gap_end = curr_ts

        result[user_id] = {
            "user_id": user_id,
            "message_count": stats["message_count"],
            "topic_participation_count": len(stats["topics"]),
            "reply_received_count": stats["reply_received"],
            "reply_sent_count": stats["reply_sent"],
            "longest_gap_break_hours": round(longest_gap.total_seconds() / 3600, 1) if longest_gap else 0,
            "longest_gap_break_start": gap_start.isoformat(sep=" ") if gap_start else None,
            "longest_gap_break_end": gap_end.isoformat(sep=" ") if gap_end else None,
        }

        # Add nickname from most recent message
        if messages:
            result[user_id]["nickname"] = messages[-1].get("sender_nickname", "")

    return result


def build_social_graph(
    enriched_messages: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Build social network graph from reply/quote relationships.

    Returns:
        {
            "nodes": [{"id": user_id, "name": nickname, ...}],
            "edges": [{"source": user_id, "target": user_id, "weight": count}]
        }
    """
    # Build user info
    user_info: Dict[int, Dict[str, Any]] = {}
    for msg in enriched_messages:
        user_id = msg.get("sender_qq")
        if user_id and user_id not in user_info:
            user_info[user_id] = {
                "id": user_id,
                "name": msg.get("sender_nickname", f"User_{user_id}"),
            }

    # Build edges: A -> B means A replies/quotes B
    edges: Dict[Tuple[int, int], int] = defaultdict(int)
    seq_to_user: Dict[int, int] = {}

    # First pass: build seq -> user mapping
    for msg in enriched_messages:
        seq = msg.get("seq")
        user_id = msg.get("sender_qq")
        if seq and user_id:
            seq_to_user[seq] = user_id

    # Second pass: count edges
    for msg in enriched_messages:
        sender = msg.get("sender_qq")
        if not sender:
            continue

        for ref_field in ["reply_seq", "quote_seq"]:
            ref_seq = msg.get(ref_field)
            if ref_seq and ref_seq in seq_to_user:
                target = seq_to_user[ref_seq]
                if sender != target:  # Exclude self-replies
                    edges[(sender, target)] += 1

    # Convert to list format
    nodes = list(user_info.values())
    edges_list = [
        {"source": src, "target": tgt, "weight": weight}
        for (src, tgt), weight in edges.items()
    ]

    return {"nodes": nodes, "edges": edges_list}


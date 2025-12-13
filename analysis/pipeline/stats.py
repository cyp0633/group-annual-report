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
    # Build seq -> message lookup (optimization: avoid O(n^2) scan)
    seq_to_msg: Dict[int, Dict[str, Any]] = {}
    for msg in enriched_messages:
        seq = msg.get("seq")
        if seq is not None:
            seq_to_msg[seq] = msg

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

        # hot_reply: count references (reply_seq or quote_seq) - optimized with seq_to_msg
        reply_targets: Counter[int] = Counter()
        for msg in msgs:
            for ref_field in ["reply_seq", "quote_seq"]:
                ref_seq = msg.get(ref_field)
                if ref_seq:
                    reply_targets[ref_seq] += 1

        hot_reply_seq = reply_targets.most_common(1)[0][0] if reply_targets else None
        hot_reply = None
        if hot_reply_seq and hot_reply_seq in seq_to_msg:
            ref_msg = seq_to_msg[hot_reply_seq]
            hot_reply = {
                "seq": hot_reply_seq,
                "text": ref_msg.get("content", ""),
                "sender_qq": ref_msg.get("sender_qq"),
                "sender_nickname": ref_msg.get("sender_nickname", ""),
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


def compute_global_stats(
    messages: List[Dict[str, Any]],
    enriched_messages: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Compute global statistics:
    - date_series: daily message counts, active users, active topics
    - month_series: monthly aggregates
    - hour_heatmap: 7x24 matrix (weekday x hour)
    - total_by_hour: hourly totals
    - top_active_hours: top hours by message count
    """
    # Build enriched message lookup by seq for topic_id
    seq_to_enriched: Dict[int, Dict[str, Any]] = {}
    for msg in enriched_messages:
        seq = msg.get("seq")
        if seq is not None:
            seq_to_enriched[seq] = msg

    # Daily stats
    date_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "message_count": 0,
            "active_users": set(),
            "active_topics": set(),
        }
    )

    # Monthly stats
    month_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "message_count": 0,
            "active_users": set(),
            "active_topics": set(),
        }
    )

    # Hour heatmap: weekday (0=Monday) x hour (0-23)
    hour_heatmap: List[List[int]] = [[0] * 24 for _ in range(7)]
    total_by_hour: List[int] = [0] * 24

    for msg in messages:
        timestamp = msg.get("timestamp")
        if not timestamp:
            continue

        try:
            ts = parse_ts(timestamp)
        except Exception:
            continue

        # Date key
        date_key = ts.date().isoformat()
        month_key = f"{ts.year}-{ts.month:02d}"

        # Update daily/monthly stats
        date_stats[date_key]["message_count"] += 1
        month_stats[month_key]["message_count"] += 1

        sender_qq = msg.get("sender_qq")
        if sender_qq:
            date_stats[date_key]["active_users"].add(sender_qq)
            month_stats[month_key]["active_users"].add(sender_qq)

        # Get topic_id from enriched message
        seq = msg.get("seq")
        if seq and seq in seq_to_enriched:
            topic_id = seq_to_enriched[seq].get("topic_id")
            if topic_id is not None and topic_id != -1:
                date_stats[date_key]["active_topics"].add(topic_id)
                month_stats[month_key]["active_topics"].add(topic_id)

        # Hour heatmap
        weekday = ts.weekday()  # 0=Monday, 6=Sunday
        hour = ts.hour
        hour_heatmap[weekday][hour] += 1
        total_by_hour[hour] += 1

    # Convert to list format
    date_series = [
        {
            "date": date,
            "message_count": stats["message_count"],
            "active_users": len(stats["active_users"]),
            "active_topics": len(stats["active_topics"]),
        }
        for date, stats in sorted(date_stats.items())
    ]

    month_series = [
        {
            "month": month,
            "message_count": stats["message_count"],
            "active_users": len(stats["active_users"]),
            "active_topics": len(stats["active_topics"]),
        }
        for month, stats in sorted(month_stats.items())
    ]

    # Top active hours
    top_active_hours = sorted(
        [
            {"hour": hour, "message_count": count}
            for hour, count in enumerate(total_by_hour)
        ],
        key=lambda x: x["message_count"],
        reverse=True,
    )[:10]

    return {
        "date_series": date_series,
        "month_series": month_series,
        "hour_heatmap": hour_heatmap,
        "total_by_hour": total_by_hour,
        "top_active_hours": top_active_hours,
    }


def compute_topic_metrics_extra(
    topic_stats: Dict[int, Dict[str, Any]],
    enriched_messages: List[Dict[str, Any]],
    segments: List[Dict[str, Any]],
    revival_gap_hours: float = 24.0,
    top_participants_n: int = 8,
    highlight_quotes_k: int = 5,
) -> Dict[int, Dict[str, Any]]:
    """
    Compute extra topic metrics:
    - duration_hours: topic duration in hours
    - revival_count: number of times topic was revived (gap > revival_gap_hours)
    - top_participants: top N participants by message count
    - highlight_quotes: top K most referenced messages
    - firestarter_user_id: user who sent the first message in the topic
    """
    # Build seq -> message lookup
    seq_to_msg: Dict[int, Dict[str, Any]] = {}
    for msg in enriched_messages:
        seq = msg.get("seq")
        if seq is not None:
            seq_to_msg[seq] = msg

    # Build topic -> messages mapping
    topic_messages: Dict[int, List[Dict]] = defaultdict(list)
    for msg in enriched_messages:
        topic_id = msg.get("topic_id")
        if topic_id is not None and topic_id != -1:
            topic_messages[topic_id].append(msg)

    # Build topic -> segments mapping (sorted by start_ts)
    topic_segments: Dict[int, List[Dict]] = defaultdict(list)
    for seg in segments:
        topic_id = seg.get("topic_id", -1)
        if topic_id != -1:
            topic_segments[topic_id].append(seg)

    # Sort segments by start_ts for each topic
    for topic_id in topic_segments:
        topic_segments[topic_id].sort(
            key=lambda s: parse_ts(s.get("start_ts", ""))
        )

    result = {}
    for topic_id, stats in topic_stats.items():
        if topic_id == -1:
            continue

        msgs = topic_messages.get(topic_id, [])
        segs = topic_segments.get(topic_id, [])

        # duration_hours
        start_ts = parse_ts(stats["start_ts"])
        end_ts = parse_ts(stats["end_ts"])
        duration_hours = (end_ts - start_ts).total_seconds() / 3600.0

        # revival_count: count gaps between segments > revival_gap_hours
        revival_count = 0
        for i in range(1, len(segs)):
            prev_end = parse_ts(segs[i - 1].get("end_ts", ""))
            curr_start = parse_ts(segs[i].get("start_ts", ""))
            gap_hours = (curr_start - prev_end).total_seconds() / 3600.0
            if gap_hours > revival_gap_hours:
                revival_count += 1

        # top_participants
        speaker_counts = Counter(
            msg.get("sender_qq") for msg in msgs if msg.get("sender_qq")
        )
        top_participants = [
            {"user_id": user_id, "message_count": count}
            for user_id, count in speaker_counts.most_common(top_participants_n)
        ]

        # highlight_quotes: top K most referenced messages
        reply_targets: Counter[int] = Counter()
        for msg in msgs:
            for ref_field in ["reply_seq", "quote_seq"]:
                ref_seq = msg.get(ref_field)
                if ref_seq:
                    reply_targets[ref_seq] += 1

        highlight_quotes = []
        for ref_seq, count in reply_targets.most_common(highlight_quotes_k):
            if ref_seq in seq_to_msg:
                ref_msg = seq_to_msg[ref_seq]
                highlight_quotes.append({
                    "seq": ref_seq,
                    "text": ref_msg.get("content", ""),
                    "sender_qq": ref_msg.get("sender_qq"),
                    "sender_nickname": ref_msg.get("sender_nickname", ""),
                    "reference_count": count,
                })

        # firestarter_user_id: first message sender (by seq or timestamp)
        firestarter_user_id = None
        if msgs:
            # Sort by seq (more reliable than timestamp)
            sorted_msgs = sorted(
                msgs,
                key=lambda m: (m.get("seq", float("inf")), m.get("timestamp", ""))
            )
            first_msg = sorted_msgs[0]
            firestarter_user_id = first_msg.get("sender_qq")

        result[topic_id] = {
            "topic_id": topic_id,
            "duration_hours": round(duration_hours, 2),
            "revival_count": revival_count,
            "top_participants": top_participants,
            "highlight_quotes": highlight_quotes,
            "firestarter_user_id": firestarter_user_id,
        }

    return result


def compute_user_persona(
    enriched_messages: List[Dict[str, Any]],
    topic_stats: Dict[int, Dict[str, Any]],
    segments: List[Dict[str, Any]],
    top_topics_n: int = 5,
    top_quoted_k: int = 5,
) -> Dict[int, Dict[str, Any]]:
    """
    Compute user persona metrics:
    - top_topics: top N topics by message count
    - active_hours: hourly message distribution (24 elements)
    - firestarter_topics_count: number of topics user started
    - reviver_count: number of times user revived a topic (started new segment after gap)
    - top_quoted_messages: top K messages by reference count
    """
    # Build seq -> message lookup
    seq_to_msg: Dict[int, Dict[str, Any]] = {}
    for msg in enriched_messages:
        seq = msg.get("seq")
        if seq is not None:
            seq_to_msg[seq] = msg

    # Build user -> messages mapping
    user_messages: Dict[int, List[Dict]] = defaultdict(list)
    for msg in enriched_messages:
        user_id = msg.get("sender_qq")
        if user_id:
            user_messages[user_id].append(msg)

    # Build topic -> segments mapping (sorted by start_ts)
    topic_segments: Dict[int, List[Dict]] = defaultdict(list)
    for seg in segments:
        topic_id = seg.get("topic_id", -1)
        if topic_id != -1:
            topic_segments[topic_id].append(seg)

    for topic_id in topic_segments:
        topic_segments[topic_id].sort(
            key=lambda s: parse_ts(s.get("start_ts", ""))
        )

    # Build topic -> first message mapping (for firestarter)
    topic_first_msg: Dict[int, Dict[str, Any]] = {}
    for msg in enriched_messages:
        topic_id = msg.get("topic_id")
        if topic_id is not None and topic_id != -1:
            if topic_id not in topic_first_msg:
                topic_first_msg[topic_id] = msg
            else:
                # Compare by seq
                current_seq = topic_first_msg[topic_id].get("seq", float("inf"))
                new_seq = msg.get("seq", float("inf"))
                if new_seq < current_seq:
                    topic_first_msg[topic_id] = msg

    # Count references to each message
    message_ref_counts: Counter[int] = Counter()
    for msg in enriched_messages:
        for ref_field in ["reply_seq", "quote_seq"]:
            ref_seq = msg.get(ref_field)
            if ref_seq:
                message_ref_counts[ref_seq] += 1

    result = {}
    for user_id, msgs in user_messages.items():
        # top_topics
        topic_counts = Counter(
            msg.get("topic_id")
            for msg in msgs
            if msg.get("topic_id") is not None and msg.get("topic_id") != -1
        )
        top_topics = [
            {
                "topic_id": topic_id,
                "message_count": count,
                "rank": rank + 1,
            }
            for rank, (topic_id, count) in enumerate(
                topic_counts.most_common(top_topics_n)
            )
        ]

        # active_hours: hourly distribution
        active_hours = [0] * 24
        for msg in msgs:
            timestamp = msg.get("timestamp")
            if timestamp:
                try:
                    ts = parse_ts(timestamp)
                    active_hours[ts.hour] += 1
                except Exception:
                    pass

        # firestarter_topics_count
        firestarter_topics_count = sum(
            1
            for topic_id, first_msg in topic_first_msg.items()
            if first_msg.get("sender_qq") == user_id
        )

        # reviver_count: count segments where user sent first message after gap
        reviver_count = 0
        user_topics = set(msg.get("topic_id") for msg in msgs if msg.get("topic_id") is not None and msg.get("topic_id") != -1)
        for topic_id in user_topics:
            segs = topic_segments.get(topic_id, [])
            if len(segs) < 2:
                continue
            for i in range(1, len(segs)):
                prev_end = parse_ts(segs[i - 1].get("end_ts", ""))
                curr_start = parse_ts(segs[i].get("start_ts", ""))
                gap_hours = (curr_start - prev_end).total_seconds() / 3600.0
                if gap_hours > 24.0:  # Revival gap threshold
                    # Check if user sent first message in this segment
                    seg_start_seq = segs[i].get("utter_seq_min")
                    if seg_start_seq:
                        # Find first message in this segment
                        for msg in msgs:
                            if msg.get("seq") == seg_start_seq:
                                reviver_count += 1
                                break

        # top_quoted_messages: user's messages that were most referenced
        user_quoted = []
        for msg in msgs:
            seq = msg.get("seq")
            if seq and seq in message_ref_counts:
                count = message_ref_counts[seq]
                if count > 0:
                    user_quoted.append({
                        "seq": seq,
                        "text": msg.get("content", ""),
                        "reference_count": count,
                    })
        user_quoted.sort(key=lambda x: x["reference_count"], reverse=True)
        top_quoted_messages = user_quoted[:top_quoted_k]

        result[user_id] = {
            "user_id": user_id,
            "top_topics": top_topics,
            "active_hours": active_hours,
            "firestarter_topics_count": firestarter_topics_count,
            "reviver_count": reviver_count,
            "top_quoted_messages": top_quoted_messages,
        }

    return result


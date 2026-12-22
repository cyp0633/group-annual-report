#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Compute statistics: topic enrichment, user stats, and social graph.
"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Tuple
import re
from urllib.parse import urlsplit

from .io import is_withdrawn, parse_ts


# Count message length in a mixed-language context: CJK by character, Latin by word
_CJK_CHAR_PATTERN = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\u3040-\u30ff\uac00-\ud7af]")
_LATIN_WORD_PATTERN = re.compile(r"[A-Za-z]+")


def count_mixed_length(text: str) -> int:
    if not text:
        return 0
    cjk_chars = _CJK_CHAR_PATTERN.findall(text)
    latin_words = _LATIN_WORD_PATTERN.findall(text)
    return len(cjk_chars) + len(latin_words)


# <...> placeholders that the extractors write for anything that is not typed text
_PLACEHOLDER_PATTERN = re.compile(
    r"<(?:AT|图片|表情|语音|文件|分享|聊天记录|动态|动态消息|引用消息|应用消息|系统消息"
    r"|精华消息|撤回消息|Markdown消息)(?:[ :][^>]*)?>"
)
_QQ_FACE_PATTERN = re.compile(r"<表情(?:: [^>]*)?>")
_EMOJI_PATTERN = re.compile(
    r"[0-9#*]\uFE0F?\u20E3"  # keycaps
    r"|[\U0001F1E6-\U0001F1FF]{2}"  # flags
    r"|(?:"
    r"[\U0001F000-\U0001FAFF"
    # Older symbols that Unicode displays as emoji by default
    r"\u231A\u231B\u23E9-\u23EC\u23F0\u23F3\u25FD\u25FE\u2614\u2615\u2648-\u2653\u267F\u2693"
    r"\u26A1\u26AA\u26AB\u26BD\u26BE\u26C4\u26C5\u26CE\u26D4\u26EA\u26F2\u26F3\u26F5\u26FA\u26FD"
    r"\u2705\u270A\u270B\u2728\u274C\u274E\u2753-\u2755\u2757\u2795-\u2797\u27B0\u27BF"
    r"\u2B1B\u2B1C\u2B50\u2B55]"
    # Other symbols are emoji only when followed by a variation selector
    r"|[\u203C-\u3299]\uFE0F"
    r")"
    # Skin tones and joined emoji belong to the same emoji
    r"[\uFE0F\U0001F3FB-\U0001F3FF]*(?:\u200D\S[\uFE0F\U0001F3FB-\U0001F3FF]*)*"
)


def typed_text(content: str | None) -> str:
    """Message content without placeholders, i.e. only what the sender typed."""
    return _PLACEHOLDER_PATTERN.sub("", content or "").strip()


def count_emoji(content: str | None) -> int:
    """Count QQ faces and Unicode emoji that the sender used (not those in shared titles)."""
    return len(_QQ_FACE_PATTERN.findall(content or "")) + len(_EMOJI_PATTERN.findall(typed_text(content)))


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
        participants = list(speaker_counts.keys())

        # intensity
        # FIX: Calculate duration as sum of segments, not total span
        total_seconds = 0
        for s in segs:
            s_start = parse_ts(s.get("start_ts", ""))
            s_end = parse_ts(s.get("end_ts", ""))
            seg_dur = (s_end - s_start).total_seconds()
            total_seconds += seg_dur  # Sum actual segment durations
            
        # Apply minimum to total duration, not per-segment
        duration_minutes = max(1, total_seconds / 60)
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
            "participants": participants,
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
            "withdrawn": 0,
            "featured_count": 0,
        }
    )

    def _normalize_content(text: str | None) -> str:
        """
        Best-effort normalization for repeat detection.

        Returns "" for messages without typed text: all images and most QQ faces share
        one placeholder, so they would look like repeats of each other.
        """
        if not typed_text(text):
            return ""
        text = " ".join(str(text).split())  # Collapse whitespace
        return text.strip().lower()

    # Track when and by whom each normalized content was last sent (global, not per-user)
    last_seen_by_content: Dict[str, Tuple[datetime, int]] = {}
    repeat_counts: Counter[int] = Counter()
    repeat_window = timedelta(minutes=15)

    def _get_ts(msg: Dict[str, Any]) -> datetime | None:
        ts_raw = msg.get("timestamp")
        if not ts_raw:
            return None
        try:
            return parse_ts(ts_raw)
        except Exception:
            return None

    # Build seq -> message lookup for reply tracking and featured message tracking
    seq_to_msg: Dict[int, Dict] = {}
    for msg in enriched_messages:
        seq = msg.get("seq")
        if seq:
            seq_to_msg[seq] = msg

    # First pass: collect basic stats and detect repeats of other users (within 15 minutes)
    for msg in sorted(enriched_messages, key=lambda m: (_get_ts(m) or datetime.min, m.get("seq") or 0)):
        user_id = msg.get("sender_qq")
        if not user_id:
            continue

        stats = user_stats[user_id]
        stats["message_count"] += 1
        stats["messages"].append(msg)

        if is_withdrawn(msg):
            stats["withdrawn"] += 1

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

        # Repeat detection
        normalized = _normalize_content(msg.get("content"))
        msg_ts = _get_ts(msg)
        if normalized and msg_ts:
            prev = last_seen_by_content.get(normalized)
            if prev and prev[1] != user_id and (msg_ts - prev[0]) <= repeat_window:
                repeat_counts[user_id] += 1
            last_seen_by_content[normalized] = (msg_ts, user_id)

    # Second pass: count replies received
    for msg in enriched_messages:
        for ref_field in ["reply_seq", "quote_seq"]:
            ref_seq = msg.get(ref_field)
            if ref_seq and ref_seq in seq_to_msg:
                target_user = seq_to_msg[ref_seq].get("sender_qq")
                if target_user:
                    user_stats[target_user]["reply_received"] += 1

    # Third pass: count featured messages from system messages
    for msg in enriched_messages:
        if msg.get("msg_type") == "system":
            content_data = msg.get("content_data", {})
            system_data = content_data.get("system", {})
            if system_data.get("type") == "featured_message":
                target_qq = system_data.get("target_qq")
                if target_qq and target_qq in user_stats:
                    user_stats[target_qq]["featured_count"] += 1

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
            "withdrawn_message_count": stats["withdrawn"],
            "featured_message_count": stats["featured_count"],
            "repeat_count": int(repeat_counts.get(user_id, 0)),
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
    def _sort_key(msg: Dict[str, Any]):
        """Ensure we traverse messages chronologically so the latest nickname wins."""
        try:
            ts = parse_ts(msg.get("timestamp", ""))
        except Exception:
            ts = datetime.min
        try:
            seq = int(msg.get("seq") or 0)
        except Exception:
            seq = 0
        return (ts, seq)

    # Build user info
    user_info: Dict[int, Dict[str, Any]] = {}
    for msg in sorted(enriched_messages, key=_sort_key):
        user_id = msg.get("sender_qq")
        if not user_id:
            continue

        nickname = str(msg.get("sender_nickname") or "").strip()
        if user_id not in user_info:
            user_info[user_id] = {
                "id": user_id,
                "name": nickname or f"User_{user_id}",
            }
        elif nickname:
            # Always prefer the latest non-empty nickname
            user_info[user_id]["name"] = nickname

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

    # Monthly per-user aggregates (for awards / rankings)
    month_user_message_counts: Dict[str, Counter[int]] = defaultdict(Counter)
    month_user_length_counts: Dict[str, Counter[int]] = defaultdict(Counter)

    def _top(counter: Counter[int]) -> Dict[str, int] | None:
        if not counter:
            return None
        user_id, value = counter.most_common(1)[0]
        return {"user_id": int(user_id), "value": int(value)}

    for msg in enriched_messages:
        timestamp = msg.get("timestamp")
        user_id = msg.get("sender_qq")
        if not timestamp or not user_id:
            continue

        try:
            ts = parse_ts(timestamp)
        except Exception:
            continue

        month_key = f"{ts.year}-{ts.month:02d}"
        month_user_message_counts[month_key][int(user_id)] += 1
        month_user_length_counts[month_key][int(user_id)] += count_mixed_length(
            msg.get("content", "") or ""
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
            "top_speaker": {
                "by_messages": _top(month_user_message_counts.get(month, Counter())),
                "by_length": _top(month_user_length_counts.get(month, Counter())),
            },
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
) -> Dict[int, Dict[str, Any]]:
    """
    Compute extra topic metrics:
    - duration_hours: topic duration in hours
    - revival_count: number of times topic was revived (gap > revival_gap_hours)
    - top_participants: top N participants by message count
    """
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
        # FIX: Calculate duration as sum of segments
        total_seconds = 0
        for s in segs:
            s_start = parse_ts(s.get("start_ts", ""))
            s_end = parse_ts(s.get("end_ts", ""))
            seg_dur = (s_end - s_start).total_seconds()
            total_seconds += seg_dur  # Sum actual segment durations
            
        # Apply minimum to total duration, not per-segment
        duration_hours = max(0, total_seconds) / 3600.0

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

        result[topic_id] = {
            "topic_id": topic_id,
            "duration_hours": round(duration_hours, 2),
            "revival_count": revival_count,
            "top_participants": top_participants,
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


def compute_user_messaging_style(
    enriched_messages: List[Dict[str, Any]],
    user_persona: Dict[int, Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    """
    Compute messaging style metrics for each user:
    - avg_message_length_words
    - emoji_count, emoji_density
    - question_rate, exclamation_rate
    - reply_rate (reply/quote share)
    - median_reply_latency_seconds
    - max_consecutive_messages
    - chronotype_hour, chronotype_label
    """
    import statistics
    _re_url = re.compile(r"(https?://\\S+|www\\.\\S+)", re.IGNORECASE)
    

    # Build user -> messages mapping
    user_messages: Dict[int, List[Dict]] = defaultdict(list)
    for msg in enriched_messages:
        user_id = msg.get("sender_qq")
        if user_id:
            user_messages[user_id].append(msg)

    # Precompute max consecutive messages per user over the full, global timeline.
    # NOTE: consecutive must be measured against other users' messages; computing it
    # within per-user message lists would incorrectly yield "total messages".
    def _safe_sort_key(m: Dict[str, Any]):
        try:
            ts = parse_ts(m.get("timestamp", ""))
        except Exception:
            ts = datetime.min
        try:
            seq = int(m.get("seq") or 0)
        except Exception:
            seq = 0
        return (ts, seq)

    global_sorted = sorted(
        (m for m in enriched_messages if m.get("sender_qq")),
        key=_safe_sort_key,
    )
    max_consecutive_by_user: Dict[int, int] = defaultdict(int)
    prev_sender: int | None = None
    current_consecutive = 0
    for msg in global_sorted:
        sender = msg.get("sender_qq")
        if not sender:
            continue
        if sender == prev_sender:
            current_consecutive += 1
        else:
            prev_sender = sender
            current_consecutive = 1
        if current_consecutive > max_consecutive_by_user[sender]:
            max_consecutive_by_user[sender] = current_consecutive

    # Build seq -> message lookup for reply latency
    seq_to_msg: Dict[int, Dict] = {}
    for msg in enriched_messages:
        seq = msg.get("seq")
        if seq:
            seq_to_msg[seq] = msg
    
    result = {}
    for user_id, msgs in user_messages.items():
        # Sort messages by timestamp
        sorted_msgs = sorted(msgs, key=lambda m: m.get("timestamp", ""))
        
        # Message length (CJK counts as characters, Latin counts as words)
        msg_length_counts = []
        for msg in sorted_msgs:
            content = msg.get("content", "")
            if content:
                msg_length_counts.append(count_mixed_length(content))
        avg_length = statistics.mean(msg_length_counts) if msg_length_counts else 0
        
        # Emoji analysis
        emoji_count = sum(count_emoji(msg.get("content")) for msg in sorted_msgs)
        emoji_density = emoji_count / len(sorted_msgs) if sorted_msgs else 0
        
        # Question and exclamation rate (punctuation-based; best-effort).
        # Strip URLs to avoid counting "?" and "!" from shared links.
        def _clean_for_punct(text: str) -> str:
            return _re_url.sub("", text or "")

        question_count = sum(
            1
            for msg in sorted_msgs
            if ("?" in (t := _clean_for_punct(msg.get("content", ""))) or "？" in t)
        )
        exclamation_count = sum(
            1
            for msg in sorted_msgs
            if ("!" in (t := _clean_for_punct(msg.get("content", ""))) or "！" in t)
        )
        question_rate = (question_count / len(sorted_msgs) * 100) if sorted_msgs else 0
        exclamation_rate = (exclamation_count / len(sorted_msgs) * 100) if sorted_msgs else 0

        # Reply/quote rate: a more reliable "interaction" proxy than punctuation.
        reply_count = sum(1 for msg in sorted_msgs if msg.get("reply_seq") or msg.get("quote_seq"))
        reply_rate = (reply_count / len(sorted_msgs) * 100) if sorted_msgs else 0
        
        # Reply latency (time from being replied/quoted to replying back)
        latencies = []
        for msg in sorted_msgs:
            reply_seq = msg.get("reply_seq") or msg.get("quote_seq")
            if reply_seq and reply_seq in seq_to_msg:
                target_msg = seq_to_msg[reply_seq]
                try:
                    current_ts = parse_ts(msg.get("timestamp", ""))
                    target_ts = parse_ts(target_msg.get("timestamp", ""))
                    if current_ts > target_ts:
                        latency = (current_ts - target_ts).total_seconds()
                        if 0 < latency < 86400 * 7:  # Within 7 days
                            latencies.append(latency)
                except Exception:
                    pass
        median_latency = statistics.median(latencies) if latencies else None
        
        # Max consecutive messages (global timeline)
        max_consecutive = max_consecutive_by_user.get(user_id, 1) or 1
        
        # Chronotype (from active_hours)
        persona = user_persona.get(user_id, {})
        active_hours = persona.get("active_hours", [0] * 24)
        total_msgs = sum(active_hours)
        if total_msgs > 0:
            weighted_sum = sum(hour * count for hour, count in enumerate(active_hours))
            chronotype_hour = weighted_sum / total_msgs
        else:
            chronotype_hour = 12.0  # Default to noon

        # 夜猫子比例: messages sent between 20:00-06:00 next day divided by total
        night_window = list(range(20, 24)) + list(range(0, 6))
        night_msgs = sum(active_hours[h] for h in night_window)
        night_owl_ratio = night_msgs / total_msgs if total_msgs else 0.0

        # Label based on centroid
        if chronotype_hour < 6:
            chronotype_label = "Insomniac"
        elif chronotype_hour < 12:
            chronotype_label = "Morning Person"
        elif chronotype_hour < 18:
            chronotype_label = "Normal"
        else:
            chronotype_label = "Night Owl"
        
        result[user_id] = {
            "user_id": user_id,
            "avg_message_length_words": round(avg_length, 1),
            "emoji_count": emoji_count,
            "emoji_density": round(emoji_density, 2),
            "question_rate": round(question_rate, 1),
            "exclamation_rate": round(exclamation_rate, 1),
            "reply_rate": round(reply_rate, 1),
            "median_reply_latency_seconds": round(median_latency, 1) if median_latency else None,
            "max_consecutive_messages": max_consecutive,
            "chronotype_hour": round(chronotype_hour, 1),
            "chronotype_label": chronotype_label,
            "night_owl_ratio": round(night_owl_ratio, 3),
        }
    
    return result


def compute_social_centrality(
    graph_data: Dict[str, Any],
) -> Dict[int, Dict[str, Any]]:
    """
    Compute social network centrality metrics:
    - degree
    - betweenness_centrality
    - pagerank
    
    Uses simple algorithms (no NetworkX dependency for now)
    """
    nodes = graph_data.get("nodes", [])
    edges = graph_data.get("edges", [])
    
    # Build adjacency structure
    degree: Dict[int, int] = defaultdict(int)
    adjacency: Dict[int, set] = defaultdict(set)
    
    for edge in edges:
        src = int(edge["source"])
        tgt = int(edge["target"])
        weight = edge.get("weight", 1)
        
        degree[src] += weight
        degree[tgt] += weight
        adjacency[src].add(tgt)
        adjacency[tgt].add(src)
    
    # Simple PageRank (power iteration)
    node_ids = [int(n["id"]) for n in nodes]
    pagerank = {nid: 1.0 / len(node_ids) for nid in node_ids}
    damping = 0.85
    
    for _ in range(20):  # 20 iterations
        new_pagerank = {}
        for nid in node_ids:
            incoming = [
                src for src in node_ids 
                if nid in adjacency[src]
            ]
            rank_sum = sum(
                pagerank[src] / max(len(adjacency[src]), 1)
                for src in incoming
            )
            new_pagerank[nid] = (1 - damping) / len(node_ids) + damping * rank_sum
        pagerank = new_pagerank
    
    # Normalize PageRank
    max_pr = max(pagerank.values()) if pagerank else 1
    if max_pr > 0:
        pagerank = {k: v / max_pr for k, v in pagerank.items()}
    
    # Simple betweenness (approximation using degree and clustering)
    betweenness = {}
    for nid in node_ids:
        neighbors = adjacency[nid]
        if len(neighbors) < 2:
            betweenness[nid] = 0.0
        else:
            # Count edges between neighbors
            edges_between = 0
            for n1 in neighbors:
                for n2 in neighbors:
                    if n1 < n2 and n2 in adjacency[n1]:
                        edges_between += 1
            max_edges = len(neighbors) * (len(neighbors) - 1) / 2
            clustering = edges_between / max_edges if max_edges > 0 else 0
            # Betweenness inversely related to clustering
            betweenness[nid] = (1 - clustering) * len(neighbors) / len(node_ids)
    
    result = {}
    for nid in node_ids:
        result[nid] = {
            "user_id": nid,
            "degree": degree.get(nid, 0),
            "betweenness_centrality": round(betweenness.get(nid, 0), 3),
            "pagerank": round(pagerank.get(nid, 0), 3),
        }
    
    return result


def compute_topic_loyalty_score(
    enriched_messages: List[Dict[str, Any]],
    topic_stats: Dict[int, Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    """
    Compute topic loyalty (Gini coefficient) for each user.
    0 = explorer (messages evenly distributed across topics)
    1 = specialist (messages concentrated in few topics)
    """
    # Build user -> topic -> message count mapping
    user_topic_counts: Dict[int, Counter] = defaultdict(Counter)
    
    for msg in enriched_messages:
        user_id = msg.get("sender_qq")
        topic_id = msg.get("topic_id")
        if user_id and topic_id is not None and topic_id != -1:
            user_topic_counts[user_id][topic_id] += 1
    
    result = {}
    for user_id, topic_counts in user_topic_counts.items():
        # Sort ascending for stable Gini calculation in [0, 1]
        counts = sorted(topic_counts.values())
        
        if not counts:
            result[user_id] = {
                "user_id": user_id,
                "loyalty_score": 0.0,
                "dominant_topic_id": -1,
                "dominant_topic_ratio": 0.0,
            }
            continue
        
        # Gini coefficient
        n = len(counts)
        total = sum(counts)
        weighted_sum = sum((i + 1) * count for i, count in enumerate(counts))
        gini = (2 * weighted_sum) / (n * total) - (n + 1) / n if n > 0 and total > 0 else 0
        gini = max(0.0, min(gini, 1.0))
        
        # Dominant topic
        dominant_topic_id = topic_counts.most_common(1)[0][0]
        dominant_count = topic_counts[dominant_topic_id]
        dominant_ratio = dominant_count / total if total > 0 else 0
        
        result[user_id] = {
            "user_id": user_id,
            "loyalty_score": round(gini, 3),
            "dominant_topic_id": dominant_topic_id,
            "dominant_topic_ratio": round(dominant_ratio, 3),
        }
    
    return result


def compute_achievement_counts(
    user_messaging_style: Dict[int, Dict[str, Any]],
    user_persona: Dict[int, Dict[str, Any]],
) -> Dict[str, int]:
    """
    Compute group-wide achievement counts for Hall of Fame.
    """
    night_owls = sum(
        1 for style in user_messaging_style.values()
        if style.get("chronotype_label") == "Night Owl"
    )
    
    sub_60s_responders = sum(
        1 for style in user_messaging_style.values()
        if style.get("median_reply_latency_seconds") is not None
        and style["median_reply_latency_seconds"] < 60
    )
    
    revivers = sum(
        1 for persona in user_persona.values()
        if persona.get("reviver_count", 0) > 0
    )
    
    firestarter_5plus = sum(
        1 for persona in user_persona.values()
        if persona.get("firestarter_topics_count", 0) >= 5
    )
    
    monologuer_5plus = sum(
        1 for style in user_messaging_style.values()
        if style.get("max_consecutive_messages", 0) >= 5
    )
    
    return {
        "night_owls_count": night_owls,
        "sub_60s_responders_count": sub_60s_responders,
        "reviver_count": revivers,
        "firestarter_5plus_count": firestarter_5plus,
        "monologuer_5plus_count": monologuer_5plus,
    }


def compute_user_activity_metric(
    enriched_messages: List[Dict[str, Any]],
    user_stats: Dict[int, Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    """
    Compute a comprehensive activity metric for each user (0-100 scale).
    
    The metric combines:
    - Message volume (normalized)
    - Topic participation breadth (normalized)
    - Reply engagement (replies sent + received, normalized)
    - Active days (unique days active, normalized)
    - Consistency factor (penalizes burst-only activity)
    
    Returns a dict with user_id -> {
        "user_id": int,
        "nickname": str,
        "activity_score": float (0-100),
        "message_count": int,
        "topic_participation_count": int,
        "reply_engagement": int (replies sent + received),
        "active_days": int,
        "consistency_factor": float (0-1),
        "breakdown": {
            "message_score": float,
            "topic_score": float,
            "engagement_score": float,
            "days_score": float,
            "consistency_bonus": float  # as percentage
        }
    }
    """
    # Get total stats for normalization
    all_user_ids = set(user_stats.keys())
    if not all_user_ids:
        return {}
    
    # Calculate max values for normalization
    max_messages = max((stats.get("message_count", 0) for stats in user_stats.values()), default=1)
    max_topics = max((stats.get("topic_participation_count", 0) for stats in user_stats.values()), default=1)
    max_replies = max(
        (stats.get("reply_sent_count", 0) + stats.get("reply_received_count", 0) 
         for stats in user_stats.values()), 
        default=1
    )
    
    # Calculate total time span for active days normalization
    all_timestamps = []
    user_messages_by_date = defaultdict(lambda: defaultdict(int))
    
    for msg in enriched_messages:
        user_id = msg.get("sender_qq")
        timestamp = msg.get("timestamp")
        if user_id and timestamp:
            try:
                ts = parse_ts(timestamp)
                date_key = ts.date().isoformat()
                user_messages_by_date[user_id][date_key] += 1
                all_timestamps.append(ts)
            except Exception:
                pass
    
    # Calculate max active days for normalization
    max_active_days = max(
        (len(dates) for dates in user_messages_by_date.values()),
        default=1
    )
    
    result = {}
    for user_id, stats in user_stats.items():
        nickname = stats.get("nickname", f"User_{user_id}")
        message_count = stats.get("message_count", 0)
        topic_count = stats.get("topic_participation_count", 0)
        reply_sent = stats.get("reply_sent_count", 0)
        reply_received = stats.get("reply_received_count", 0)
        reply_engagement = reply_sent + reply_received
        
        # Active days
        active_days = len(user_messages_by_date.get(user_id, {}))
        
        # Consistency factor: penalize users who only have activity on very few days
        # Formula: active_days / max(1, message_count / 10)
        # This gives higher score to users who spread messages across more days
        if message_count > 0:
            expected_days_for_volume = max(1, message_count / 10)  # Roughly 10 msgs per day expected
            consistency_factor = min(1.0, active_days / expected_days_for_volume)
        else:
            consistency_factor = 0.0
        
        # Normalize components (0-100 scale)
        message_score = min(100.0, (message_count / max_messages) * 100) if max_messages > 0 else 0.0
        topic_score = min(100.0, (topic_count / max_topics) * 100) if max_topics > 0 else 0.0
        engagement_score = min(100.0, (reply_engagement / max_replies) * 100) if max_replies > 0 else 0.0
        days_score = min(100.0, (active_days / max_active_days) * 100) if max_active_days > 0 else 0.0
        
        # Weighted combination (weights can be adjusted)
        # Message volume: 30%, Topics: 20%, Engagement: 25%, Active days: 15%, Consistency: 10%
        base_score = (
            message_score * 0.30 +
            topic_score * 0.20 +
            engagement_score * 0.25 +
            days_score * 0.15
        )
        
        # Apply consistency factor as a multiplier (not penalty, but bonus)
        # Users with better consistency get up to 10% bonus
        consistency_bonus = consistency_factor * 0.10
        final_score = base_score * (1.0 + consistency_bonus)
        
        # Cap at 100
        activity_score = min(100.0, final_score)
        
        result[user_id] = {
            "user_id": user_id,
            "nickname": nickname,
            "activity_score": round(activity_score, 2),
            "message_count": message_count,
            "topic_participation_count": topic_count,
            "reply_engagement": reply_engagement,
            "active_days": active_days,
            "consistency_factor": round(consistency_factor, 3),
            "breakdown": {
                "message_score": round(message_score, 2),
                "topic_score": round(topic_score, 2),
                "engagement_score": round(engagement_score, 2),
                "days_score": round(days_score, 2),
                "consistency_bonus": round(consistency_bonus * 100, 2),  # As percentage
            }
        }
    
    return result


def compute_user_checkin_streak_days(
    enriched_messages: List[Dict[str, Any]],
) -> Dict[int, int]:
    """
    Compute each user's longest consecutive-day activity streak.

    "Active" means the user has >= 1 message on that calendar day.
    """
    user_days = defaultdict(set)  # user_id -> set(date_ordinal)

    for msg in enriched_messages:
        user_id = msg.get("sender_qq")
        timestamp = msg.get("timestamp")
        if not user_id or not timestamp:
            continue
        try:
            ts = parse_ts(timestamp)
        except Exception:
            continue
        user_days[user_id].add(ts.date().toordinal())

    streaks: Dict[int, int] = {}
    for user_id, days_set in user_days.items():
        if not days_set:
            streaks[user_id] = 0
            continue
        days = sorted(days_set)
        best = 0
        current = 0
        prev = None
        for d in days:
            if prev is None or d == prev + 1:
                current += 1
            else:
                current = 1
            best = max(best, current)
            prev = d
        streaks[user_id] = best

    return streaks


def voice_char_count(msg: Dict[str, Any]) -> int:
    """Length of a voice message's transcript (CJK by character, Latin by word); 0 if none."""
    voice = (msg.get("content_data") or {}).get("voice") or {}
    return count_mixed_length(voice.get("text") or "")


def _shift_years(ts: datetime, years: int) -> datetime:
    """The same moment `years` years later (earlier if negative); 29 Feb becomes 28 Feb."""
    try:
        return ts.replace(year=ts.year + years)
    except ValueError:
        return ts.replace(year=ts.year + years, day=28)


def compute_voice_totals(messages: List[Dict[str, Any]]) -> Dict[int, Dict[str, int]]:
    """Per-user voice count, total duration (s), transcript length and transcribed count."""
    totals: Dict[int, Dict[str, int]] = defaultdict(
        lambda: {"count": 0, "total_duration": 0, "char_count": 0, "transcribed_count": 0}
    )
    for msg in messages:
        user_id = msg.get("sender_qq")
        if not user_id or msg.get("msg_type") != "voice":
            continue
        voice = (msg.get("content_data") or {}).get("voice") or {}
        chars = voice_char_count(msg)
        entry = totals[user_id]
        entry["count"] += 1
        entry["total_duration"] += voice.get("duration") or 0
        entry["char_count"] += chars
        entry["transcribed_count"] += 1 if chars else 0
    return dict(totals)


def _previous_year_window(
    messages: List[Dict[str, Any]],
    previous_messages: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]] | None:
    """
    The part of `previous_messages` that lies exactly one year before the span of `messages`.

    An export usually ends before the year does, so comparing it with the whole previous
    year would make every figure look like a drop.
    """
    times = [parse_ts(m["timestamp"]) for m in messages if m.get("timestamp")]
    if not times:
        return None
    current = (min(times), max(times))
    previous = (_shift_years(current[0], -1), _shift_years(current[1], -1))
    window = [
        m
        for m in previous_messages
        if m.get("timestamp") and previous[0] <= parse_ts(m["timestamp"]) <= previous[1]
    ]
    span = {
        "current": {"start": current[0].isoformat(sep=" "), "end": current[1].isoformat(sep=" ")},
        "previous": {"start": previous[0].isoformat(sep=" "), "end": previous[1].isoformat(sep=" ")},
    }
    return window, span


def compute_media_stats(
    enriched_messages: List[Dict[str, Any]],
    user_stats: Dict[int, Dict[str, Any]],
    previous_messages: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    """
    计算语音/分享/文件统计

    返回:
    - global: 全局统计 (用于首页)
    - rankings: TOP 3 排行榜 (用于首页)
    - by_user: 个人详细统计 (用于个人报告)
    - voice_compare: 与去年同期对比的时间范围和全群语音总量；没有 previous_messages 时为 None

    previous_messages 是上一年的消息。给出时，每人的 voice 会多一个 previous 字段，
    记录去年同期（与今年数据相同的月日范围）的语音条数、时长和字数。
    """
    import json
    from pathlib import Path
    
    # 全局统计 (用于首页)
    global_stats = {
        "voice_total": 0,
        "voice_duration_total": 0,
        "voice_char_total": 0,
        "share_total": 0,
        "image_total": 0,
        "file_total": 0,
        "file_size_total": 0,
        "share_platforms": defaultdict(int),  # 不关联用户
    }
    
    # 个人统计 (用于个人报告)
    user_media_stats: Dict[int, Dict] = defaultdict(lambda: {
        "voice": {"count": 0, "total_duration": 0, "max_duration": 0, "char_count": 0, "transcribed_count": 0},
        "share": {"count": 0, "platform_counts": defaultdict(int), "night_count": 0},
        "image": {"count": 0},
        "file": {"count": 0, "total_size": 0, "academic_count": 0},
    })
    
    def _detect_source_from_url(url: str) -> str:
        if not url:
            return ""
        try:
            host = urlsplit(url).netloc.lower()
        except Exception:
            return ""

        mapping = {
            "bilibili.com": "bilibili",
            "b23.tv": "bilibili",
            "xhslink.com": "xiaohongshu",
            "xiaohongshu.com": "xiaohongshu",
            "weibo.com": "weibo",
            "weibocn.com": "weibo",
            "m.weibo.cn": "weibo",
            "weico.cc": "weibo",
            "douyin.com": "douyin",
            "iesdouyin.com": "douyin",
            "tiktok.com": "tiktok",
            "acfun.cn": "acfun",
            "youtube.com": "youtube",
            "youtu.be": "youtube",
            "zhihu.com": "zhihu",
            "x.com": "twitter",
            "twitter.com": "twitter",
            "mp.weixin.qq.com": "wechat_mp",
            "qq.com": "qq",
        }

        for domain, name in mapping.items():
            if host.endswith(domain):
                return name
        return ""

    def extract_platform(share_data: Dict) -> str:
        """从 share_data 提取平台信息"""
        if not share_data:
            return "other"

        source_hint = share_data.get("source")
        if source_hint:
            return source_hint

        app_msg = share_data.get("app_msg")
        if not app_msg:
            return "other"

        try:
            data = json.loads(app_msg)
        except Exception:
            return "other"

        if not isinstance(data, dict):
            return "other"

        # Prefer explicit source if present in payload
        if data.get("source"):
            return str(data.get("source"))

        url = (
            data.get("url")
            or data.get("jumpUrl")
            or data.get("jump_url")
            or data.get("link")
        )
        detected = _detect_source_from_url(url)
        if detected:
            return detected

        # Fallback to app field heuristics if available
        app_field = str(data.get("app", "")).lower()
        if "bili" in app_field:
            return "bilibili"
        if "multimsg" in app_field:
            return "chat_history"
        if "structmsg" in app_field or "news" in app_field:
            return "article"

        return "other"
    
    def is_image_message(msg: Dict[str, Any]) -> bool:
        """Return True when message should be treated as an image."""
        msg_type = msg.get("msg_type")
        if msg_type == "image":
            return True

        content = msg.get("content")
        if isinstance(content, str) and "<图片>" in content:
            return True

        return False

    # 遍历所有消息
    for msg in enriched_messages:
        user_id = msg.get("sender_qq")
        if not user_id:
            continue
            
        msg_type = msg.get("msg_type")
        timestamp = msg.get("timestamp")
        
        if msg_type == "voice":
            voice_data = msg.get("content_data", {}).get("voice", {})
            duration = voice_data.get("duration", 0)
            chars = voice_char_count(msg)

            # 全局
            global_stats["voice_total"] += 1
            global_stats["voice_duration_total"] += duration
            global_stats["voice_char_total"] += chars

            # 个人
            user_media_stats[user_id]["voice"]["count"] += 1
            user_media_stats[user_id]["voice"]["total_duration"] += duration
            user_media_stats[user_id]["voice"]["char_count"] += chars
            user_media_stats[user_id]["voice"]["transcribed_count"] += 1 if chars else 0
            user_media_stats[user_id]["voice"]["max_duration"] = max(
                user_media_stats[user_id]["voice"]["max_duration"], duration
            )
            
        elif is_image_message(msg):
            # 全局
            global_stats["image_total"] += 1

            # 个人
            user_media_stats[user_id]["image"]["count"] += 1

        elif msg_type == "share":
            share_data = msg.get("content_data", {}).get("share", {})
            platform = extract_platform(share_data)
            
            # 全局
            global_stats["share_total"] += 1
            global_stats["share_platforms"][platform] += 1
            
            # 个人
            user_media_stats[user_id]["share"]["count"] += 1
            user_media_stats[user_id]["share"]["platform_counts"][platform] += 1
            if timestamp:
                try:
                    hour = parse_ts(timestamp).hour
                    if hour >= 23 or hour < 6:
                        user_media_stats[user_id]["share"]["night_count"] += 1
                except Exception:
                    pass
            
        elif msg_type == "file":
            file_data = msg.get("content_data", {}).get("file", {})
            file_size = file_data.get("size", 0)
            file_name = file_data.get("name", "")
            file_ext = Path(file_name).suffix.lower() if file_name else ""
            
            # 全局
            global_stats["file_total"] += 1
            global_stats["file_size_total"] += file_size
            
            # 个人
            user_media_stats[user_id]["file"]["count"] += 1
            user_media_stats[user_id]["file"]["total_size"] += file_size
            if file_ext in [".pdf", ".doc", ".docx", ".zip"]:
                user_media_stats[user_id]["file"]["academic_count"] += 1
    
    # 计算全局奖项 (TOP 3，仅昵称和数量)
    voice_ranking = sorted(
        [(uid, data["voice"]["count"]) for uid, data in user_media_stats.items() if data["voice"]["count"] > 0],
        key=lambda x: x[1], reverse=True
    )[:3]
    
    # Transcript length (CJK by character, Latin by word) and total duration in seconds
    voice_chars_ranking = sorted(
        [(uid, data["voice"]["char_count"]) for uid, data in user_media_stats.items() if data["voice"]["char_count"] > 0],
        key=lambda x: (-x[1], x[0]),
    )[:3]
    voice_duration_ranking = sorted(
        [(uid, data["voice"]["total_duration"]) for uid, data in user_media_stats.items() if data["voice"]["total_duration"] > 0],
        key=lambda x: (-x[1], x[0]),
    )[:3]

    voice_compare = None
    if previous_messages is not None:
        windowed = _previous_year_window(enriched_messages, previous_messages)
        if windowed is not None:
            window_messages, span = windowed
            previous_totals = compute_voice_totals(window_messages)
            empty = {"count": 0, "total_duration": 0, "char_count": 0, "transcribed_count": 0}
            for uid, data in user_media_stats.items():
                data["voice"]["previous"] = previous_totals.get(uid, dict(empty))
            voice_compare = {
                **span,
                "previous_global": {
                    key: sum(t[key] for t in previous_totals.values()) for key in empty
                },
            }

    image_ranking = sorted(
        [(uid, data["image"]["count"]) for uid, data in user_media_stats.items() if data["image"]["count"] > 0],
        key=lambda x: x[1], reverse=True
    )[:3]
    
    share_ranking = sorted(
        [(uid, data["share"]["count"]) for uid, data in user_media_stats.items() if data["share"]["count"] > 0],
        key=lambda x: x[1], reverse=True
    )[:3]
    
    file_ranking = sorted(
        [(uid, data["file"]["count"]) for uid, data in user_media_stats.items() if data["file"]["count"] > 0],
        key=lambda x: x[1], reverse=True
    )[:3]

    academic_file_ranking = sorted(
        [(uid, data["file"].get("academic_count", 0)) for uid, data in user_media_stats.items() if data["file"].get("academic_count", 0) > 0],
        key=lambda x: x[1], reverse=True
    )[:3]
    
    # 计算个人奖项
    for user_id, media_data in user_media_stats.items():
        awards = []
        
        voice = media_data.get("voice", {})
        share = media_data.get("share", {})
        image = media_data.get("image", {})
        file_info = media_data.get("file", {})
        
        # 语音奖项
        if voice.get("count", 0) >= 5:
            awards.append("voice_king")
        if voice.get("count", 0) > 0:
            avg_duration = voice["total_duration"] / voice["count"]
            if avg_duration > 30:
                awards.append("voice_author")
        
        # 分享奖项
        share_count = share.get("count", 0)
        if share_count >= 5:
            awards.append("share_master")
        
        platform_counts = Counter(share.get("platform_counts", {}))
        if platform_counts.get("bilibili", 0) >= 5:
            awards.append("bilibili_missionary")
        if platform_counts.get("xiaohongshu", 0) >= 5:
            awards.append("xiaohongshu_ambassador")
        if platform_counts.get("chat_history", 0) >= 3:
            awards.append("chat_collector")
        
        # 夜间分享 (23:00-06:00)
        if share.get("night_count", 0) >= 3:
            awards.append("night_sharer")
        
        # 文件奖项
        if file_info.get("count", 0) > 0:
            if file_info.get("academic_count", 0) > 0:
                awards.append("academic_expert")
        
        media_data["awards"] = awards
    
    return {
        "global": {
            **global_stats,
            "share_platforms": dict(global_stats["share_platforms"]),
        },
        "rankings": {
            "voice_top3": voice_ranking,
            "voice_chars_top3": voice_chars_ranking,
            "voice_duration_top3": voice_duration_ranking,
            "image_top3": image_ranking,
            "share_top3": share_ranking,
            "file_top3": file_ranking,
            "academic_top3": academic_file_ranking,
        },
        "by_user": {
            str(uid): {
                **data,
                "share": {
                    **data["share"],
                    "platform_counts": dict(data["share"]["platform_counts"]),
                },
            }
            for uid, data in user_media_stats.items()
        },
        "voice_compare": voice_compare,
    }

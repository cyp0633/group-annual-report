#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Compute statistics: user stats, social graph and group-wide activity.
"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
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


def compute_user_stats(
    messages: List[Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    """
    Compute per-user statistics:
    - message_count
    - reply_received_count
    - reply_sent_count
    """
    user_stats: Dict[int, Dict[str, Any]] = defaultdict(
        lambda: {
            "message_count": 0,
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
    for msg in messages:
        seq = msg.get("seq")
        if seq:
            seq_to_msg[seq] = msg

    # First pass: collect basic stats and detect repeats of other users (within 15 minutes)
    for msg in sorted(messages, key=lambda m: (_get_ts(m) or datetime.min, m.get("seq") or 0)):
        user_id = msg.get("sender_qq")
        if not user_id:
            continue

        stats = user_stats[user_id]
        stats["message_count"] += 1
        stats["messages"].append(msg)

        if is_withdrawn(msg):
            stats["withdrawn"] += 1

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
    for msg in messages:
        for ref_field in ["reply_seq", "quote_seq"]:
            ref_seq = msg.get(ref_field)
            if ref_seq and ref_seq in seq_to_msg:
                target_user = seq_to_msg[ref_seq].get("sender_qq")
                if target_user:
                    user_stats[target_user]["reply_received"] += 1

    # Third pass: count featured messages from system messages
    for msg in messages:
        if msg.get("msg_type") == "system":
            content_data = msg.get("content_data", {})
            system_data = content_data.get("system", {})
            if system_data.get("type") == "featured_message":
                target_qq = system_data.get("target_qq")
                if target_qq and target_qq in user_stats:
                    user_stats[target_qq]["featured_count"] += 1

    result = {}
    for user_id, stats in user_stats.items():
        own = sorted(stats["messages"], key=lambda m: m.get("timestamp", ""))
        result[user_id] = {
            "user_id": user_id,
            "message_count": stats["message_count"],
            "reply_received_count": stats["reply_received"],
            "reply_sent_count": stats["reply_sent"],
            "withdrawn_message_count": stats["withdrawn"],
            "featured_message_count": stats["featured_count"],
            "repeat_count": int(repeat_counts.get(user_id, 0)),
        }

        # Add nickname from most recent message
        if own:
            result[user_id]["nickname"] = own[-1].get("sender_nickname", "")

    return result


# Someone who speaks this soon after another in the same conversation is answering them.
ANSWER_WITHIN = timedelta(minutes=10)
# Below this many interactions between two people, their affinity is mostly chance.
AFFINITY_MIN_WEIGHT = 50


def _pair_affinity(pairs: Dict[Tuple[int, int], int]) -> Dict[Tuple[int, int], float]:
    """
    How many times more two people interact than their activity alone explains.

    Everybody talks most with the busiest members, so raw counts only find those. The expected
    count of a pair is x[a] * x[b], with x chosen so that everyone's expected total is their
    real one. Nobody answers themselves, which is why x is not simply the total.
    """
    totals: Dict[int, int] = defaultdict(int)
    for (a, b), count in pairs.items():
        totals[a] += count
        totals[b] += count
    if len(totals) < 3:
        return {pair: 1.0 for pair in pairs}

    x = {user: total ** 0.5 for user, total in totals.items()}
    for _ in range(300):
        everyone = sum(x.values())
        x = {user: (x[user] * totals[user] / (everyone - x[user])) ** 0.5 for user in x}
    return {(a, b): count / (x[a] * x[b]) for (a, b), count in pairs.items()}


def _answered_users(
    messages: List[Dict[str, Any]],
    conversations: List[List[int]],
) -> Dict[int, int]:
    """
    Who each message answers, as {seq: user_id}, for messages that do not quote anyone.

    Only a tenth of the messages use the reply button, and some members hardly ever do. In a
    conversation the others mostly answer whoever spoke last. Taking the last speaker of the
    whole group instead would mix up conversations that run at the same time.
    """
    by_seq = {m["seq"]: m for m in messages if m.get("seq") and m.get("sender_qq")}
    answered: Dict[int, int] = {}
    for conversation in conversations:
        turns = sorted(
            (parse_ts(by_seq[seq]["timestamp"]), seq, by_seq[seq]["sender_qq"])
            for seq in set(conversation) if seq in by_seq
        )
        for (before, _, other), (now, seq, sender) in zip(turns, turns[1:]):
            if other != sender and now - before <= ANSWER_WITHIN:
                answered.setdefault(seq, other)
    return answered


def build_social_graph(
    messages: List[Dict[str, Any]],
    conversations: Optional[List[List[int]]] = None,
) -> Dict[str, Any]:
    """
    Build the social graph from who answers whom.

    A message that replies to or quotes another answers its author. With `conversations` (lists
    of seqs), the other messages answer the last speaker of their conversation; without them
    only replies and quotes count.

    Returns:
        {
            "nodes": [{"id": user_id, "name": nickname, "sent": count, "received": count}],
            "edges": [{"source": user_id, "target": user_id, "weight": count,
                       "forward": count, "back": count, "replies": count,
                       "affinity": float or None}]
        }

    There is one edge per pair: `forward` counts source answering target, `back` the other
    way round, and `weight` is both; `replies` of them used the reply button. `affinity` is explained at `_pair_affinity`.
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
    for msg in sorted(messages, key=_sort_key):
        user_id = msg.get("sender_qq")
        if not user_id:
            continue

        nickname = str(msg.get("sender_nickname") or "").strip()
        if user_id not in user_info:
            user_info[user_id] = {
                "id": user_id,
                "name": nickname or f"User_{user_id}",
                "sent": 0,
                "received": 0,
            }
        elif nickname:
            # Always prefer the latest non-empty nickname
            user_info[user_id]["name"] = nickname

    # Build edges: A -> B means A answers B
    edges: Dict[Tuple[int, int], int] = defaultdict(int)
    seq_to_user: Dict[int, int] = {}

    # First pass: build seq -> user mapping
    for msg in messages:
        seq = msg.get("seq")
        user_id = msg.get("sender_qq")
        if seq and user_id:
            seq_to_user[seq] = user_id

    answered = _answered_users(messages, conversations or [])
    replies: Dict[Tuple[int, int], int] = defaultdict(int)

    # Second pass: count edges
    for msg in messages:
        sender = msg.get("sender_qq")
        if not sender:
            continue

        target = seq_to_user.get(msg.get("reply_seq")) or seq_to_user.get(msg.get("quote_seq"))
        explicit = target is not None
        if not explicit:
            target = answered.get(msg.get("seq"))
        if target is None or target == sender:  # Exclude self-replies
            continue
        edges[(sender, target)] += 1
        if explicit:
            replies[(min(sender, target), max(sender, target))] += 1

    pairs: Dict[Tuple[int, int], int] = defaultdict(int)
    for (src, tgt), count in edges.items():
        pairs[(min(src, tgt), max(src, tgt))] += count
        user_info[src]["sent"] += count
        user_info[tgt]["received"] += count

    affinity = _pair_affinity(pairs)
    edges_list = [
        {
            "source": a,
            "target": b,
            "weight": weight,
            "forward": edges.get((a, b), 0),
            "back": edges.get((b, a), 0),
            "replies": replies.get((a, b), 0),
            "affinity": round(affinity[(a, b)], 2) if weight >= AFFINITY_MIN_WEIGHT else None,
        }
        for (a, b), weight in pairs.items()
    ]

    return {"nodes": list(user_info.values()), "edges": edges_list}


def compute_global_stats(
    messages: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Compute global statistics:
    - month_series: monthly aggregates
    - top_active_hours: top hours by message count
    """
    # Monthly stats
    month_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "message_count": 0,
            "active_users": set(),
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

    for msg in messages:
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

    total_by_hour: List[int] = [0] * 24

    for msg in messages:
        timestamp = msg.get("timestamp")
        if not timestamp:
            continue

        try:
            ts = parse_ts(timestamp)
        except Exception:
            continue

        month_key = f"{ts.year}-{ts.month:02d}"

        month_stats[month_key]["message_count"] += 1

        sender_qq = msg.get("sender_qq")
        if sender_qq:
            month_stats[month_key]["active_users"].add(sender_qq)

        total_by_hour[ts.hour] += 1

    month_series = [
        {
            "month": month,
            "message_count": stats["message_count"],
            "active_users": len(stats["active_users"]),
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
        "month_series": month_series,
        "top_active_hours": top_active_hours,
    }


def compute_user_persona(
    messages: List[Dict[str, Any]],
    top_quoted_k: int = 5,
) -> Dict[int, Dict[str, Any]]:
    """
    Compute user persona metrics:
    - active_hours: hourly message distribution (24 elements)
    - top_quoted_messages: top K messages by reference count
    """
    # Build seq -> message lookup
    seq_to_msg: Dict[int, Dict[str, Any]] = {}
    for msg in messages:
        seq = msg.get("seq")
        if seq is not None:
            seq_to_msg[seq] = msg

    # Build user -> messages mapping
    user_messages: Dict[int, List[Dict]] = defaultdict(list)
    for msg in messages:
        user_id = msg.get("sender_qq")
        if user_id:
            user_messages[user_id].append(msg)

    # Count references to each message
    message_ref_counts: Counter[int] = Counter()
    for msg in messages:
        for ref_field in ["reply_seq", "quote_seq"]:
            ref_seq = msg.get(ref_field)
            if ref_seq:
                message_ref_counts[ref_seq] += 1

    result = {}
    for user_id, msgs in user_messages.items():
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
            "active_hours": active_hours,
            "top_quoted_messages": top_quoted_messages,
        }

    return result


# Messages without any text, by msg_type; shown like the "<图片>" of an image
TEXTLESS = {"video": "<视频>", "red_packet": "<红包>", "call": "<通话>"}


def compute_user_reactions(messages: List[Dict[str, Any]], top_k: int = 3) -> Dict[int, Dict[str, Any]]:
    """
    Emoji reactions that each user received, for the users who got any:
    - received: reactions on all their messages
    - message_count: messages that got at least one
    - top_messages: the top K messages by reactions, without those that got a single one
    """
    reacted: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for msg in messages:
        if msg.get("sender_qq") and msg.get("reaction_count"):
            reacted[msg["sender_qq"]].append(msg)

    result = {}
    for user_id, msgs in reacted.items():
        msgs.sort(key=lambda m: (-m["reaction_count"], m["timestamp"]))
        result[user_id] = {
            "received": sum(m["reaction_count"] for m in msgs),
            "message_count": len(msgs),
            "top_messages": [
                {
                    "text": m.get("content") or TEXTLESS.get(m.get("msg_type"), "<消息>"),
                    "timestamp": m["timestamp"],
                    "count": m["reaction_count"],
                }
                for m in msgs[:top_k]
                if m["reaction_count"] > 1
            ],
        }
    return result


def mean_message_length(styles: Dict[Any, Dict[str, Any]]) -> float:
    """Average message length of the group: the mean of the members' own averages."""
    lengths = [s["avg_message_length_words"] for s in styles.values()]
    return round(sum(lengths) / len(lengths), 1) if lengths else 0


def compute_user_messaging_style(
    messages: List[Dict[str, Any]],
    user_persona: Dict[int, Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    """
    Compute messaging style metrics for each user:
    - avg_message_length_words
    - emoji_count, emoji_density
    - question_rate
    - reply_rate (reply/quote share)
    - median_reply_latency_seconds
    - max_consecutive_messages
    - chronotype_label
    """
    import statistics
    _re_url = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
    

    # Build user -> messages mapping
    user_messages: Dict[int, List[Dict]] = defaultdict(list)
    for msg in messages:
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
        (m for m in messages if m.get("sender_qq")),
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
    for msg in messages:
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
        
        # Question rate (punctuation-based; best-effort).
        # Strip URLs to avoid counting "?" from shared links.
        def _clean_for_punct(text: str) -> str:
            return _re_url.sub("", text or "")

        question_count = sum(
            1
            for msg in sorted_msgs
            if ("?" in (t := _clean_for_punct(msg.get("content", ""))) or "？" in t)
        )
        question_rate = (question_count / len(sorted_msgs) * 100) if sorted_msgs else 0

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
            "reply_rate": round(reply_rate, 1),
            "median_reply_latency_seconds": round(median_latency, 1) if median_latency else None,
            "max_consecutive_messages": max_consecutive,
            "chronotype_label": chronotype_label,
            "night_owl_ratio": round(night_owl_ratio, 3),
        }
    
    return result


def compute_user_activity_metric(
    messages: List[Dict[str, Any]],
    user_stats: Dict[int, Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    """Each user's nickname, message count and number of days with at least one message."""
    active_days: Dict[int, set] = defaultdict(set)
    for msg in messages:
        user_id = msg.get("sender_qq")
        timestamp = msg.get("timestamp")
        if user_id and timestamp:
            try:
                active_days[user_id].add(parse_ts(timestamp).date())
            except Exception:
                pass

    return {
        user_id: {
            "user_id": user_id,
            "nickname": stats.get("nickname", f"User_{user_id}"),
            "message_count": stats.get("message_count", 0),
            "active_days": len(active_days[user_id]),
        }
        for user_id, stats in user_stats.items()
    }


def compute_user_checkin_streak_days(
    messages: List[Dict[str, Any]],
) -> Dict[int, int]:
    """
    Compute each user's longest consecutive-day activity streak.

    "Active" means the user has >= 1 message on that calendar day.
    """
    user_days = defaultdict(set)  # user_id -> set(date_ordinal)

    for msg in messages:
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


def previous_year_window(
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
    messages: List[Dict[str, Any]],
    user_stats: Dict[int, Dict[str, Any]],
    previous_messages: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    """
    计算语音/分享/文件统计

    返回:
    - global: 全局统计 (用于首页)
    - rankings: TOP 3 排行榜 (用于首页)
    - by_user: 个人详细统计 (用于个人报告)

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
        "share": {"count": 0, "platform_counts": defaultdict(int)},
        "image": {"count": 0},
        "file": {"count": 0, "total_size": 0, "academic_count": 0},
    })
    
    night_shares: Counter[int] = Counter()  # 23:00-06:00，只用来评奖项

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
    for msg in messages:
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
                        night_shares[user_id] += 1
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

    if previous_messages is not None:
        windowed = previous_year_window(messages, previous_messages)
        if windowed is not None:
            previous_totals = compute_voice_totals(windowed[0])
            empty = {"count": 0, "total_duration": 0, "char_count": 0, "transcribed_count": 0}
            for uid, data in user_media_stats.items():
                data["voice"]["previous"] = previous_totals.get(uid, dict(empty))

    image_ranking = sorted(
        [(uid, data["image"]["count"]) for uid, data in user_media_stats.items() if data["image"]["count"] > 0],
        key=lambda x: x[1], reverse=True
    )[:3]
    
    share_ranking = sorted(
        [(uid, data["share"]["count"]) for uid, data in user_media_stats.items() if data["share"]["count"] > 0],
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
        if night_shares[user_id] >= 3:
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
    }

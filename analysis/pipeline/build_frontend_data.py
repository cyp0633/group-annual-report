#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Build frontend-ready JSON files from enriched data.
"""

import argparse
import base64
import json
import math
from pathlib import Path
from typing import Any, Dict, List

import requests

from .io import (
    ensure_dir,
    is_withdrawn,
    load_messages,
    load_previous_year_messages,
    load_segments,
    load_topic_stats,
    parse_ts,
    write_json,
    write_jsonl,
)
from .enrich_messages import enrich_messages_with_data
from .keywords import compute_topic_keywords
from .wordclouds import compute_wordcloud_data
from .stats import (
    build_social_graph,
    compute_achievement_counts,
    compute_global_stats,
    compute_media_stats,
    compute_social_centrality,
    compute_topic_loyalty_score,
    compute_topic_metrics_extra,
    compute_user_activity_metric,
    compute_user_checkin_streak_days,
    compute_user_messaging_style,
    compute_user_persona,
    compute_user_stats,
    enrich_topics,
)


def load_enriched_messages(path: str) -> List[Dict[str, Any]]:
    """Load enriched_messages.jsonl."""
    messages = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                messages.append(json.loads(line))
    return messages


def _avatar_content_type_from_suffix(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".png":
        return "image/png"
    if suffix in (".jpg", ".jpeg"):
        return "image/jpeg"
    if suffix == ".webp":
        return "image/webp"
    return "application/octet-stream"


def _avatar_suffix_from_content_type(content_type: str) -> str:
    normalized = content_type.split(";")[0].strip().lower()
    if normalized == "image/png":
        return ".png"
    if normalized in ("image/jpg", "image/jpeg"):
        return ".jpg"
    if normalized == "image/webp":
        return ".webp"
    return ".img"


def _load_cached_avatar(
    cache_dir: Path,
    user_id: int,
    size: int,
) -> tuple[bytes, str] | None:
    prefix = f"{user_id}_{size}"
    for path in cache_dir.glob(f"{prefix}.*"):
        try:
            return path.read_bytes(), _avatar_content_type_from_suffix(path)
        except OSError:
            continue
    return None


def _fetch_avatar_data_url(
    user_id: int,
    size: int,
    cache_dir: Path | None = None,
    timeout: float = 5.0,
) -> str | None:
    if cache_dir:
        cached = _load_cached_avatar(cache_dir, user_id, size)
        if cached:
            content, content_type = cached
            encoded = base64.b64encode(content).decode("ascii")
            return f"data:{content_type};base64,{encoded}"

    url = f"https://q1.qlogo.cn/g?b=qq&nk={user_id}&s={size}"
    try:
        resp = requests.get(url, timeout=timeout)
    except requests.RequestException:
        return None

    if resp.status_code != 200 or not resp.content:
        return None

    content_type = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if not content_type.startswith("image/"):
        content_type = "image/jpeg"

    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)
        suffix = _avatar_suffix_from_content_type(content_type)
        cache_path = cache_dir / f"{user_id}_{size}{suffix}"
        try:
            cache_path.write_bytes(resp.content)
        except OSError:
            pass

    encoded = base64.b64encode(resp.content).decode("ascii")
    return f"data:{content_type};base64,{encoded}"


def sanitize_enriched_messages_file(
    path: str,
    keep_fields: List[str] | None = None,
) -> None:
    """Rewrite enriched_messages.jsonl to keep only non-sensitive fields."""
    if keep_fields is None:
        keep_fields = [
            "seq",
            "sender_qq",
            "timestamp",
            "topic_id",
            "segment_id",
            "is_noise",
            "msg_type",
        ]

    enriched_path = Path(path)
    if not enriched_path.exists():
        return

    sanitized: List[Dict[str, Any]] = []
    with enriched_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            sanitized.append({k: obj.get(k) for k in keep_fields if k in obj})

    write_jsonl(str(enriched_path), sanitized)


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

    # Count withdrawn messages
    withdrawn_count = sum(1 for m in messages if is_withdrawn(m))

    return {
        "group_id": group_id,
        "total_messages": len(messages),
        "start_timestamp": start_ts.isoformat(sep=" ") if start_ts else None,
        "end_timestamp": end_ts.isoformat(sep=" ") if end_ts else None,
        "total_topics": len(valid_topics),
        "total_users": len(users),
        "withdrawn_message_count": withdrawn_count,
    }


def build_timeline(
    enriched_topics: Dict[int, Dict[str, Any]],
    segments: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Build timeline.json: topics grouped by monthly activity.
    
    Instead of using only the topic's start_ts, we group segments by month
    and create timeline entries for each month where the topic has significant activity.
    This prevents all topics from clustering in their start month (often January).
    
    Strategy:
    - Group each topic's segments by month
    - For each month, check if activity meets threshold (relative to topic size)
    - Use the timestamp of the largest segment in that month as the display date
    - This spreads topics across the timeline based on actual discussion distribution
    
    IMPORTANT: timeline.json may contain multiple entries with the SAME topic_id
    (one per month). Frontend code should deduplicate by topic_id when calculating
    statistics like total topic counts, overlaps, etc. Use deduplicateTimelineByTopicId()
    utility in the frontend for this purpose.
    """
    timeline = []
    
    # Build mapping: topic_id -> list of segments
    topic_segments: Dict[int, List[Dict[str, Any]]] = {}
    for seg in segments:
        tid = seg.get("topic_id", -1)
        if tid != -1:
            topic_segments.setdefault(tid, []).append(seg)
    
    for topic_id, topic in enriched_topics.items():
        total_messages = topic.get("messages", topic.get("message_count", 0))
        participant_count = topic.get("participants_count", topic.get("participant_count", 0))
        
        # Get segments for this topic
        segs = topic_segments.get(topic_id, [])
        if not segs:
            # Fallback: no segments, use original logic (single entry by start_ts)
            timeline.append({
                "topic_id": topic_id,
                "title": topic.get("title", ""),
                "summary": topic.get("summary", ""),
                "start_ts": topic.get("start_ts"),
                "end_ts": topic.get("end_ts"),
                "messages": total_messages,
                "message_count": total_messages,
                "participants_count": participant_count,
                "participant_count": participant_count,
                "participants": topic.get("participants", []),
                "category": topic.get("category"),
                "intensity": topic.get("intensity"),
                "segments": topic.get("segments"),
            })
            continue
        
        # Group segments by month
        monthly_groups: Dict[str, List[Dict[str, Any]]] = {}
        for seg in segs:
            start_ts = parse_ts(seg.get("start_ts", ""))
            month_key = start_ts.strftime("%Y-%m")  # e.g., "2025-01"
            monthly_groups.setdefault(month_key, []).append(seg)
        
        # For each month with sufficient activity, create a timeline entry
        for month_key, month_segs in monthly_groups.items():
            # Calculate monthly activity
            monthly_messages = sum(s.get("message_count", 0) for s in month_segs)
            
            # Criteria: relative threshold to avoid penalizing smaller topics
            # Use 15% of topic's total messages OR at least 5 messages, whichever is smaller
            # This ensures small topics (e.g., 20 messages) can appear with just 3-5 messages
            # while large topics need more substantial monthly activity
            min_threshold = min(max(5, int(total_messages * 0.15)), 30)
            
            if monthly_messages >= min_threshold:
                # Find the largest segment in this month (by message_count)
                largest_seg = max(month_segs, key=lambda s: s.get("message_count", 0))
                
                # Use the start_ts of the largest segment as the display timestamp
                # This places the topic on the date of its most active discussion in that month
                display_ts = largest_seg.get("start_ts")
                
                timeline.append({
                    "topic_id": topic_id,
                    "title": topic.get("title", ""),
                    "summary": topic.get("summary", ""),
                    "start_ts": display_ts,  # Date of largest segment in this month
                    "end_ts": topic.get("end_ts"),  # Keep original end_ts for reference
                    "messages": monthly_messages,  # Monthly message count
                    "message_count": monthly_messages,
                    "participants_count": participant_count,
                    "participant_count": participant_count,
                    "participants": topic.get("participants", []),
                    "category": topic.get("category"),
                    "intensity": topic.get("intensity"),
                    "segments": len(month_segs),  # Segment count for this month
                    "month_key": month_key,  # For debugging/reference
                    "total_topic_messages": total_messages,  # Keep track of full topic size
                })
    
    # Sort by display timestamp
    timeline.sort(key=lambda t: parse_ts(t.get("start_ts", "")))
    return timeline


def build_galaxy_segments(
    enriched_topics: Dict[int, Dict[str, Any]],
    segments: List[Dict[str, Any]],
    top_n: int = 400,
) -> List[Dict[str, Any]]:
    """Select top-N segments by message_count for the galaxy viz.

    Each point keeps a mid timestamp so the frontend can spread long-running topics
    across months while still linking back to the parent topic.
    """
    records: List[Dict[str, Any]] = []
    for seg in segments:
        tid = seg.get("topic_id", -1)
        if tid == -1:
            continue

        start = parse_ts(seg.get("start_ts", ""))
        end = parse_ts(seg.get("end_ts", ""))
        mid = start + (end - start) / 2

        topic = enriched_topics.get(tid, {})

        records.append(
            {
                "topic_id": tid,
                "ts": mid.isoformat(sep=" "),
                "message_count": seg.get("message_count", 0),
                "start_ts": seg.get("start_ts"),
                "end_ts": seg.get("end_ts"),
                "title": topic.get("title", ""),
                "summary": topic.get("summary", ""),
            }
        )

    records.sort(key=lambda r: r.get("message_count", 0), reverse=True)
    return records[:max(0, int(top_n))]


def build_users(
    user_stats: Dict[int, Dict[str, Any]],
    embed_avatars: bool = False,
    avatar_cache_dir: Path | None = None,
    avatar_size: int = 140,
    avatar_timeout: float = 5.0,
) -> Dict[str, Any]:
    """Build users.json."""
    users = {}

    for user_id, stats in user_stats.items():
        users[str(user_id)] = {
            **stats,
        }
        if embed_avatars:
            avatar_data_url = _fetch_avatar_data_url(
                user_id,
                avatar_size,
                cache_dir=avatar_cache_dir,
                timeout=avatar_timeout,
            )
            if avatar_data_url:
                users[str(user_id)]["avatar_data_url"] = avatar_data_url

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
        help="Path to a ChatLab JSONL export or messages.json",
    )
    ap.add_argument(
        "--year",
        type=int,
        default=None,
        help="Only use messages sent in this year (default: all messages)",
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
        "--topic-labels",
        default="analysis/out_frontend/topics_labels_extra.json",
        help="Path to topics_labels_extra.json (optional)",
    )
    ap.add_argument(
        "--out",
        default="analysis/out_frontend",
        help="Output directory",
    )
    ap.add_argument(
        "--revival-gap-hours",
        type=float,
        default=24.0,
        help="Gap in hours to consider topic revival (default: 24.0)",
    )
    ap.add_argument(
        "--min-messages-for-keywords",
        type=int,
        default=100,
        help="Minimum messages required to extract keywords (default: 100)",
    )
    ap.add_argument(
        "--keywords-topk",
        type=int,
        default=30,
        help="Number of top keywords to extract per topic (default: 30)",
    )
    ap.add_argument(
        "--stopwords-path",
        default=None,
        help="Path to stopwords file (optional)",
    )
    ap.add_argument(
        "--monthly-wordcloud-topk",
        type=int,
        default=800,
        help="Top K terms for each monthly group wordcloud (default: 800)",
    )
    ap.add_argument(
        "--yearly-user-wordcloud-topk",
        type=int,
        default=800,
        help="Top K terms for each user's yearly wordcloud (default: 800)",
    )

    ap.add_argument(
        "--galaxy-top-segments",
        type=int,
        default=400,
        help="Top-N segments (by message_count) to export for galaxy visualization",
    )
    ap.add_argument(
        "--embed-avatars",
        action="store_true",
        help="Embed QQ avatars as data URLs in users.json",
    )
    ap.add_argument(
        "--avatar-cache-dir",
        default=None,
        help="Directory to cache downloaded avatars (default: <out>/avatar_cache)",
    )
    ap.add_argument(
        "--avatar-size",
        type=int,
        default=140,
        help="QQ avatar size for embedding (default: 140)",
    )
    ap.add_argument(
        "--avatar-timeout",
        type=float,
        default=5.0,
        help="Avatar download timeout in seconds (default: 5.0)",
    )

    args = ap.parse_args()

    print("[1] Loading data...")
    group_id, messages = load_messages(args.input, year=args.year)
    segments = load_segments(args.segments)
    topic_stats = load_topic_stats(args.topics)

    print("[1.5] Enriching messages (sanitized output)...")
    enriched_messages, enrich_stats = enrich_messages_with_data(
        messages,
        segments,
        args.enriched,
        sanitize_for_output=True,
    )
    print(f"    Enrichment stats: {enrich_stats}")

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

    print("[4] Computing additional statistics...")
    global_stats = compute_global_stats(messages, enriched_messages)
    topic_metrics_extra = compute_topic_metrics_extra(
        topic_stats,
        enriched_messages,
        segments,
        revival_gap_hours=args.revival_gap_hours,
    )
    user_persona = compute_user_persona(
        enriched_messages,
        topic_stats,
        segments,
    )
    topic_keywords = compute_topic_keywords(
        enriched_messages,
        topic_stats,
        min_messages_for_keywords=args.min_messages_for_keywords,
        keywords_topk=args.keywords_topk,
        stopwords_path=args.stopwords_path,
    )

    monthly_wordcloud, user_wordcloud_yearly = compute_wordcloud_data(
        enriched_messages,
        stopwords_path=args.stopwords_path,
        monthly_topk=args.monthly_wordcloud_topk,
        yearly_user_topk=args.yearly_user_wordcloud_topk,
    )
    
    # Compute new metrics
    user_messaging_style = compute_user_messaging_style(
        enriched_messages,
        user_persona,
    )
    social_centrality = compute_social_centrality(graph_data)
    topic_loyalty = compute_topic_loyalty_score(
        enriched_messages,
        topic_stats,
    )
    achievements = compute_achievement_counts(
        user_messaging_style,
        user_persona,
    )
    
    # Compute user activity metrics
    user_activity_metrics = compute_user_activity_metric(
        enriched_messages,
        user_stats,
    )

    # Compute per-user longest consecutive-day streaks
    user_checkin_streak_days = compute_user_checkin_streak_days(enriched_messages)
    
    # Compute media statistics (voice is also compared with the same period last year)
    media_stats = compute_media_stats(
        enriched_messages,
        user_stats,
        previous_messages=load_previous_year_messages(args.input, args.year),
    )


    print("[5] Building frontend files...")
    ensure_dir(args.out)

    meta = build_meta(group_id, messages, topic_stats, enriched_messages)
    # Add flag indicating additional stats are available
    meta["has_global_stats"] = True
    write_json(f"{args.out}/meta.json", meta)

    timeline = build_timeline(enriched_topics, segments)
    write_json(f"{args.out}/timeline.json", timeline)

    avatar_cache_dir = (
        Path(args.avatar_cache_dir)
        if args.avatar_cache_dir
        else (Path(args.out) / "avatar_cache" if args.embed_avatars else None)
    )

    users = build_users(
        user_stats,
        embed_avatars=args.embed_avatars,
        avatar_cache_dir=avatar_cache_dir,
        avatar_size=args.avatar_size,
        avatar_timeout=args.avatar_timeout,
    )
    write_json(f"{args.out}/users.json", users)

    write_json(f"{args.out}/graph_data.json", graph_data)

    search_index = build_search_index(enriched_topics)
    write_json(f"{args.out}/search_index.json", search_index)

    galaxy_segments = build_galaxy_segments(
        enriched_topics,
        segments,
        top_n=args.galaxy_top_segments,
    )
    write_json(f"{args.out}/galaxy_segments.json", galaxy_segments)

    # Write new statistics files
    write_json(f"{args.out}/global_stats.json", global_stats)
    
    # Convert topic_metrics_extra to string-keyed dict for JSON compatibility
    topic_metrics_extra_str = {str(k): v for k, v in topic_metrics_extra.items()}
    write_json(f"{args.out}/topic_metrics_extra.json", topic_metrics_extra_str)
    
    # Convert user_persona to string-keyed dict (consistent with users.json)
    user_persona_str = {str(k): v for k, v in user_persona.items()}
    write_json(f"{args.out}/user_persona.json", user_persona_str)
    
    # Convert topic_keywords to string-keyed dict
    topic_keywords_str = {str(k): v for k, v in topic_keywords.items()}
    write_json(f"{args.out}/topic_keywords.json", topic_keywords_str)

    write_json(f"{args.out}/wordcloud_monthly.json", monthly_wordcloud)
    write_json(f"{args.out}/wordcloud_user_yearly.json", user_wordcloud_yearly)
    
    # Write new metric files
    user_messaging_style_str = {str(k): v for k, v in user_messaging_style.items()}
    write_json(f"{args.out}/user_messaging_style.json", user_messaging_style_str)
    
    social_centrality_str = {str(k): v for k, v in social_centrality.items()}
    write_json(f"{args.out}/social_centrality.json", social_centrality_str)
    
    topic_loyalty_str = {str(k): v for k, v in topic_loyalty.items()}
    write_json(f"{args.out}/topic_loyalty.json", topic_loyalty_str)
    
    write_json(f"{args.out}/achievements.json", achievements)
    
    # Write user activity metrics
    user_activity_metrics_str = {str(k): v for k, v in user_activity_metrics.items()}
    write_json(f"{args.out}/user_activity_metrics.json", user_activity_metrics_str)

    # Write per-user check-in streak days
    user_checkin_streak_days_str = {str(k): v for k, v in user_checkin_streak_days.items()}
    write_json(f"{args.out}/user_checkin_streak_days.json", user_checkin_streak_days_str)
    
    # Write media statistics
    write_json(f"{args.out}/media_stats.json", media_stats)

    # --- Precompute Hall of Fame awards (most frontend cost first) ---
    def _nickname(uid: int) -> str:
        return users.get(str(uid), {}).get("nickname") or str(uid)

    def _fmt_user(uid: int, value: str) -> Dict[str, Any]:
        return {"userId": uid, "nickname": _nickname(uid), "value": value}

    def _finalize_winners(winners: List[Dict[str, Any]]) -> Any:
        if not winners:
            return None
        if len(winners) == 1:
            return winners[0]
        return winners

    def _nearly_equal(a: float, b: float, eps: float = 1e-12) -> bool:
        return abs(a - b) <= eps

    def _top_ties(
        items: List[Dict[str, Any]],
        score_fn,
        direction: str,
        is_tie=None,
    ):
        scored = []
        for item in items:
            s = score_fn(item)
            if isinstance(s, (int, float)) and math.isfinite(s):
                scored.append((item, float(s)))
        if not scored:
            return None
        scored.sort(key=lambda x: x[1], reverse=(direction == "desc"))
        best = scored[0][1]
        tie_fn = is_tie or _nearly_equal
        winners = [item for item, s in scored if tie_fn(s, best)]
        return best, winners

    user_messaging_items = [{"user_id": uid, **metrics} for uid, metrics in user_messaging_style.items()]
    social_items = [{"user_id": uid, **metrics} for uid, metrics in social_centrality.items()]
    persona_items = [{"user_id": uid, **metrics} for uid, metrics in user_persona.items()]
    activity_items = [{"user_id": uid, **metrics} for uid, metrics in user_activity_metrics.items()]

    # Check-In King - Longest consecutive active streak
    checkin_winners = []
    if user_checkin_streak_days:
        entries = [{"user_id": uid, "streak": streak} for uid, streak in user_checkin_streak_days.items()]
        if entries:
            max_streak = max(e["streak"] for e in entries)
            winners = [e for e in entries if e["streak"] == max_streak]
            winners.sort(key=lambda e: users.get(str(e["user_id"]), {}).get("message_count", 0), reverse=True)
            checkin_winners = [_fmt_user(e["user_id"], f"{e['streak']}天") for e in winners]

    # Attendance King - Max active days
    attendance_winners = []
    attendance = _top_ties(
        activity_items,
        lambda m: m.get("active_days"),
        "desc",
        is_tie=lambda a, b: a == b,
    )
    if attendance:
        _, winners = attendance
        winners.sort(key=lambda e: users.get(str(e["user_id"]), {}).get("message_count", 0), reverse=True)
        attendance_winners = [_fmt_user(w["user_id"], f"{w.get('active_days', 0)}天") for w in winners]

    # Fastest Responder (lowest median reply latency)
    fastest_responder_winners = []
    fastest = _top_ties(
        user_messaging_items,
        lambda s: s.get("median_reply_latency_seconds"),
        "asc",
    )
    if fastest:
        _, winners = fastest
        fastest_responder_winners = [
            _fmt_user(w["user_id"], f"{(w.get('median_reply_latency_seconds', 0) / 60):.1f}分钟")
            for w in winners
        ]

    # Most Influential (PageRank)
    most_influential_winners = []
    most_influential = _top_ties(social_items, lambda s: s.get("pagerank"), "desc")
    if most_influential:
        _, winners = most_influential
        most_influential_winners = [
            _fmt_user(w["user_id"], f"{w.get('pagerank', 0):.2f}")
            for w in winners
        ]

    # Night Owl King (latest chronotype hour among night owls)
    night_owl_winners = []
    night_owl_candidates = [s for s in user_messaging_items if s.get("chronotype_label") == "Night Owl"]
    night_owl = _top_ties(night_owl_candidates, lambda s: s.get("chronotype_hour"), "desc")
    if night_owl:
        _, winners = night_owl
        for w in winners:
            hour = w.get("chronotype_hour", 0)
            hour_int = int(math.floor(hour))
            minutes = int(round((hour % 1) * 60))
            night_owl_winners.append(_fmt_user(w["user_id"], f"{hour_int}:{minutes:02d}"))

    # Conversation Architect (most firestarter topics)
    conversation_architect_winners = []
    conversation_architect = _top_ties(
        persona_items,
        lambda p: p.get("firestarter_topics_count"),
        "desc",
        is_tie=lambda a, b: a == b,
    )
    if conversation_architect:
        _, winners = conversation_architect
        conversation_architect_winners = [
            _fmt_user(w["user_id"], f"{w.get('firestarter_topics_count', 0)}个话题")
            for w in winners
        ]

    # Network Hub (highest degree)
    network_hub_winners = []
    network_hub = _top_ties(
        social_items,
        lambda s: s.get("degree"),
        "desc",
        is_tie=lambda a, b: a == b,
    )
    if network_hub:
        _, winners = network_hub
        network_hub_winners = [_fmt_user(w["user_id"], f"{w.get('degree', 0)}个连接") for w in winners]

    # Emoji Artist (highest emoji count)
    emoji_artist_winners = []
    emoji_artist = _top_ties(
        user_messaging_items,
        lambda s: s.get("emoji_count"),
        "desc",
        is_tie=lambda a, b: a == b,
    )
    if emoji_artist:
        _, winners = emoji_artist
        emoji_artist_winners = [_fmt_user(w["user_id"], f"{w.get('emoji_count', 0)}个表情") for w in winners]

    # The Inquisitor (highest question rate)
    inquisitor_winners = []
    inquisitor = _top_ties(user_messaging_items, lambda s: s.get("question_rate"), "desc")
    if inquisitor:
        _, winners = inquisitor
        inquisitor_winners = [_fmt_user(w["user_id"], f"{w.get('question_rate', 0):.1f}% 提问率") for w in winners]

    # The Novelist (highest avg message length)
    novelist_winners = []
    novelist = _top_ties(user_messaging_items, lambda s: s.get("avg_message_length_words"), "desc")
    if novelist:
        _, winners = novelist
        novelist_winners = [_fmt_user(w["user_id"], f"平均 {w.get('avg_message_length_words', 0):.1f} 字") for w in winners]

    # Featured Message King (most featured messages)
    featured_message_winners = []
    featured_entries = []
    for uid_str, user in users.items():
        count = user.get("featured_message_count", 0) or 0
        if count > 0:
            featured_entries.append({"user_id": int(uid_str), "featured_message_count": count})
    if featured_entries:
        max_featured = max(e["featured_message_count"] for e in featured_entries)
        winners = [e for e in featured_entries if e["featured_message_count"] == max_featured]
        featured_message_winners = [_fmt_user(e["user_id"], f"{e['featured_message_count']}条") for e in winners]

    # Repeat Parrot (most repeats within 15 minutes)
    repeat_winners = []
    if user_stats:
        repeat_counts = {uid: stats.get("repeat_count", 0) for uid, stats in user_stats.items()}
        if repeat_counts:
            max_repeat = max(repeat_counts.values())
            if max_repeat > 0:
                winners = [
                    {"user_id": uid, "repeat_count": count}
                    for uid, count in repeat_counts.items()
                    if count == max_repeat
                ]
                winners.sort(key=lambda e: users.get(str(e["user_id"]), {}).get("message_count", 0), reverse=True)
                repeat_winners = [
                    _fmt_user(e["user_id"], f"{int(e['repeat_count'])}次复读")
                    for e in winners
                ]

    # Withdraw Ninja (fastest average withdraw)
    from collections import defaultdict
    withdraw_times = defaultdict(list)
    for m in messages:
        uid = m.get("sender_qq")
        wa = m.get("withdrawn_after")
        if uid and wa is not None:
            try:
                withdraw_times[int(uid)].append(float(wa))
            except Exception:
                continue

    user_avg = {}
    for uid, times in withdraw_times.items():
        if len(times) >= 3:
            user_avg[uid] = sum(times) / len(times)

    withdraw_winners = []
    if user_avg:
        min_avg = min(user_avg.values())
        EPS = 1e-9
        winner_ids = [uid for uid, avg in user_avg.items() if abs(avg - min_avg) <= EPS]
        for uid in sorted(winner_ids):
            withdraw_winners.append(_fmt_user(uid, f"{min_avg:.1f}秒"))

    # Rednote Scholar (most Xiaohongshu shares)
    xiaohongshu_winners = []
    if media_stats and "by_user" in media_stats:
        xhs_counts = {}
        for uid_str, user_media in media_stats["by_user"].items():
            uid = int(uid_str)
            share_data = user_media.get("share", {})
            platform_counts = share_data.get("platform_counts", {})
            xhs_count = platform_counts.get("xiaohongshu", 0)
            if xhs_count > 0:
                xhs_counts[uid] = xhs_count

        if xhs_counts:
            max_xhs = max(xhs_counts.values())
            winner_ids = [uid for uid, count in xhs_counts.items() if count == max_xhs]
            for uid in sorted(winner_ids):
                xiaohongshu_winners.append(_fmt_user(uid, f"{max_xhs}次小红书分享"))

    hall_of_fame = {
        "withdrawNinja": _finalize_winners(withdraw_winners),
        "fastestResponder": _finalize_winners(fastest_responder_winners),
        "mostInfluential": _finalize_winners(most_influential_winners),
        "nightOwlKing": _finalize_winners(night_owl_winners),
        "conversationArchitect": _finalize_winners(conversation_architect_winners),
        "networkHub": _finalize_winners(network_hub_winners),
        "emojiArtist": _finalize_winners(emoji_artist_winners),
        "inquisitor": _finalize_winners(inquisitor_winners),
        "novelist": _finalize_winners(novelist_winners),
        "repeatParrot": _finalize_winners(repeat_winners),
        "attendanceKing": _finalize_winners(attendance_winners),
        "checkInKing": _finalize_winners(checkin_winners),
        "featuredMessageKing": _finalize_winners(featured_message_winners),
        "rednoteScholar": _finalize_winners(xiaohongshu_winners),
    }
    write_json(f"{args.out}/hall_of_fame.json", hall_of_fame)

    # Sanitize enriched_messages.jsonl after all computations are done (remove raw content)
    sanitize_enriched_messages_file(str(args.enriched))

    print(f"[done] Frontend data written to {args.out}/")
    print("    - meta.json")
    print("    - timeline.json")
    print("    - users.json")
    print("    - graph_data.json")
    print("    - search_index.json")
    print("    - global_stats.json")
    print("    - topic_metrics_extra.json")
    print("    - user_persona.json")
    print("    - topic_keywords.json")
    print("    - wordcloud_monthly.json")
    print("    - wordcloud_user_yearly.json")
    print("    - user_messaging_style.json")
    print("    - social_centrality.json")
    print("    - topic_loyalty.json")
    print("    - achievements.json")
    print("    - user_activity_metrics.json")
    print("    - user_checkin_streak_days.json")
    print("    - media_stats.json")
    print("    - hall_of_fame.json")


if __name__ == "__main__":
    main()

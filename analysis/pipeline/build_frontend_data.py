#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Build frontend-ready JSON files from the messages.
"""

import argparse
import base64
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import requests

from .io import (
    ensure_dir,
    is_withdrawn,
    load_conversations,
    load_messages,
    load_previous_year_messages,
    parse_ts,
    write_json,
)
from .time_rhythm import compute_time_rhythm
from .wordclouds import compute_wordcloud_data
from .stats import (
    build_social_graph,
    compute_global_stats,
    compute_media_stats,
    compute_user_activity_metric,
    compute_user_checkin_streak_days,
    compute_user_messaging_style,
    compute_user_persona,
    compute_user_reactions,
    compute_user_stats,
    mean_message_length,
    previous_year_window,
)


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


def build_meta(
    group_id: int,
    messages: List[Dict],
) -> Dict[str, Any]:
    """Build meta.json."""
    if not messages:
        return {"group_id": group_id}

    timestamps = [parse_ts(m.get("timestamp", "")) for m in messages if m.get("timestamp")]
    start_ts = min(timestamps) if timestamps else None
    end_ts = max(timestamps) if timestamps else None

    # Count unique users
    users = set(m.get("sender_qq") for m in messages if m.get("sender_qq"))

    # Count withdrawn messages
    withdrawn_count = sum(1 for m in messages if is_withdrawn(m))

    return {
        "group_id": group_id,
        "total_messages": len(messages),
        "start_timestamp": start_ts.isoformat(sep=" ") if start_ts else None,
        "end_timestamp": end_ts.isoformat(sep=" ") if end_ts else None,
        "total_users": len(users),
        "withdrawn_message_count": withdrawn_count,
    }


def build_previous_year(
    messages: List[Dict[str, Any]],
    previous_messages: List[Dict[str, Any]] | None,
) -> Dict[str, Any] | None:
    """The headline figures of the home page for the same period of the year before."""
    windowed = previous_year_window(messages, previous_messages) if previous_messages else None
    if windowed is None or not windowed[0]:
        return None
    window, span = windowed
    meta = build_meta(-1, window)
    styles = compute_user_messaging_style(window, compute_user_persona(window))
    return {
        **span["previous"],
        **{key: meta[key] for key in ("total_messages", "total_users", "withdrawn_message_count")},
        "peak_hour": compute_global_stats(window)["top_active_hours"][0]["hour"],
        "avg_message_length": mean_message_length(styles),
        "reaction_total": sum(m.get("reaction_count", 0) for m in window),
    }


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


def build_hall_of_fame(
    messages: List[Dict],
    users: Dict[str, Any],
    user_stats: Dict[int, Dict[str, Any]],
    graph_data: Dict[str, Any],
    user_messaging_style: Dict[int, Dict[str, Any]],
    user_activity_metrics: Dict[int, Dict[str, Any]],
    user_checkin_streak_days: Dict[int, int],
    media_stats: Dict[str, Any],
    user_reactions: Dict[int, Dict[str, Any]],
) -> Dict[str, Any]:
    """Build hall_of_fame.json: the winner of every award, a list of them when tied."""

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

    # Best partners (the two who talked with each other the most) and the social hub
    best_partners_winners = []
    if graph_data["edges"]:
        best = max(graph_data["edges"], key=lambda e: e["weight"])
        best_partners_winners = [
            _fmt_user(uid, f"互动{best['weight']}次") for uid in (best["source"], best["target"])
        ]

    network_hub_winners = []
    network_hub = _top_ties(
        [n for n in graph_data["nodes"] if n["sent"] + n["received"]],
        lambda n: n["sent"] + n["received"],
        "desc",
        is_tie=lambda a, b: a == b,
    )
    if network_hub:
        total, winners = network_hub
        network_hub_winners = [_fmt_user(n["id"], f"{int(total)}次互动") for n in winners]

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

    # Reaction Magnet (most emoji reactions received)
    reaction_winners = []
    reactions = _top_ties(
        [{"user_id": uid, **r} for uid, r in user_reactions.items()],
        lambda r: r["received"],
        "desc",
        is_tie=lambda a, b: a == b,
    )
    if reactions:
        _, winners = reactions
        reaction_winners = [_fmt_user(w["user_id"], f"{w['received']}个") for w in winners]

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

    return {
        "withdrawNinja": _finalize_winners(withdraw_winners),
        "fastestResponder": _finalize_winners(fastest_responder_winners),
        "bestPartners": _finalize_winners(best_partners_winners),
        "networkHub": _finalize_winners(network_hub_winners),
        "emojiArtist": _finalize_winners(emoji_artist_winners),
        "inquisitor": _finalize_winners(inquisitor_winners),
        "novelist": _finalize_winners(novelist_winners),
        "repeatParrot": _finalize_winners(repeat_winners),
        "attendanceKing": _finalize_winners(attendance_winners),
        "checkInKing": _finalize_winners(checkin_winners),
        "featuredMessageKing": _finalize_winners(featured_message_winners),
        "rednoteScholar": _finalize_winners(xiaohongshu_winners),
        "reactionMagnet": _finalize_winners(reaction_winners),
    }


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
        "--conversations",
        default=None,
        help="instances.json of topic_llm.split; without it the social graph only counts explicit replies",
    )
    ap.add_argument(
        "--out",
        default="analysis/out_frontend",
        help="Output directory",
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
        "--embed-avatars",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Embed QQ avatars as data URLs in users.json; without them the shared picture of a report shows initials",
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
    messages.sort(key=lambda m: m.get("seq", 0))

    print("[2] Computing statistics...")
    user_stats = compute_user_stats(messages)
    graph_data = build_social_graph(messages, load_conversations(args.conversations) if args.conversations else None)

    print("[4] Computing additional statistics...")
    global_stats = compute_global_stats(messages)
    user_persona = compute_user_persona(messages)
    monthly_wordcloud, user_wordcloud_yearly = compute_wordcloud_data(
        messages,
        stopwords_path=args.stopwords_path,
        monthly_topk=args.monthly_wordcloud_topk,
        yearly_user_topk=args.yearly_user_wordcloud_topk,
    )
    
    # Compute new metrics
    user_messaging_style = compute_user_messaging_style(
        messages,
        user_persona,
    )

    # Compute user activity metrics
    user_activity_metrics = compute_user_activity_metric(
        messages,
        user_stats,
    )

    # Compute per-user longest consecutive-day streaks
    user_checkin_streak_days = compute_user_checkin_streak_days(messages)
    
    user_reactions = compute_user_reactions(messages)

    # Figures that are compared with the same period last year
    previous_messages = load_previous_year_messages(args.input, args.year)
    global_stats["reaction_total"] = sum(r["received"] for r in user_reactions.values())
    global_stats["previous_year"] = build_previous_year(messages, previous_messages)

    # Compute media statistics (voice is also compared with the same period last year)
    media_stats = compute_media_stats(
        messages,
        user_stats,
        previous_messages=previous_messages,
    )


    print("[5] Building frontend files...")
    ensure_dir(args.out)

    meta = build_meta(group_id, messages)
    # Add flag indicating additional stats are available
    meta["has_global_stats"] = True
    write_json(f"{args.out}/meta.json", meta)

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

    # Write new statistics files
    write_json(f"{args.out}/global_stats.json", global_stats)
    
    # Convert user_persona to string-keyed dict (consistent with users.json)
    user_persona_str = {str(k): v for k, v in user_persona.items()}
    write_json(f"{args.out}/user_persona.json", user_persona_str)
    
    write_json(f"{args.out}/wordcloud_monthly.json", monthly_wordcloud)
    write_json(f"{args.out}/wordcloud_user_yearly.json", user_wordcloud_yearly)
    
    # Write new metric files
    user_messaging_style_str = {str(k): v for k, v in user_messaging_style.items()}
    write_json(f"{args.out}/user_messaging_style.json", user_messaging_style_str)
    
    
    # Write user activity metrics
    user_activity_metrics_str = {str(k): v for k, v in user_activity_metrics.items()}
    write_json(f"{args.out}/user_activity_metrics.json", user_activity_metrics_str)

    # Write per-user check-in streak days
    user_checkin_streak_days_str = {str(k): v for k, v in user_checkin_streak_days.items()}
    write_json(f"{args.out}/user_checkin_streak_days.json", user_checkin_streak_days_str)
    
    # Emoji reactions each member received
    write_json(f"{args.out}/user_reactions.json", {str(k): v for k, v in user_reactions.items()})

    # Write media statistics
    write_json(f"{args.out}/media_stats.json", media_stats)

    # When the group talks: weekday x hour grid, daily rhythm and the time awards
    time_rhythm = compute_time_rhythm(
        messages,
        nicknames={int(uid): u.get("nickname") or uid for uid, u in users.items()},
    )
    write_json(f"{args.out}/time_rhythm.json", time_rhythm)

    write_json(
        f"{args.out}/hall_of_fame.json",
        build_hall_of_fame(
            messages, users, user_stats, graph_data, user_messaging_style,
            user_activity_metrics, user_checkin_streak_days, media_stats, user_reactions,
        ),
    )

    print(f"[done] Frontend data written to {args.out}/")
    print("    - meta.json")
    print("    - users.json")
    print("    - graph_data.json")
    print("    - global_stats.json")
    print("    - user_persona.json")
    print("    - wordcloud_monthly.json")
    print("    - wordcloud_user_yearly.json")
    print("    - user_messaging_style.json")
    print("    - user_activity_metrics.json")
    print("    - user_checkin_streak_days.json")
    print("    - user_reactions.json")
    print("    - media_stats.json")
    print("    - time_rhythm.json")
    print("    - hall_of_fame.json")


if __name__ == "__main__":
    main()

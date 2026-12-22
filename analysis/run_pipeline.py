#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interactive helper to run the analysis pipeline with default parameters
and copy the generated frontend JSON files into `frontend/public/data`.

By default this script:
1) Enriches messages with topic/segment labels (reuses existing file if present).
2) Builds frontend JSON assets.
3) Copies the assets into the frontend data directory.

Run interactively (prompts) or pass --yes for non-interactive mode.
"""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path
from typing import List, Sequence

from analysis.chat_topics_dashscope import run_chat_topics as run_chat_topics_module
from analysis.pipeline.llm_topic_labels import run_llm_topic_labels as run_llm_topic_labels_module

from analysis.pipeline.build_frontend_data import (
    build_meta,
    build_search_index,
    build_timeline,
    build_users,
    build_galaxy_segments,
    load_enriched_messages,
    sanitize_enriched_messages_file,
)
from analysis.pipeline.enrich_messages import enrich_messages, enrich_messages_with_data
from analysis.pipeline.user_summaries import run_user_summaries
from analysis.pipeline.io import (
    ensure_dir,
    load_messages,
    load_previous_year_messages,
    load_segments,
    load_topic_stats,
    write_json,
)
from analysis.pipeline.keywords import compute_topic_keywords
from analysis.pipeline.stats import (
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
from analysis.pipeline.time_rhythm import compute_time_rhythm
from analysis.pipeline.wordclouds import compute_wordcloud_data


REQUIRED_FILES = [
    "meta.json",
    "timeline.json",
    "users.json",
    "graph_data.json",
    "search_index.json",
    "global_stats.json",
    "topic_metrics_extra.json",
    "user_persona.json",
    "topic_keywords.json",
    "user_messaging_style.json",
    "social_centrality.json",
    "topic_loyalty.json",
    "achievements.json",
    "user_activity_metrics.json",
    "user_checkin_streak_days.json",
    "media_stats.json",
    "wordcloud_monthly.json",
    "wordcloud_user_yearly.json",
    "galaxy_segments.json",
    "hall_of_fame.json",
    "time_rhythm.json",
    "user_annual_summaries.json",
]

# NOTE: enriched_messages.jsonl is intentionally excluded from frontend assets
# to keep the deployed bundle small. It is only needed for local analysis.


def run_chat_topics(
    input_path: Path,
    out_dir: Path,
    api_key: str | None,
    extra_args: Sequence[str] | None = None,
    year: int | None = None,
) -> None:
    """Run chat_topics_dashscope via module (no subprocess)."""
    argv = list(extra_args) if extra_args else None
    run_chat_topics_module(
        input_path=str(input_path),
        out_dir=str(out_dir),
        api_key=api_key,
        extra_args=argv,
        year=year,
    )


def run_topic_labels(
    topics_path: Path,
    out_path: Path,
    api_key: str | None,
    extra_args: Sequence[str] | None = None,
) -> None:
    """Run llm_topic_labels via module."""
    argv = list(extra_args) if extra_args else None
    run_llm_topic_labels_module(
        topics_path=str(topics_path),
        out_path=str(out_path),
        api_key=api_key,
        extra_args=argv,
    )


def confirm(message: str, default: bool = True) -> bool:
    """Simple interactive confirm helper."""
    suffix = "[Y/n]" if default else "[y/N]"
    resp = input(f"{message} {suffix} ").strip().lower()
    if not resp:
        return default
    return resp.startswith("y")


def copy_outputs(src_dir: Path, dest_dir: Path, filenames: List[str]) -> List[Path]:
    """Copy selected JSON files from src_dir to dest_dir."""
    ensure_dir(str(dest_dir))
    copied: List[Path] = []
    for name in filenames:
        src = src_dir / name
        dest = dest_dir / name
        if src.exists():
            shutil.copy2(src, dest)
            copied.append(dest)
        else:
            print(f"[warn] Missing expected file, skip copy: {src}")
    return copied


def build_frontend_assets(
    input_path: Path,
    enriched_path: Path,
    segments_path: Path,
    topics_path: Path,
    topic_labels_path: Path,
    out_dir: Path,
    revival_gap_hours: float = 24.0,
    min_messages_for_keywords: int = 100,
    keywords_topk: int = 30,
    stopwords_path: Path | None = None,
    galaxy_top_segments: int = 400,
    pre_enriched: List[dict] | None = None,
    embed_avatars: bool = False,
    avatar_cache_dir: Path | None = None,
    avatar_size: int = 140,
    avatar_timeout: float = 5.0,
    year: int | None = None,
) -> List[Path]:
    """Run the same steps as build_frontend_data.main and return written files."""
    print("[2] Loading data for frontend build...")
    group_id, messages = load_messages(str(input_path), year=year)
    enriched_messages = pre_enriched if pre_enriched is not None else load_enriched_messages(str(enriched_path))
    segments = load_segments(str(segments_path))
    topic_stats = load_topic_stats(str(topics_path))

    print("[3] Computing statistics...")
    enriched_topics = enrich_topics(topic_stats, enriched_messages, segments)
    user_stats = compute_user_stats(enriched_messages, topic_stats)
    graph_data = build_social_graph(enriched_messages)

    # Merge optional topic labels
    if topic_labels_path and topic_labels_path.exists():
        print(f"    Merging topic labels from {topic_labels_path} ...")
        import json

        with open(topic_labels_path, "r", encoding="utf-8") as f:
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
        revival_gap_hours=revival_gap_hours,
    )
    user_persona = compute_user_persona(
        enriched_messages,
        topic_stats,
        segments,
    )
    topic_keywords = compute_topic_keywords(
        enriched_messages,
        topic_stats,
        min_messages_for_keywords=min_messages_for_keywords,
        keywords_topk=keywords_topk,
        stopwords_path=str(stopwords_path) if stopwords_path else None,
    )

    monthly_wordcloud, user_wordcloud_yearly = compute_wordcloud_data(
        enriched_messages,
        stopwords_path=str(stopwords_path) if stopwords_path else None,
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

    # Compute per-user check-in streaks
    user_checkin_streak_days = compute_user_checkin_streak_days(enriched_messages)

    # Compute media statistics (voice is also compared with the same period last year)
    media_stats = compute_media_stats(
        enriched_messages,
        user_stats,
        previous_messages=load_previous_year_messages(str(input_path), year),
    )

    print(f"[5] Writing frontend files to {out_dir} ...")
    ensure_dir(str(out_dir))

    written: List[Path] = []

    meta = build_meta(group_id, messages, topic_stats, enriched_messages)
    meta["has_global_stats"] = True
    meta_path = out_dir / "meta.json"
    write_json(str(meta_path), meta)
    written.append(meta_path)

    timeline_path = out_dir / "timeline.json"
    write_json(str(timeline_path), build_timeline(enriched_topics, segments))
    written.append(timeline_path)

    users_path = out_dir / "users.json"
    write_json(
        str(users_path),
        build_users(
            user_stats,
            embed_avatars=embed_avatars,
            avatar_cache_dir=avatar_cache_dir,
            avatar_size=avatar_size,
            avatar_timeout=avatar_timeout,
        ),
    )
    written.append(users_path)

    graph_path = out_dir / "graph_data.json"
    write_json(str(graph_path), graph_data)
    written.append(graph_path)

    search_index_path = out_dir / "search_index.json"
    write_json(str(search_index_path), build_search_index(enriched_topics))
    written.append(search_index_path)

    galaxy_segments_path = out_dir / "galaxy_segments.json"
    write_json(
        str(galaxy_segments_path),
        build_galaxy_segments(enriched_topics, segments, top_n=galaxy_top_segments),
    )
    written.append(galaxy_segments_path)

    global_stats_path = out_dir / "global_stats.json"
    write_json(str(global_stats_path), global_stats)
    written.append(global_stats_path)

    topic_metrics_path = out_dir / "topic_metrics_extra.json"
    topic_metrics_extra_str = {str(k): v for k, v in topic_metrics_extra.items()}
    write_json(str(topic_metrics_path), topic_metrics_extra_str)
    written.append(topic_metrics_path)

    user_persona_path = out_dir / "user_persona.json"
    user_persona_str = {str(k): v for k, v in user_persona.items()}
    write_json(str(user_persona_path), user_persona_str)
    written.append(user_persona_path)

    topic_keywords_path = out_dir / "topic_keywords.json"
    topic_keywords_str = {str(k): v for k, v in topic_keywords.items()}
    write_json(str(topic_keywords_path), topic_keywords_str)
    written.append(topic_keywords_path)

    monthly_wordcloud_path = out_dir / "wordcloud_monthly.json"
    write_json(str(monthly_wordcloud_path), monthly_wordcloud)
    written.append(monthly_wordcloud_path)

    user_wordcloud_yearly_path = out_dir / "wordcloud_user_yearly.json"
    write_json(str(user_wordcloud_yearly_path), user_wordcloud_yearly)
    written.append(user_wordcloud_yearly_path)
    
    # Write new metric files
    user_messaging_style_path = out_dir / "user_messaging_style.json"
    user_messaging_style_str = {str(k): v for k, v in user_messaging_style.items()}
    write_json(str(user_messaging_style_path), user_messaging_style_str)
    written.append(user_messaging_style_path)
    
    social_centrality_path = out_dir / "social_centrality.json"
    social_centrality_str = {str(k): v for k, v in social_centrality.items()}
    write_json(str(social_centrality_path), social_centrality_str)
    written.append(social_centrality_path)
    
    topic_loyalty_path = out_dir / "topic_loyalty.json"
    topic_loyalty_str = {str(k): v for k, v in topic_loyalty.items()}
    write_json(str(topic_loyalty_path), topic_loyalty_str)
    written.append(topic_loyalty_path)
    
    achievements_path = out_dir / "achievements.json"
    write_json(str(achievements_path), achievements)
    written.append(achievements_path)
    
    # Write user activity metrics
    user_activity_metrics_path = out_dir / "user_activity_metrics.json"
    user_activity_metrics_str = {str(k): v for k, v in user_activity_metrics.items()}
    write_json(str(user_activity_metrics_path), user_activity_metrics_str)
    written.append(user_activity_metrics_path)

    # Write per-user check-in streaks
    user_checkin_streak_days_path = out_dir / "user_checkin_streak_days.json"
    user_checkin_streak_days_str = {str(k): v for k, v in user_checkin_streak_days.items()}
    write_json(str(user_checkin_streak_days_path), user_checkin_streak_days_str)
    written.append(user_checkin_streak_days_path)

    # Write media statistics
    media_stats_path = out_dir / "media_stats.json"
    write_json(str(media_stats_path), media_stats)
    written.append(media_stats_path)

    # When the group talks: weekday x hour grid, daily rhythm and the time awards
    time_rhythm_path = out_dir / "time_rhythm.json"
    write_json(
        str(time_rhythm_path),
        compute_time_rhythm(
            enriched_messages,
            nicknames={uid: s.get("nickname") or str(uid) for uid, s in user_stats.items()},
        ),
    )
    written.append(time_rhythm_path)

    # Write Hall of Fame: 闪撤忍者 (fastest withdraw speed) + 复读狂魔
    # Compute average withdraw time per user (require at least 3 withdrawals)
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
            nickname = user_stats.get(uid, {}).get("nickname") or str(uid)
            value = f"{min_avg:.1f}秒"
            withdraw_winners.append({"userId": uid, "nickname": nickname, "value": value})

    # Repeat award (复读狂魔): most repeat_count within 15-minute window
    repeat_winners = []
    if user_stats:
        repeat_counts = {uid: stats.get("repeat_count", 0) for uid, stats in user_stats.items()}
        if repeat_counts:
            max_repeat = max(repeat_counts.values())
            if max_repeat > 0:
                for uid, count in repeat_counts.items():
                    if count == max_repeat:
                        nickname = user_stats.get(uid, {}).get("nickname") or str(uid)
                        repeat_winners.append({
                            "userId": uid,
                            "nickname": nickname,
                            "value": f"{int(count)}次复读",
                        })

    # --- Add 红学家 award (most Xiaohongshu shares) ---
    xiaohongshu_winners = []
    if media_stats and 'by_user' in media_stats:
        # Get Xiaohongshu share counts for all users
        xhs_counts = {}
        for uid_str, user_media in media_stats['by_user'].items():
            uid = int(uid_str)
            share_data = user_media.get('share', {})
            platform_counts = share_data.get('platform_counts', {})
            xhs_count = platform_counts.get('xiaohongshu', 0)
            if xhs_count > 0:
                xhs_counts[uid] = xhs_count
        
        if xhs_counts:
            max_xhs = max(xhs_counts.values())
            winner_ids = [uid for uid, count in xhs_counts.items() if count == max_xhs]
            for uid in sorted(winner_ids):
                nickname = user_stats.get(uid, {}).get("nickname") or str(uid)
                xiaohongshu_winners.append({
                    "userId": uid,
                    "nickname": nickname,
                    "value": f"{max_xhs}次分享",
                })

    hall_of_fame = {
        "withdrawNinja": (withdraw_winners[0] if len(withdraw_winners) == 1 else (withdraw_winners if withdraw_winners else None)),
        "repeatParrot": (repeat_winners[0] if len(repeat_winners) == 1 else (repeat_winners if repeat_winners else None)),
        "rednoteScholar": (xiaohongshu_winners[0] if len(xiaohongshu_winners) == 1 else (xiaohongshu_winners if xiaohongshu_winners else None)),
    }
    hof_path = out_dir / "hall_of_fame.json"
    write_json(str(hof_path), hall_of_fame)
    written.append(hof_path)

    # Sanitize enriched_messages.jsonl after all computations are done (remove raw content)
    sanitize_enriched_messages_file(str(enriched_path))

    return written


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Run analysis pipeline with defaults and copy outputs to frontend/public/data",
    )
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
        "--topics-out-dir",
        default="analysis/out_topics",
        help="Where to store generated topics/segments if run",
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
        "--enriched",
        default="analysis/out_frontend/enriched_messages.jsonl",
        help="Output path for enriched_messages.jsonl",
    )
    ap.add_argument(
        "--topic-labels",
        default="analysis/out_frontend/topics_labels_extra.json",
        help="Path to topics_labels_extra.json (optional merge)",
    )
    ap.add_argument(
        "--out",
        default="analysis/out_frontend",
        help="Intermediate output directory for frontend assets",
    )
    ap.add_argument(
        "--front-data-dir",
        default="frontend/public/data",
        help="Destination directory for the frontend JSON files",
    )
    ap.add_argument(
        "--force-enrich",
        action="store_true",
        help="Re-run message enrichment even if the output already exists",
    )
    ap.add_argument(
        "--force-topics",
        action="store_true",
        help="Re-run chat_topics_dashscope even if topic files exist",
    )
    ap.add_argument(
        "--force-labels",
        action="store_true",
        help="Re-run topic labeling even if output exists",
    )
    ap.add_argument(
        "--skip-labels",
        action="store_true",
        help="Skip topic labeling step",
    )
    ap.add_argument(
        "--yes",
        action="store_true",
        help="Run non-interactively (skip confirmations)",
    )
    ap.add_argument(
        "--revival-gap-hours",
        type=float,
        default=24.0,
        help="Gap in hours to count a topic revival",
    )
    ap.add_argument(
        "--min-messages-for-keywords",
        type=int,
        default=100,
        help="Minimum messages required to extract keywords",
    )
    ap.add_argument(
        "--keywords-topk",
        type=int,
        default=30,
        help="Top K keywords per topic",
    )
    ap.add_argument(
        "--stopwords-path",
        default=None,
        help="Optional stopwords file for keyword extraction",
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
    ap.add_argument(
        "--chat-api-key",
        default=os.environ.get("DASHSCOPE_API_KEY", None),
        help="DashScope API key (env DASHSCOPE_API_KEY also respected)",
    )
    ap.add_argument(
        "--chat-extra-args",
        nargs=argparse.REMAINDER,
        default=None,
        help="Extra args forwarded to chat_topics_dashscope (advanced)",
    )

    args = ap.parse_args()

    input_path = Path(args.input)
    topics_out_dir = Path(args.topics_out_dir)
    segments_path = Path(args.segments)
    topics_path = Path(args.topics)
    enriched_path = Path(args.enriched)
    topic_labels_path = Path(args.topic_labels)
    out_dir = Path(args.out)
    front_data_dir = Path(args.front_data_dir)
    stopwords_path = Path(args.stopwords_path) if args.stopwords_path else None
    avatar_cache_dir = (
        Path(args.avatar_cache_dir)
        if args.avatar_cache_dir
        else (out_dir / "avatar_cache" if args.embed_avatars else None)
    )

    print("[0] Planned run with the following settings:")
    print(f"    messages:      {input_path}")
    print(f"    year:          {args.year or 'all'}")
    print(f"    topics out:    {topics_out_dir}")
    print(f"    segments:      {segments_path}")
    print(f"    topics:        {topics_path}")
    print(f"    enriched out:  {enriched_path}")
    print(f"    frontend out:  {out_dir}")
    print(f"    copy target:   {front_data_dir}")
    print(f"    topic labels:  {topic_labels_path} (if exists)")

    if not args.yes and not confirm("Continue with these settings?"):
        print("Aborted by user.")
        return

    # Basic existence checks (messages only); topics/segments handled below
    if not input_path.exists():
        raise FileNotFoundError(f"Missing required messages file: {input_path}")

    # Ensure topics/segments exist, otherwise run chat_topics_dashscope
    topics_ready = segments_path.exists() and topics_path.exists()
    if not topics_ready or args.force_topics:
        print("[chat-topics] Generating topics/segments...")
        topics_out_dir.mkdir(parents=True, exist_ok=True)
        run_chat_topics(
            input_path=input_path,
            out_dir=topics_out_dir,
            api_key=args.chat_api_key,
            extra_args=args.chat_extra_args,
            year=args.year,
        )
        segments_path = topics_out_dir / "segments_with_topics.json"
        topics_path = topics_out_dir / "topic_stats.json"
        print(f"[chat-topics] Done. segments={segments_path} topics={topics_path}")
    else:
        print(f"[chat-topics] Reusing existing topics: {segments_path}, {topics_path}")

    # Generate topic labels (LLM)
    if not args.skip_labels:
        print("[0.5] Checking/Generating topic labels...")
        label_args = ["--skip-noise"]
        if topic_labels_path.exists() and not args.force_labels:
            label_args.append("--resume")
        
        run_topic_labels(
            topics_path=topics_path,
            out_path=topic_labels_path,
            api_key=args.chat_api_key,
            extra_args=label_args,
        )

    print("[1] Enriching messages (sanitized output)...")
    _, messages_for_enrich = load_messages(str(input_path), year=args.year)
    segments_for_enrich = load_segments(str(segments_path))
    enriched_messages, stats = enrich_messages_with_data(
        messages_for_enrich,
        segments_for_enrich,
        str(enriched_path),
        sanitize_for_output=True,
    )
    print(f"    Enrichment stats: {stats}")

    build_frontend_assets(
        input_path=input_path,
        enriched_path=enriched_path,
        segments_path=segments_path,
        topics_path=topics_path,
        topic_labels_path=topic_labels_path,
        out_dir=out_dir,
        revival_gap_hours=args.revival_gap_hours,
        min_messages_for_keywords=args.min_messages_for_keywords,
        keywords_topk=args.keywords_topk,
        stopwords_path=stopwords_path,
        galaxy_top_segments=args.galaxy_top_segments,
        pre_enriched=enriched_messages,
        embed_avatars=args.embed_avatars,
        avatar_cache_dir=avatar_cache_dir,
        avatar_size=args.avatar_size,
        avatar_timeout=args.avatar_timeout,
        year=args.year,
    )

    print("[2] Generating user annual summaries...")
    run_user_summaries(
        str(out_dir),
        api_key=args.chat_api_key,
        messages_path=str(input_path),
        year=args.year,
    )

    print(f"[done] Frontend assets written to {out_dir}")

    copied = copy_outputs(out_dir, front_data_dir, REQUIRED_FILES)
    print(f"[done] Copied {len(copied)} files to {front_data_dir}")
    for path in copied:
        print(f"    - {path}")

    # Remove any stale enriched_messages.jsonl in frontend assets to avoid oversized deploys.
    enriched_front = front_data_dir / "enriched_messages.jsonl"
    if enriched_front.exists():
        enriched_front.unlink()
        print(f"[cleanup] Removed {enriched_front} (not required for frontend)")

    if not args.yes:
        print("All steps completed.")


if __name__ == "__main__":
    main()

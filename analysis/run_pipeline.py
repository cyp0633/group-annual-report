#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interactive helper to run the analysis pipeline with default parameters
and publish the result for the site.

By default this script:
1) Computes the statistics and builds the frontend JSON assets.
2) Splits them into public files and one private report per member (analysis.publish_site).

Run interactively (prompts) or pass --yes for non-interactive mode.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List


from analysis.pipeline.build_frontend_data import (
    build_hall_of_fame,
    build_meta,
    build_previous_year,
    build_users,
)
from analysis.pipeline.io import (
    ensure_dir,
    load_conversations,
    load_messages,
    load_previous_year_messages,
    write_json,
)
from analysis.pipeline.stats import (
    build_social_graph,
    compute_global_stats,
    compute_media_stats,
    compute_user_activity_metric,
    compute_user_checkin_streak_days,
    compute_user_messaging_style,
    compute_user_persona,
    compute_user_reactions,
    compute_user_stats,
)
from analysis.pipeline.time_rhythm import compute_time_rhythm
from analysis.pipeline.wordclouds import compute_wordcloud_data
from analysis.publish_site import publish_site


def confirm(message: str, default: bool = True) -> bool:
    """Simple interactive confirm helper."""
    suffix = "[Y/n]" if default else "[y/N]"
    resp = input(f"{message} {suffix} ").strip().lower()
    if not resp:
        return default
    return resp.startswith("y")


def build_frontend_assets(
    input_path: Path,
    out_dir: Path,
    stopwords_path: Path | None = None,
    embed_avatars: bool = False,
    avatar_cache_dir: Path | None = None,
    avatar_size: int = 140,
    avatar_timeout: float = 5.0,
    year: int | None = None,
    conversations_path: str | None = None,
) -> List[Path]:
    """Run the same steps as build_frontend_data.main and return written files."""
    print("[1] Loading data for frontend build...")
    group_id, messages = load_messages(str(input_path), year=year)
    messages.sort(key=lambda m: m.get("seq", 0))

    print("[2] Computing statistics...")
    user_stats = compute_user_stats(messages)
    graph_data = build_social_graph(messages, load_conversations(conversations_path) if conversations_path else None)

    print("[3] Computing additional statistics...")
    global_stats = compute_global_stats(messages)
    user_persona = compute_user_persona(messages)
    monthly_wordcloud, user_wordcloud_yearly = compute_wordcloud_data(
        messages,
        stopwords_path=str(stopwords_path) if stopwords_path else None,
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

    # Compute per-user check-in streaks
    user_checkin_streak_days = compute_user_checkin_streak_days(messages)

    user_reactions = compute_user_reactions(messages)

    # Figures that are compared with the same period last year
    previous_messages = load_previous_year_messages(str(input_path), year)
    global_stats["reaction_total"] = sum(r["received"] for r in user_reactions.values())
    global_stats["previous_year"] = build_previous_year(messages, previous_messages)

    # Compute media statistics (voice is also compared with the same period last year)
    media_stats = compute_media_stats(
        messages,
        user_stats,
        previous_messages=previous_messages,
    )

    print(f"[4] Writing frontend files to {out_dir} ...")
    ensure_dir(str(out_dir))

    written: List[Path] = []

    meta = build_meta(group_id, messages)
    meta["has_global_stats"] = True
    meta_path = out_dir / "meta.json"
    write_json(str(meta_path), meta)
    written.append(meta_path)

    users_path = out_dir / "users.json"
    users = build_users(
        user_stats,
        embed_avatars=embed_avatars,
        avatar_cache_dir=avatar_cache_dir,
        avatar_size=avatar_size,
        avatar_timeout=avatar_timeout,
    )
    write_json(str(users_path), users)
    written.append(users_path)

    graph_path = out_dir / "graph_data.json"
    write_json(str(graph_path), graph_data)
    written.append(graph_path)

    global_stats_path = out_dir / "global_stats.json"
    write_json(str(global_stats_path), global_stats)
    written.append(global_stats_path)

    user_persona_path = out_dir / "user_persona.json"
    user_persona_str = {str(k): v for k, v in user_persona.items()}
    write_json(str(user_persona_path), user_persona_str)
    written.append(user_persona_path)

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

    # Emoji reactions each member received
    user_reactions_path = out_dir / "user_reactions.json"
    write_json(str(user_reactions_path), {str(k): v for k, v in user_reactions.items()})
    written.append(user_reactions_path)

    # Write media statistics
    media_stats_path = out_dir / "media_stats.json"
    write_json(str(media_stats_path), media_stats)
    written.append(media_stats_path)

    # When the group talks: weekday x hour grid, daily rhythm and the time awards
    time_rhythm_path = out_dir / "time_rhythm.json"
    write_json(
        str(time_rhythm_path),
        compute_time_rhythm(
            messages,
            nicknames={uid: s.get("nickname") or str(uid) for uid, s in user_stats.items()},
        ),
    )
    written.append(time_rhythm_path)

    hall_of_fame = build_hall_of_fame(
        messages, users, user_stats, graph_data, user_messaging_style,
        user_activity_metrics, user_checkin_streak_days, media_stats, user_reactions,
    )
    hof_path = out_dir / "hall_of_fame.json"
    write_json(str(hof_path), hall_of_fame)
    written.append(hof_path)

    return written


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Run analysis pipeline with defaults and publish them to server/data",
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
        "--conversations",
        default=None,
        help="instances.json of topic_llm.split; without it the social graph only counts explicit replies",
    )
    ap.add_argument(
        "--out",
        default="analysis/out_frontend",
        help="Intermediate output directory for frontend assets",
    )
    ap.add_argument(
        "--site-dir",
        default="server/data/site",
        help="Destination directory for the files all members may load",
    )
    ap.add_argument(
        "--reports-dir",
        default="server/data/reports",
        help="Destination directory for the personal reports, one file per member",
    )
    ap.add_argument(
        "--yes",
        action="store_true",
        help="Run non-interactively (skip confirmations)",
    )
    ap.add_argument(
        "--stopwords-path",
        default=None,
        help="Optional stopwords file for the word clouds",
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

    input_path = Path(args.input)
    out_dir = Path(args.out)
    site_dir = Path(args.site_dir)
    stopwords_path = Path(args.stopwords_path) if args.stopwords_path else None
    avatar_cache_dir = (
        Path(args.avatar_cache_dir)
        if args.avatar_cache_dir
        else (out_dir / "avatar_cache" if args.embed_avatars else None)
    )

    print("[0] Planned run with the following settings:")
    print(f"    messages:      {input_path}")
    print(f"    year:          {args.year or 'all'}")
    print(f"    frontend out:  {out_dir}")
    print(f"    for members:   {site_dir}")
    print(f"    reports:       {args.reports_dir}")

    if not args.yes and not confirm("Continue with these settings?"):
        print("Aborted by user.")
        return

    if not input_path.exists():
        raise FileNotFoundError(f"Missing required messages file: {input_path}")

    build_frontend_assets(
        input_path=input_path,
        out_dir=out_dir,
        stopwords_path=stopwords_path,
        embed_avatars=args.embed_avatars,
        avatar_cache_dir=avatar_cache_dir,
        avatar_size=args.avatar_size,
        avatar_timeout=args.avatar_timeout,
        year=args.year,
        conversations_path=args.conversations,
    )

    print(f"[done] Frontend assets written to {out_dir}")

    publish_site(out_dir, site_dir, Path(args.reports_dir))

    if not args.yes:
        print("All steps completed. Next: analysis.topic_llm.export, analysis.topic_llm.verdict, then analysis.publish_site.")


if __name__ == "__main__":
    main()

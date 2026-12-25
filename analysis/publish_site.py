#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Split the built data into what every member may load and what only its owner may see.

    uv run -m analysis.publish_site --data analysis/out_frontend

Run it last, after the statistics, the topic export and the verdicts.

server/data/site/               the data behind the pages, for every member with a link
server/data/site/months/        the pictures behind the months of the timeline, named in months.json
server/data/reports/<QQ>.json   one personal report each, for whoever has its link
server/data/reports/<QQ>.svg    the illustration of its verdict, if there is one; also .png, .webp or .jpg

server/app.py hands all of it out. Nothing goes into frontend/public, which anybody can load, and
what earlier versions of this script left there is removed. Only the files named here reach the
other members.
A report compares its owner with the group. The figures it needs for that are lists of bare
numbers, each sorted by itself, so they do not say whose they are.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path
from typing import Any, Dict, List

from analysis.pipeline.stats import mean_message_length

# Copied as they are, when they exist
SHARED_FILES = ["meta.json", "graph_data.json", "hall_of_fame.json", "wordcloud_monthly.json", "topics.json", "home.json", "months.json", "replays.json"]
REQUIRED = ["meta.json", "users.json", "global_stats.json", "media_stats.json", "time_rhythm.json", "user_messaging_style.json"]

COMPARED_STYLE = ["avg_message_length_words", "reply_rate", "max_consecutive_messages", "emoji_density",
                  "night_owl_ratio", "median_reply_latency_seconds"]
COMPARED_RHYTHM = ["weekend_ratio", "late_nights", "early_mornings", "work_share"]
PICTURES = {".svg", ".png", ".webp", ".jpg"}
OLD_PUBLIC = Path("frontend/public/data")
MAX_POINTS = 60  # members on the rhythm map, the most active ones


def _numbers(rows: List[Dict[str, Any]], key: str) -> List[float]:
    return sorted(row[key] for row in rows if row.get(key) is not None)


def rhythm_points(rhythm: Dict[str, Any]) -> Dict[str, Dict[str, float]]:
    """Members on the rhythm map: mean time of day and log2(weekend / weekday)."""
    ranked = [(qq, u) for qq, u in rhythm["users"].items()
              if u["eligible"] and u["center_minute"] is not None and u["weekend_ratio"]]
    ranked.sort(key=lambda x: -x[1]["message_count"])
    return {qq: {"cx": u["center_minute"], "cy": round(math.log2(u["weekend_ratio"]), 4)} for qq, u in ranked[:MAX_POINTS]}


def _anonymous(points: List[Dict[str, float]]) -> List[Dict[str, float]]:
    return sorted(points, key=lambda p: (p["cx"], p["cy"]))


def build_shared(data: Dict[str, Any]) -> Dict[str, Any]:
    """The files for all members that differ from the built ones."""
    rhythm = {k: v for k, v in data["time_rhythm"].items() if k != "users"}
    return {
        "users.json": {qq: {k: u[k] for k in ("nickname", "avatar_data_url") if u.get(k)} for qq, u in data["users"].items()},
        "global_stats.json": {**data["global_stats"], "avg_message_length": mean_message_length(data["user_messaging_style"])},
        "media_stats.json": {k: v for k, v in data["media_stats"].items() if k != "by_user"},
        "time_rhythm.json": {**rhythm, "points": _anonymous(list(rhythm_points(data["time_rhythm"]).values()))},
    }


def build_reports(data: Dict[str, Any]) -> Dict[str, Any]:
    """The private part of every member's report."""
    users, styles, rhythms = data["users"], data["user_messaging_style"], data["time_rhythm"]["users"]
    points = rhythm_points(data["time_rhythm"])
    with_grid = [u for u in rhythms.values() if u.get("heatmap")]
    group = {
        "message_count": _numbers(list(users.values()), "message_count"),
        "style": {key: _numbers(list(styles.values()), key) for key in COMPARED_STYLE},
        "rhythm": {key: _numbers(with_grid, key) for key in COMPARED_RHYTHM},
        "reactions": sorted(data["user_reactions"].get(qq, {}).get("received", 0) for qq in users),
    }

    def own(name: str, qq: str) -> Any:
        return data[name].get(qq)

    return {qq: {
        "qq": qq,
        "stats": {k: v for k, v in user.items() if k not in ("nickname", "avatar_data_url")},
        "persona": own("user_persona", qq),
        "style": own("user_messaging_style", qq),
        "active_days": (own("user_activity_metrics", qq) or {}).get("active_days"),
        "longest_streak": own("user_checkin_streak_days", qq),
        "words": own("wordcloud_user_yearly", qq) or [],
        "media": data["media_stats"]["by_user"].get(qq),
        "rhythm": rhythms.get(qq),
        "reactions": own("user_reactions", qq),
        "summary": own("user_annual_summaries", qq),
        "illustrations": own("illustrations", qq) or {},
        "group": {**group, "points": _anonymous([p for other, p in points.items() if other != qq])},
    } for qq, user in users.items()}


def _write(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def clear_old_public(shared: Dict[str, Any]) -> None:
    """Earlier versions published here, and a build would deploy it for everybody to load."""
    for path in [OLD_PUBLIC / name for name in shared] + list((OLD_PUBLIC / "months").glob("*.webp")):
        if path.exists():
            path.unlink()
            print(f"[cleanup] Removed {path}")
    for directory in (OLD_PUBLIC / "months", OLD_PUBLIC):
        if directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()
    if OLD_PUBLIC.exists():
        print(f"[warn] {OLD_PUBLIC} is not empty; a build makes everything in it public")


def publish_site(source: Path, site_dir: Path, reports_dir: Path) -> None:
    if source.resolve() in (site_dir.resolve(), OLD_PUBLIC.resolve()):
        raise SystemExit(f"{source} is where data gets published or used to be; build into another one, such as analysis/out_frontend")
    missing = [name for name in REQUIRED if not (source / name).exists()]
    if missing:
        raise SystemExit(f"{source} has no {', '.join(missing)}; run analysis.run_pipeline first")

    names = ["users", "global_stats", "media_stats", "time_rhythm", "user_messaging_style", "user_persona", "user_activity_metrics",
             "user_checkin_streak_days", "user_reactions", "wordcloud_user_yearly", "user_annual_summaries", "illustrations"]
    data = {name: json.loads(path.read_text(encoding="utf-8")) if (path := source / f"{name}.json").exists() else {}
            for name in names}

    shared = build_shared(data)
    for name in SHARED_FILES:
        if (source / name).exists():
            shared[name] = json.loads((source / name).read_text(encoding="utf-8"))
        else:
            print(f"[info] No {name} in {source}")
    reports = build_reports(data)
    drawings = {path.stem: path for path in sorted((source / "illustrations").glob("*")) if path.suffix in PICTURES and path.stem in reports}
    for qq, report in reports.items():
        report["illustrated"] = qq in drawings

    site_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    # Everything in this directory is open to all members, so nothing else may stay there.
    for stale in [p for p in site_dir.glob("*.json*") if p.name not in shared]:
        stale.unlink()
        print(f"[cleanup] Removed {stale}")
    for stale in [p for p in reports_dir.glob("*.json") if p.stem not in reports] + [
            p for p in reports_dir.iterdir() if p.suffix in PICTURES]:
        stale.unlink()
    for name, value in shared.items():
        _write(site_dir / name, value)
    covers = {m["image"] for m in shared.get("months.json", {}).values() if m.get("image")}
    for stale in [p for p in (site_dir / "months").glob("*") if p.name not in covers]:
        stale.unlink()
    for name in sorted(covers):
        (site_dir / "months").mkdir(exist_ok=True)
        shutil.copyfile(source / "months" / name, site_dir / "months" / name)
    for qq, report in reports.items():
        _write(reports_dir / f"{qq}.json", report)
    for qq, path in drawings.items():
        shutil.copyfile(path, reports_dir / f"{qq}{path.suffix}")
    clear_old_public(shared)
    print(f"[done] {len(shared)} files for all members in {site_dir}, {len(reports)} personal reports "
          f"and {len(drawings)} illustrations in {reports_dir}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Split the built data into files for all members and personal reports")
    ap.add_argument("--data", default="analysis/out_frontend", help="Directory with all the built files")
    ap.add_argument("--site", default="server/data/site", help="Where server/app.py reads what all members may load")
    ap.add_argument("--reports", default="server/data/reports", help="Where server/app.py reads the personal reports")
    args = ap.parse_args()
    publish_site(Path(args.data), Path(args.site), Path(args.reports))


if __name__ == "__main__":
    main()

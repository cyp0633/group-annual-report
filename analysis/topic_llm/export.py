#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Write the frontend's topic files from the split, the storylines and what may be shown of them.

    uv run -m analysis.topic_llm.export --dir analysis/out_topic_llm_2026 --out analysis/out_frontend

topics.json        everything the timeline and the search show
home.json          what the landing page shows: the larger conversations as stars, the main
                   storylines as constellations, and the moments of the whole group
replays.json       the original messages that `replay` picked, if it has run

Every member of the group can see all of it. A conversation is only written when `publish` graded it as public, or
toned it down and rewrote it; anything without a grade is left out. The daily totals count all
conversations, since they are bare numbers.

The quotes in user_persona.json are real messages. When that file is in the output directory,
those that are not from a public conversation are taken out of it.

In titles and summaries a group member appears as {{QQ number}}, so the page can put the
avatar and the current nickname there.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from analysis.pipeline.io import ensure_dir
from analysis.topic_llm.publish import FOLDED, HIGHLIGHT_PEOPLE, KEY, OPEN, SHOWN, SOFT, busiest_days

LANE_SIZE = 10  # conversations a storyline needs for a lane in the picture of the year
STARS = 800
CONSTELLATIONS, STARS_EACH = 40, 9  # storylines drawn as constellations, and conversations in each
MOMENTS = 6
TIERS = {KEY: "key", SHOWN: "shown", FOLDED: "folded"}

# With the space the model likes to put between a code and Chinese text
MEMBER_CODE = re.compile(r"(?:(?<=[一-鿿]) )?(?<![A-Za-z0-9])(U\d+)(?![A-Za-z0-9])(?: (?=[一-鿿]))?")


def score(inst: Dict[str, Any]) -> float:
    return len(inst["people"]) * math.log2(1 + inst["messages"])


def build_topics(instances: List[Dict[str, Any]], storylines: List[Dict[str, Any]], days: Dict[str, Dict[str, int]],
                 months: Dict[str, Dict[str, Any]], highlight_people: int = HIGHLIGHT_PEOPLE) -> Dict[str, Any]:
    """
    Put the public parts together; storylines lose instances that are not public.

    `months` is what `publish` laid out for each month. Its texts about a storyline go to the
    storyline, for the personal report; the month keeps the order. A moment of the whole group
    counts as one unless its storyline has a lane, which shows it already.
    """
    known = {i["id"]: i for i in instances}
    kept, members_of, in_lane = [], {}, set()
    for s in storylines:
        children = [{**c, "instances": [i for i in c["instances"] if i in known]} for c in s["children"]]
        own = [i for i in s["instances"] if i in known]
        members = [known[i] for i in dict.fromkeys(own + [i for c in children for i in c["instances"]])]
        if not members:
            continue
        members_of[s["id"]] = members
        lane = len(members) >= LANE_SIZE
        if lane:
            in_lane.update(i["id"] for i in members)
        started = Counter(i["starter"] for i in members if i["starter"])
        talked: Counter = Counter()
        for inst in members:
            talked.update(dict(inst["people"]))
        kept.append({**s, "instances": own, "children": [c for c in children if c["instances"]],
                     "start": min(i["day"] for i in members), "end": max(i["day"] for i in members),
                     "count": len(members), "lane": lane, "messages": sum(i["messages"] for i in members),
                     "started": started.most_common(3), "talked": talked.most_common(3)})
    kept.sort(key=lambda s: (-s["count"], s["id"]))

    def line(month: str, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """An entry of the month points at one conversation; the page finds its storyline by that."""
        there = [i for i in members_of.get(item["storyline"], []) if i["day"].startswith(month)] if item["storyline"] else []
        named = [known[i] for i in item["from"] if i in known and (not item["storyline"] or known[i] in there)]
        best = max(named or there, key=score, default=None)
        return best and {"id": best["id"], "tier": TIERS[item["tier"]], "title": item["title"], "summary": item["summary"]}

    for s in kept:
        s["months"] = [{"month": month, "title": i["title"], "summary": i["summary"]}
                       for month, m in months.items() for i in m["items"] if i["storyline"] == s["id"]]
    return {"range": {"start": min(days), "end": max(days)}, "days": days, "storylines": kept,
            "highlights": [i["id"] for i in sorted(instances, key=lambda i: i["day"])
                           if i["id"] not in in_lane and len(i["people"]) >= highlight_people],
            "months": {month: {"text": m["overview"]["text"],
                               "items": [row for row in (line(month, i) for i in m["items"]) if row]} for month, m in months.items()},
            "instances": sorted(instances, key=lambda i: i["start"])}


def build_home(topics: Dict[str, Any]) -> Dict[str, Any]:
    highlights = set(topics["highlights"])
    known = {i["id"]: i for i in topics["instances"]}
    main, line_of = topics["storylines"][:CONSTELLATIONS], {}
    for s in main:
        members = {i for part in [s, *s["children"]] for i in part["instances"]}
        for ident in sorted(members, key=lambda i: (-known[i]["messages"], i))[:STARS_EACH]:
            line_of.setdefault(ident, s["id"])
    stars = sorted(topics["instances"], reverse=True,
                   key=lambda i: (i["id"] in highlights or i["id"] in line_of, i["messages"]))[:STARS]
    best_of_day: Dict[str, Dict[str, Any]] = {}  # New Year's Eve alone would take several places
    for inst in sorted((known[i] for i in highlights), key=score, reverse=True):
        best_of_day.setdefault(inst["day"], inst)
    moments = list(best_of_day.values())[:MOMENTS]
    fields = ("id", "title", "summary", "day", "people")
    return {
        "stars": [{**{k: i[k] for k in ("id", "title", "summary", "day", "category", "messages")},
                   "highlight": i["id"] in highlights, "storyline": line_of.get(i["id"])} for i in stars],
        "constellations": [{k: s[k] for k in ("id", "title")} for s in main],
        "moments": [{k: i[k] for k in fields} for i in sorted(moments, key=lambda i: i["day"])]}


def write_topics(out: str, topics: Dict[str, Any]) -> None:
    ensure_dir(out)
    for name, data in {"topics.json": topics, "home.json": build_home(topics)}.items():
        path = Path(out) / name
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"    {path}: {path.stat().st_size / 1024:,.0f} KB")


def write_replays(out: str, replays: Dict[str, Any]) -> None:
    path = Path(out) / "replays.json"
    path.write_text(json.dumps(replays, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"    {path}: {len(replays)} conversations, {path.stat().st_size / 1024:,.0f} KB")


def keep_public_quotes(path: Path, public: set) -> None:
    """Remove the quoted messages that are not in `public`, a set of seqs."""
    personas = json.loads(path.read_text(encoding="utf-8"))
    before = after = 0
    for persona in personas.values():
        quotes = persona.get("top_quoted_messages") or []
        persona["top_quoted_messages"] = [q for q in quotes if q.get("seq") in public]
        before, after = before + len(quotes), after + len(persona["top_quoted_messages"])
    path.write_text(json.dumps(personas, ensure_ascii=False), encoding="utf-8")
    print(f"    {path}: kept {after} of {before} quotes")


def main() -> None:
    ap = argparse.ArgumentParser(description="Write the frontend's topic files")
    ap.add_argument("--dir", required=True, help="Directory with instances.json, chunks.json and speakers.json")
    ap.add_argument("--published", default="published.json", help="Name of the published file in it")
    ap.add_argument("--replays", default="replays.json", help="Name of the picked messages in it; optional")
    ap.add_argument("--out", required=True, help="Directory with the built data, as given to run_pipeline")
    ap.add_argument("--highlight-people", type=int, default=HIGHLIGHT_PEOPLE,
                    help="Members a conversation needs to count as a moment of the whole group")
    args = ap.parse_args()

    src = Path(args.dir)

    def read(name: str) -> Any:
        return json.loads((src / name).read_text(encoding="utf-8"))

    qq = {code: who["qq"] for code, who in read("speakers.json").items()}
    published = read(args.published)
    chunks, split = read("chunks.json"), read("instances.json")
    day_of = {m["seq"]: str(m["time"])[:10] for c in chunks["chunks"] for m in c["messages"]}

    def with_members(text: str) -> str:
        return MEMBER_CODE.sub(lambda m: f"{{{{{qq[m[1]]}}}}}" if m[1] in qq else m[0], text)

    def member(code: Optional[str]) -> Optional[int]:
        return qq.get(code) if code else None

    days: Dict[str, Counter] = defaultdict(Counter)
    instances = []
    for inst, day in zip(split, busiest_days(chunks, split)):
        for s in inst["messages"]:
            if s in day_of:
                days[day_of[s]][inst["category"]] += 1
        grade = published["levels"].get(inst["id"], {})
        if grade.get("level") == OPEN:
            text = inst
        elif grade.get("level") == SOFT and grade.get("title") and grade.get("summary"):
            text = grade
        else:
            continue
        instances.append({
            "id": inst["id"], "title": with_members(text["title"]), "summary": with_members(text["summary"]),
            "start": inst["start"], "end": inst["end"],
            "day": day,
            "category": inst["category"], "messages": len(inst["messages"]), "starter": member(inst["starter"]),
            "people": [[qq[code], n] for code, n in sorted(inst["speakers"].items(), key=lambda x: -x[1]) if code in qq]})

    storylines = []
    for s in published["storylines"]:
        if s["home"]:
            storylines.append({
                "id": s["id"], "kind": s["kind"], "category": s["category"],
                "about": [qq[code] for code in s["about"] if code in qq],
                "title": with_members(s["home"]["title"]), "summary": with_members(s["home"]["summary"]),
                "instances": s["home"]["instances"],
                "children": [{"title": with_members(c["title"]), "summary": with_members(c["summary"]),
                              "instances": c["instances"]} for c in s["home"]["children"]]})

    def named(item: Dict[str, Any]) -> Dict[str, Any]:
        return {"storyline": item["id"], "tier": item["tier"], "from": item["from"], "title": with_members(item["title"]), "summary": with_members(item["summary"])}

    months = {month: {"overview": {"text": with_members(m["overview"]["text"])}, "items": [named(i) for i in m["items"]]}
              for month, m in published["months"].items()}
    topics = build_topics(instances, storylines, {d: dict(days[d]) for d in sorted(days)}, months, args.highlight_people)
    write_topics(args.out, topics)
    if (src / args.replays).exists():
        # A conversation that was toned down keeps its rewritten text only
        public = {i for i, grade in published["levels"].items() if grade.get("level") == OPEN}
        write_replays(args.out, {i: lines for i, lines in read(args.replays).items() if i in public})
    else:
        (Path(args.out) / "replays.json").unlink(missing_ok=True)  # of an earlier export
        print(f"[info] No {args.replays} in {src}: the timeline shows no original messages")
    persona = Path(args.out) / "user_persona.json"
    if persona.exists():
        # A seq can be used twice; both messages have to be public then.
        hidden = {s for i in split if published["levels"].get(i["id"], {}).get("level") != OPEN for s in i["messages"]}
        keep_public_quotes(persona, {s for i in split for s in i["messages"]} - hidden)
    print(f"[done] {len(topics['storylines'])} storylines, {len(topics['instances'])} conversations, "
          f"{len(topics['highlights'])} highlights, {len(topics['months'])} months")


if __name__ == "__main__":
    main()

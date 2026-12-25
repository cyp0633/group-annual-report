#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
From the conversations of the year (instances.json from split) to everything the pages show
of them: what may be shown, the storylines with their texts, and the months of the timeline.

    uv run -m analysis.topic_llm.arrange --dir analysis/out_topic_llm_2026 --tag _v5

  level    what each instance may show (publish.LEVELS). It comes first, so that nothing
           private is in the requests of the steps after it
  soften   rewrites the instances that may be shown with a detail changed
  sort     one request per person with all instances of their year, and one per category for
           those that are nobody's own: every single instance gets a place, in a storyline or
           in none. Asked RUNS times. A storyline stays if ENOUGH of the answers have it,
           which costs little with a cheap model and is steadier than one good answer
  join     which trips, activities and events of several people are the same one
  part     which storylines are only a part of another one
  fill     whether the instances without a storyline from the days of a shared activity belong
           to it. Read on their own, among one person's instances, they are just a meal or a photo
  write    one request per storyline: divides it into sub-storylines and writes all its texts
  month    lays out the months of the timeline (see publish)

`sort`, `join`, `part` and `fill` decide by counting votes, see agree(), joined() and so on.
Each step has its own model (MODELS); change one with --use, e.g. --use write=mistral-5-flash.
With --until the run stops after that step, e.g. to look at the levels first.

Every answer is saved in arranged<tag>/<step>/, so a second run only sends what changed.
Output: storylines<tag>.json and published<tag>.json, for verdict, replay and export. Titles and
summaries are sent to the providers of the models, with aliases for the speakers.
"""

from __future__ import annotations

import argparse
import copy
import datetime
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from analysis.pipeline.io import write_json
from analysis.topic_eval.run import DEFAULT_CONFIG, load_keys, load_models, missing_keys
from analysis.topic_eval.schema import INTEGER, TEXT, one_of, record, rows
from analysis.topic_eval.threads import OTHER_CATEGORY
from analysis.topic_llm.publish import OPEN, SOFT, TONE, Publisher, busiest_days, published
from analysis.topic_llm.storylines import (
    DATA_NOTE, DEFINITION, INSTANCE_FORMAT, KINDS, MIN_INSTANCES, ONE_PER_PERSON, SHARED_NOTE, STORY_CATEGORIES, STYLE,
    Problems, all_ids, dicts, finish, style_problems, text, usage_text)

# The model of each step. Chosen on 2026-12-24 by comparing answers, see README.md.
CHEAP = "deepseek-v4.1-flash-low"
MODELS = {"level": "mistral-5-flash-low", "soften": "mistral-5-flash", "sort": CHEAP, "join": CHEAP, "part": CHEAP,
          "fill": CHEAP, "write": CHEAP, "month": "mistral-5-flash"}
RUNS, ENOUGH = 3, 2
ALIKE = 0.25  # how much two storylines of different answers share if they are the same one
FILL_BATCH = 200
MIN_TO_DIVIDE = 8  # smaller storylines have no sub-storylines
SUMMARY_LENGTH, CHILD_LENGTH = 120, 45  # characters of the texts of a storyline and of its sub-storylines
NONE, ALONE, YES, NO = "无", "独立", "属于", "不属于"

PERSON_KINDS = {k: v for k, v in KINDS.items() if k != "事件"}
CATEGORY_KINDS = {k: KINDS[k] for k in ("事件", "活动")}
SHARED_KINDS = ("旅行出差", "活动", "事件")


def kinds_note(kinds: Dict[str, str]) -> str:
    return "主线分这几种：\n" + "\n".join(f"- {k}：{v}" for k, v in kinds.items())


# ---------------------------------------------------------------- the prompts

CHILDREN_NOTE = f"""\
children：一条主线有 10 个以上片段，并且能清楚地分成几块时，分出 2 到 8 条子线，每条至少 {MIN_INSTANCES} 个片段。按内容或阶段分，不要按月份分，标题不要重复主线的标题。大多数片段都要进子线，剩下的不超过四分之一。分不清楚就写 []。
   一条子线的片段超过主线的三分之一，又不止说一件事，就再分细。"""

PIECES_NOTE = f"""\
pieces：从第一个片段到最后一个，按输入的顺序逐个写它归哪里，一个都不能漏。in 写子线的编号；主线没有子线，或者放不进任何子线，就写主线的编号；不属于任何主线就写"{NONE}"。
   - 片段归它主要在说的事。只是顺带提到，或者只是那件事的原因、背景，不算。
   - 玩笑说的是某条主线里的事，就归进那条主线。
   - 一段持续的经历里，零碎的日常也是它的一部分，归进去。
   - 和哪条主线都没有关系的闲聊写"{NONE}"，不要为了归类硬凑。"""

SORT_FORMAT = f"""\
只输出 JSON，格式如下，主线编号是 S1、S2，子线编号是 S1.1、S1.2：
{{"storylines": [{{"id": "S1", "kind": "工作求职", "title": "标题", "summary": "两三句摘要", "category": "工作求职", "children": [{{"id": "S1.1", "title": "子线标题", "summary": "一句摘要"}}]}}], "pieces": [{{"n": 3, "in": "S1.1"}}, {{"n": 8, "in": "{NONE}"}}]}}"""

PERSON_PROMPT = f"""\
你负责把一个 QQ 群里一位群友全年的聊天片段整理成"主线"，并写出标题和摘要。这些文字直接放在年度回顾的首页，全群都能看到。

输入是和这位群友有关的全部片段，按时间排列，每个片段是一次讨论。每行一个：
{INSTANCE_FORMAT}
{DATA_NOTE}
主角写"无"的片段没有标明是谁的事，因为是这位群友发起的才放进来，要看内容判断。

{DEFINITION}

{kinds_note(PERSON_KINDS)}

先通读全部片段，再写：
1. storylines：这位群友自己的主线。
   - {"、".join(ONE_PER_PERSON)}每种最多一条，先定下这几条。在它们范围里的事都放进去，用子线来分，不要拆成别的主线。只有在外过夜的出行例外，为了工作或学业去的也按"旅行出差"单独写。
   - 别的种类写这几条装不下的事。每条至少有 {MIN_INSTANCES} 个片段，分布在不同的日子。三四个片段的小事，后一次接着前一次往下发展，就是这位群友的一段经历，也要立一条；只是隔一阵又提起同一个话题、同一个人或同一样东西，不算。
   - 动笔前把放不进任何主线的片段再看一遍：其中有几个是同一件事一步步往下发展的，就给它们立一条。
   - 只写这位群友真的经历过的事。摘要可能写错，要和前后的片段对得上：那几天人在哪里、在做什么。别人的事、说笑和没有成行的打算，不能写成这位群友做过的事。
   - category 从这些里选一个：{"、".join(STORY_CATEGORIES)}。
2. {CHILDREN_NOTE}
3. {PIECES_NOTE}

标题和摘要（包括子线的），人名和外号照输入里的写，不要换成身份或关系：
{TONE}
- 上面说的"整段"，指一条主线的标题、摘要和它的全部子线。
- 这些只管文字怎么写。文字里没有提到的片段，照样归进它的主线。

{STYLE}

{SORT_FORMAT}"""

CATEGORY_PROMPT = f"""\
你负责从一个 QQ 群全年同一类的聊天片段里整理出"主线"。

输入是这一类里没有标明主角的全部片段，按时间排列，每个片段是一次讨论。每行一个：
{INSTANCE_FORMAT}
{DATA_NOTE}

{DEFINITION}

这里只找两种主线，某一位群友自己的事在别处整理，遇到了写"{NONE}"：
{kinds_note(CATEGORY_KINDS)}

先通读全部片段，再写：
1. storylines：每条至少有 {MIN_INSTANCES} 个片段，分布在不同的日子。符合的都要写，没有就写 []。category 从这些里选一个：{"、".join(STORY_CATEGORIES)}。
2. {CHILDREN_NOTE}
3. {PIECES_NOTE}

{STYLE}

{SORT_FORMAT}"""

JOIN_PROMPT = f"""\
一个 QQ 群全年的"主线"是按人、按类别分头找出来的。同一次多人活动、同一次出行，可能在几个人名下各出现一次；同一件新闻也可能出现几次。你负责找出哪些候选说的是同一件事。

每条候选先写一行：编号 | 种类 | 标题 | 主角 | 时间范围 | 说明，然后是它的片段，每行一个：
{INSTANCE_FORMAT}
{DATA_NOTE}

{SHARED_NOTE}

怎么判断：
- 时间和地点都对得上，参加的人碰得到一起，才是同一次活动。只是题材相同，或者是两次不同的出行，不要合并。
- 为了同一次聚会，各人从不同的地方出发、分头走不同的路线，仍然是同一次活动。
- 一个人自己的出行，只是中途见了一次群友，不要并进别人的主线。

groups：每一组写它的候选编号，至少两个，title 写这件事的名字。不需要合并的不用写，没有就写 []。
只输出 JSON，格式如下：
{{"groups": [{{"members": ["C3", "C8"], "title": "标题", "why": "为什么是同一件事，一句话"}}]}}"""

PART_PROMPT = f"""\
一个 QQ 群全年的"主线"是分头找出来的，有的主线其实只是另一条的一小段。你负责逐条判断。

每行一条主线：编号 | 种类 | 标题 | 主角 | 时间范围 | 片段数 | 说明
{DATA_NOTE}

逐条想：把它单独放在年度回顾里，和别的主线会不会重复。
- 它发生的原因就在另一条里，是为了办成那件事才有的一步，办完就结束：属于那一条。比如专程跑一趟，只为了那件事。
- 同一个人已经有一条总的，它只是其中一样，时间和内容都包在里面：属于那一条。
- 两条说的是同一件事、同一群人：片段少的属于片段多的。
- 自己有一段完整的经过，单独讲也说得清的，写"{ALONE}"。工作或学业期间的出差、旅行，有自己一路的见闻，就是这一种。
- 只是发生在同一段时间、同一个地方，和那条的来龙去脉没有关系的，写"{ALONE}"。
- 主角是两位不同的群友，各做各的，哪怕做的是同一样事，也写"{ALONE}"；专程去参加对方的大事，才属于对方那一条。
拿不准就写"{ALONE}"。

parts：从第一条到最后一条，按顺序逐条写，一条都不能漏。in 写它属于的那条的编号，或者"{ALONE}"。why 不超过 20 个字，"{ALONE}"的写空字符串。
只输出 JSON，格式如下：
{{"parts": [{{"id": "C1", "in": "{ALONE}", "why": ""}}, {{"id": "C2", "in": "C1", "why": "原因"}}]}}"""

FILL_PROMPT = f"""\
一个 QQ 群的几位群友一起参加了一次活动，它的主线已经整理好了，但漏掉了一些片段。你负责逐个判断剩下的片段是不是这次活动的一部分。

输入有两部分：
- 【活动】标题、说明，和已经在里面的片段。
- 【待判断】活动前后几天里没有归属的片段，按时间排列。
每个片段一行：{INSTANCE_FORMAT}
{DATA_NOTE}

先从【活动】里弄清楚：每一天进行到哪一步，有谁参加，各自人在哪里。然后逐个判断：
- 约人、订票、筹备，路上，当天的吃住和见闻，返程和事后的回味，都是活动的一部分。玩笑说的是这次活动里的事，也算。
- 有的片段单看只是一顿饭、一张照片。对照日期、发的人和内容：活动正在进行，发的人就在其中，说的又是那里的事，就算。
- 没有参加的人自己的日常不算；参加的人聊别的话题也不算。只是日期相同，看不出和活动有关，也不算。

pieces：从【待判断】的第一个片段到最后一个，按顺序逐个写，一个都不能漏。in 写"{YES}"或"{NO}"。
只输出 JSON，格式如下：
{{"pieces": [{{"n": 3, "in": "{YES}"}}, {{"n": 8, "in": "{NO}"}}]}}"""

WRITE_PROMPT = f"""\
你为一个 QQ 群的年度回顾写一条"主线"：先把它的片段分成几条子线，再写标题和摘要。首页全群都能看到。

输入是这条主线的种类、暂定的标题、主角和全部片段，按时间排列。每行一个片段：{INSTANCE_FORMAT}
{DATA_NOTE}

先通读全部片段，弄清楚事情怎么一步步走过来，再写：
1. children：把片段分成几段有先后、各说一件事的子线，读标题就知道每一段发生了什么。
   - 片段不到 {MIN_TO_DIVIDE} 个，或者从头到尾就是一件事，不用分，写 []。
   - 每条至少 {MIN_INSTANCES} 个片段。一条里超过全部片段的一半，或者装进了好几件不相干的事，就再分细一些。
   - pieces 写它的片段编号。每个片段都放进最合适的一条，不能漏；真的和哪条都不沾边的才不写。分好以后数一数，装得太多的那条再拆开。
2. title、summary：整条主线的标题和摘要。摘要写两三句，不超过 {SUMMARY_LENGTH} 个字，说清从哪里开始、中间最大的转折、现在到了哪一步。
3. 子线的 title 不重复主角的名字；summary 写一句，不超过 {CHILD_LENGTH} 个字，只讲其中一两件事，讲得让没看过聊天的人也明白有意思在哪里。

摘要不是目录：读者点开就能看到每个片段，所以没写到的事不会丢。一句话里串起三件以上的事，读的人一件也记不住。

{TONE}

{STYLE}

只输出 JSON，格式如下：
{{"children": [{{"title": "子线标题", "summary": "一句话", "pieces": [3, 8, 15]}}], "title": "标题", "summary": "两三句"}}"""


def sort_schema(kinds: Iterable[str]) -> Dict[str, Any]:
    child = record({"id": TEXT, "title": TEXT, "summary": TEXT})
    return record({"storylines": rows(record({"id": TEXT, "kind": one_of(kinds), "title": TEXT, "summary": TEXT,
                                              "category": one_of(STORY_CATEGORIES), "children": rows(child)})),
                   "pieces": rows(record({"n": INTEGER, "in": TEXT}))})


JOIN_SCHEMA = record({"groups": rows(record({"members": rows(TEXT), "title": TEXT, "why": TEXT}))})
PART_SCHEMA = record({"parts": rows(record({"id": TEXT, "in": TEXT, "why": TEXT}))})
FILL_SCHEMA = record({"pieces": rows(record({"n": INTEGER, "in": one_of((YES, NO))}))})
WRITE_SCHEMA = record({"children": rows(record({"title": TEXT, "summary": TEXT, "pieces": rows(INTEGER)})), "title": TEXT, "summary": TEXT})


# ---------------------------------------------------------------- counting votes
#
# A storyline here is a dict with kind, title, summary, category, about and "votes":
# {instance number: how many answers put it there}. Its instances are the keys. "group" is the heap
# it came from.

Story = Dict[str, Any]


def members_of(s: Story) -> Set[int]:
    return set(s["votes"])


def agree(answers: List[List[Story]], enough: int) -> List[Story]:
    """
    One set of storylines from several answers to the same request.

    Storylines of different answers are the same one if they share ALIKE of their instances, or if
    they are the one job, study, life abroad or health storyline of the person. One that `enough`
    answers have stays, with every instance that any of them put there: going by the user's
    judgement, those with a single vote fit nearly as well as the others. An instance goes to the
    storyline where most answers have it. Title and summary come from the answer closest to the result.
    """
    groups: List[Dict[int, List[Story]]] = []  # {answer: its storylines}
    for a, stories in enumerate(answers):
        for s in sorted(stories, key=lambda s: -len(s["votes"])):
            ids = members_of(s)

            def likeness(group: Dict[int, List[Story]]) -> float:
                shared = max(len(ids & other) / len(ids | other)
                             for other in (set().union(*map(members_of, there)) for there in group.values()))
                kinds = {t["kind"] for there in group.values() for t in there}
                return shared + (s["kind"] in ONE_PER_PERSON and kinds == {s["kind"]})

            best = max(groups, key=likeness, default=None)
            if best is not None and likeness(best) >= ALIKE:
                best.setdefault(a, []).append(s)
            else:
                groups.append({a: [s]})

    votes = [Counter(n for there in group.values() for n in set().union(*map(members_of, there))) for group in groups]
    place: Dict[int, Tuple[int, int]] = {}  # instance -> (votes, group)
    for g, counts in enumerate(votes):
        for n, count in counts.items():
            if count > place.get(n, (0, 0))[0]:
                place[n] = (count, g)
    out = []
    for g, group in enumerate(groups):
        here = {n: count for n, (count, there) in place.items() if there == g}
        if len(group) >= enough and len(here) >= MIN_INSTANCES:
            closest = max((s for there in group.values() for s in there),
                          key=lambda s: len(members_of(s) & set(here)) / len(members_of(s) | set(here)))
            out.append({**closest, "votes": here})
    return out


def joined(stories: List[Story], shared: Dict[str, Story], answers: List[Dict[str, Any]], enough: int) -> List[Story]:
    """Join the candidates that at least `enough` answers put in one group. A joined one has `joined`: its former titles."""
    together: Counter = Counter()
    names: List[Tuple[Set[str], str]] = []
    for answer in answers:
        for group in dicts(answer.get("groups")):
            labels = [c for c in dict.fromkeys(map(str, group.get("members") or [])) if c in shared]
            names.append((set(labels), text(group, "title")))
            together.update(frozenset((x, y)) for i, x in enumerate(labels) for y in labels[i + 1:])
    root = {c: c for c in shared}

    def top(c: str) -> str:
        while root[c] != c:
            c = root[c]
        return c

    for pair, count in together.items():
        if count >= enough:
            x, y = pair
            root[top(x)] = top(y)
    sets: Dict[str, List[str]] = {}
    for c in shared:
        sets.setdefault(top(c), []).append(c)

    out, gone = [], set()
    for labels in sets.values():
        if len(labels) < 2:
            continue
        there = [shared[c] for c in labels]
        gone |= {id(s) for s in there}
        largest = max(there, key=lambda s: len(s["votes"]))
        about = sorted({alias for s in there for alias in s["about"]})
        votes: Counter = Counter()
        for s in there:
            votes.update(s["votes"])
        out.append({**largest, "title": max(names, key=lambda n: (n[0] == set(labels), len(n[0] & set(labels))))[1],
                    "kind": "事件" if all(s["kind"] == "事件" for s in there) else "活动" if len(about) != 1 else largest["kind"],
                    "about": about if len(about) == 1 else [], "votes": dict(votes), "joined": [s["title"] for s in there]})
    return [s for s in stories if id(s) not in gone] + out


# ---------------------------------------------------------------- the steps

class Arranger(Publisher):
    def __init__(self, models: Dict[str, Dict[str, Any]], keys: Dict[str, str], instances: List[Dict[str, Any]], out: Path, workers: int):
        super().__init__(next(iter(models.values())), "", instances, out, workers)
        self.models, self.keys = models, keys
        self.used: Dict[str, List[Dict[str, Any]]] = {}
        self.softened: Dict[int, Dict[str, Any]] = {}
        self.open: Set[int] = set()

    def ask_all(self, step: str, *args: Any, **kwargs: Any) -> List[Dict[str, Any]]:
        """As usual, with the model of the step."""
        self.model = self.models[step]
        self.key = self.keys.get(self.model["provider"], "none")
        before = len(self.calls)
        answers = super().ask_all(step, *args, **kwargs)
        self.used.setdefault(step, []).extend(self.calls[before:])
        return answers

    def grade(self) -> Dict[int, Tuple[str, str]]:
        """The level of every instance. After it `open` has what the home page may show."""
        levels = self.levels(list(range(1, len(self.instances) + 1)))
        self.softened = self.soften(levels)
        self.open = {n for n, (level, _) in levels.items() if level == OPEN or level == SOFT and n in self.softened}
        return levels

    def text_of(self, ids: Iterable[int]) -> str:
        return self.shown_lines(sorted(ids), self.softened)

    def head(self, label: str, s: Story, *more: str) -> str:
        return " | ".join([label, s["kind"], s["title"], ",".join(s["about"]) or "无", self.span(sorted(s["votes"])), *more, s["summary"]])

    def heaps(self) -> List[Tuple[str, List[int]]]:
        """
        (person or category, instances), the largest first. An instance that is nobody's own is with
        its category and also with whoever started it, as split does not always say whose matter it is.
        """
        people: Dict[str, List[int]] = {}
        category: Dict[str, List[int]] = {}
        for n in sorted(self.open):
            inst = self.instances[n - 1]
            for alias in inst.get("about") or [inst.get("starter")]:
                if alias:
                    people.setdefault(alias, []).append(n)
            if not inst.get("about"):
                category.setdefault(inst.get("category", OTHER_CATEGORY), []).append(n)
        return [(name, ids) for heap in (people, category) for name, ids in sorted(heap.items(), key=lambda x: -len(x[1]))
                if len(ids) >= MIN_INSTANCES]

    def sort(self) -> List[Story]:
        heaps = self.heaps()

        def asked(name: str, ids: List[int]) -> str:
            what = f"和 {name} 有关的" if name.startswith("U") else f"「{name}」类的"
            return f"以下是{what} {len(ids)} 个片段：\n\n{self.text_of(ids)}"

        def problems(ids: List[int]) -> Problems:
            def check(answer: Dict[str, Any]) -> Tuple[List[str], List[str]]:
                missing = sorted(set(ids) - {p.get("n") for p in dicts(answer.get("pieces"))})
                # The odd one that is missing counts as in no storyline; the other answers have it
                return ([f"pieces 漏了 {len(missing)} 个片段：" + "、".join(map(str, missing[:60]))] if len(missing) > 0.1 * len(ids) else []), []
            return check

        found: Dict[str, List[List[Story]]] = {name: [] for name, _ in heaps}
        # People and categories have their own prompt, so each is one call of ask_all
        for personal, prompt, kinds in ((True, PERSON_PROMPT, PERSON_KINDS), (False, CATEGORY_PROMPT, CATEGORY_KINDS)):
            jobs = [(name, ids, k) for name, ids in heaps if name.startswith("U") == personal for k in range(1, RUNS + 1)]
            answers = self.ask_all("sort", prompt, [(f"{name}_{k}", asked(name, ids)) for name, ids, k in jobs], sort_schema(kinds),
                                   [problems(ids) for _, ids, _ in jobs])
            for (name, ids, _), answer in zip(jobs, answers):
                found[name].append(self.read_sort(answer, set(ids), name if personal else None))
        return [{**s, "group": name} for name, _ in heaps for s in agree(found[name], ENOUGH)]

    def read_sort(self, answer: Dict[str, Any], allowed: Set[int], person: Optional[str]) -> List[Story]:
        place: Dict[int, str] = {}
        for p in dicts(answer.get("pieces")):
            if p.get("n") in allowed:
                place.setdefault(p["n"], str(p.get("in")))
        out = []
        for s in dicts(answer.get("storylines")):
            labels = {str(s.get("id")), *(str(c.get("id")) for c in dicts(s.get("children")))}
            ids = [n for n, label in place.items() if label in labels]
            if self.is_long(ids):
                out.append({**{k: text(s, k) for k in ("kind", "title", "summary", "category")},
                            "about": [person] if person and s.get("kind") != "活动" else [], "votes": dict.fromkeys(ids, 1)})
        return out

    def join(self, stories: List[Story]) -> List[Story]:
        shared = {f"C{i}": s for i, s in enumerate((s for s in stories if s["kind"] in SHARED_KINDS), 1)}
        if len(shared) < 2:
            return stories
        asked = "\n\n".join(f"{self.head(label, s)}\n{self.text_of(s['votes'])}" for label, s in shared.items())
        answers = self.ask_all("join", JOIN_PROMPT, [(str(k), asked) for k in range(1, RUNS + 1)], JOIN_SCHEMA)
        return joined(stories, shared, answers, ENOUGH)

    def settle(self, stories: List[Story]) -> List[Story]:
        """One storyline for each instance: a joined activity first, then the person who said most in it."""
        claims: Dict[int, List[int]] = {}
        for i, s in enumerate(stories):
            for n in s["votes"]:
                claims.setdefault(n, []).append(i)
        for n, who in claims.items():
            inst = self.instances[n - 1]

            def rank(i: int) -> Tuple[bool, bool, int]:
                about = stories[i]["about"]
                return "joined" in stories[i], not about and not inst.get("about"), inst["speakers"].get(about[0], 0) if about else 0

            best = max(who, key=rank)
            for i in who:
                if i != best:
                    del stories[i]["votes"][n]
        return [s for s in stories if self.is_long(list(s["votes"]))]

    def part(self, stories: List[Story]) -> List[Story]:
        """Put the storylines that are only a part of another one into it."""
        def order(s: Story) -> Tuple[bool, int, int]:
            return not s["about"], int(s["about"][0][1:]) if s["about"] else 0, -len(s["votes"])

        by_label = {f"C{i}": s for i, s in enumerate(sorted(stories, key=order), 1)}
        asked = "\n".join(self.head(label, s, str(len(s["votes"]))) for label, s in by_label.items())

        def problems(answer: Dict[str, Any]) -> Tuple[List[str], List[str]]:
            missing = [c for c in by_label if c not in {p.get("id") for p in dicts(answer.get("parts"))}]
            return [], ["parts 里缺少：" + "、".join(missing[:60])] if missing else []

        answers = self.ask_all("part", PART_PROMPT, [(str(k), asked) for k in range(1, RUNS + 1)], PART_SCHEMA, [problems] * RUNS)
        votes = Counter((p.get("id"), p.get("in")) for answer in answers for p in dicts(answer.get("parts")))
        whole = {c: host for (c, host), count in votes.items() if count >= ENOUGH and c in by_label and host in by_label and c != host}
        for c in whole:
            host, seen = whole[c], {c}
            while host in whole and host not in seen:  # a part of a part
                seen.add(host)
                host = whole[host]
            if host in whole:
                continue  # they are a part of each other
            by_label[host]["votes"] |= by_label[c]["votes"]
            by_label[host].setdefault("parts", []).append(by_label[c]["title"])
            by_label[c]["votes"] = {}
        return [s for s in stories if s["votes"]]

    def fill(self, stories: List[Story]) -> None:
        """Add what the shared activities lack. All answers have to agree, as most of what is asked about is chat of the same days."""
        def day(n: int) -> datetime.date:
            return datetime.date.fromisoformat(self.instances[n - 1]["start"][:10])

        free = sorted(self.open - {n for s in stories for n in s["votes"]})
        jobs = []
        for i, s in enumerate(stories):
            if "joined" not in s or s["kind"] == "事件":
                continue
            near = {day(n) + datetime.timedelta(days=d) for n in s["votes"] for d in (-1, 0, 1)}
            asked = [n for n in free if day(n) in near]
            head = f"【活动】{s['title']} | {s['summary']}\n{self.text_of(s['votes'])}\n\n"
            for b in range(0, len(asked), FILL_BATCH):
                batch = asked[b:b + FILL_BATCH]
                jobs += [(i, batch, f"{min(s['votes']):05d}-{b // FILL_BATCH}_{k}", f"{head}【待判断】{len(batch)} 个\n{self.text_of(batch)}")
                         for k in range(1, RUNS + 1)]
        answers = self.ask_all("fill", FILL_PROMPT, [(name, asked) for _, _, name, asked in jobs], FILL_SCHEMA)
        votes: Counter = Counter()
        for (i, batch, _, _), answer in zip(jobs, answers):
            votes.update((n, i) for n in {p.get("n") for p in dicts(answer.get("pieces")) if p.get("in") == YES} & set(batch))
        taken: Set[int] = set()
        for (n, i), count in votes.items():
            if count == RUNS and n not in taken:
                taken.add(n)
                stories[i]["votes"][n] = count

    def write_texts(self, stories: List[Story]) -> List[Story]:
        """The final texts and sub-storylines, in the form `finish` and `months` use."""
        def asked(s: Story) -> str:
            return (f"种类：{s['kind']}\n暂定的标题：{s['title']}\n主角：{'、'.join(s['about']) or '几位群友或整件事'}\n\n"
                    f"{len(s['votes'])} 个片段：\n{self.text_of(s['votes'])}")

        stories = sorted(stories, key=lambda s: -len(s["votes"]))
        answers = self.ask_all("write", WRITE_PROMPT, [(f"{min(s['votes']):05d}_{len(s['votes'])}", asked(s)) for s in stories],
                               WRITE_SCHEMA, [self.text_problems(s) for s in stories])
        out = []
        for s, answer in zip(stories, answers):
            children = self.read_children(s, answer)
            out.append({**{k: v for k, v in s.items() if k != "votes"}, "title": text(answer, "title"), "summary": text(answer, "summary"),
                        "children": children, "instances": sorted(members_of(s) - {n for c in children for n in c["instances"]})})
        return out

    @staticmethod
    def read_children(s: Story, answer: Dict[str, Any]) -> List[Dict[str, Any]]:
        left, children = members_of(s), []
        for c in dicts(answer.get("children")):
            ids = {n for n in c.get("pieces") or [] if n in left}
            if len(ids) >= MIN_INSTANCES:
                left -= ids
                children.append({"title": text(c, "title"), "summary": text(c, "summary"), "instances": sorted(ids)})
        return children if len(children) > 1 else []

    def text_problems(self, s: Story) -> Problems:
        def check(answer: Dict[str, Any]) -> Tuple[List[str], List[str]]:
            children = self.read_children(s, answer)
            unusable = [] if text(answer, "title") and text(answer, "summary") else ["缺少 title 或 summary"]
            poor = style_problems([answer, *children])
            long = [text(x, "title") for x, limit in [(answer, SUMMARY_LENGTH), *((c, CHILD_LENGTH) for c in children)]
                    if len(text(x, "summary")) > limit * 1.3]
            if long:
                poor.append(f"这几条的摘要太长（主线不超过 {SUMMARY_LENGTH} 个字，子线不超过 {CHILD_LENGTH} 个字），少写几件事，不要压缩句子：" + "、".join(long))
            left = members_of(s) - {n for c in children for n in c["instances"]}
            if children and len(left) > len(s["votes"]) / 4:
                poor.append(f"{len(s['votes'])} 个片段里有 {len(left)} 个没有进任何子线，请扩大或增加子线，例如编号 " + "、".join(map(str, sorted(left)[:40])))
            return unusable, poor
        return check


STEPS = tuple(MODELS)


def main() -> None:
    ap = argparse.ArgumentParser(description="Grade the conversations of a year, and make the storylines and months out of them")
    ap.add_argument("--dir", type=Path, required=True, help="Output directory of split, with instances.json and chunks.json")
    ap.add_argument("--tag", default="", help="Suffix of the output names, to keep a repeated run apart")
    ap.add_argument("--use", nargs="+", default=[], metavar="STEP=MODEL", help="Another model from models.toml for a step")
    ap.add_argument("--until", choices=STEPS, default=STEPS[-1], help="Stop after this step")
    ap.add_argument("--workers", type=int, default=20, help="Parallel requests")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = ap.parse_args()

    names = dict(MODELS)
    for value in args.use:
        step, _, name = value.partition("=")
        if step not in MODELS or not name:
            raise SystemExit(f"--use {value}: write STEP=MODEL with a step from {', '.join(STEPS)}")
        names[step] = name
    known = load_models(args.config)
    if unknown := set(names.values()) - set(known):
        raise SystemExit(f"Not in {args.config}: {', '.join(sorted(unknown))}")
    models = {step: known[name] for step, name in names.items()}
    keys = load_keys(args.config.with_name("keys.toml"))
    if missing := missing_keys(list(models.values()), keys):
        raise SystemExit(f"No API key for {', '.join(sorted(missing))}")

    instances = json.loads((args.dir / "instances.json").read_text(encoding="utf-8"))
    a = Arranger(models, keys, instances, args.dir / f"arranged{args.tag}", args.workers)
    last = STEPS.index(args.until)

    def on(step: str) -> bool:
        return STEPS.index(step) <= last

    def report(step: str, what: str) -> None:
        print(f"[{step}] {what}; {usage_text(a.used.get(step, []), models[step])}")

    levels = a.grade()  # with soften, which is of no use without the levels and the other way round
    report("level", f"{dict(Counter(level for level, _ in levels.values()))}")
    report("soften", f"{len(a.softened)} rewritten")
    stories: List[Story] = []
    if on("sort"):
        stories = a.sort()
        report("sort", f"{len(stories)} candidates")
    if on("join"):
        stories = a.settle(a.join(stories))
        report("join", f"{len(stories)} storylines, {sum('joined' in s for s in stories)} joined from several")
    if on("part"):
        stories = a.part(stories)
        report("part", f"{len(stories)} storylines")
    if on("fill"):
        before = sum(len(s["votes"]) for s in stories)
        a.fill(stories)
        report("fill", f"{sum(len(s['votes']) for s in stories) - before} instances added")
    if not on("write"):
        return
    # Largest first, as `finish` numbers them
    storylines = [{**s, "id": f"S{i}"} for i, s in enumerate(a.write_texts(stories), 1)]
    report("write", f"{len(storylines)} storylines with {sum(len(all_ids(s)) for s in storylines)} of {len(instances)} instances")
    write_json(str(args.dir / f"storylines{args.tag}.json"), {"storylines": finish(storylines, instances)})
    for s in storylines:
        s.update(home={k: copy.deepcopy(s[k]) for k in ("title", "summary", "instances", "children")})
    months: Dict[str, Any] = {}
    if on("month"):
        days = busiest_days(json.loads((args.dir / "chunks.json").read_text(encoding="utf-8")), instances)
        months = a.months(storylines, levels, a.softened, days)
        report("month", f"{len(months)} months")
    write_json(str(args.dir / f"published{args.tag}.json"), published(instances, levels, a.softened, storylines, months))
    print(f"[done] -> {args.dir}/storylines{args.tag}.json, published{args.tag}.json")


if __name__ == "__main__":
    main()

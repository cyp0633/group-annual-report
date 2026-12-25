#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Two parts of `arrange`: what the pages may show of the conversations, and the months of the
timeline.

  level    every instance gets a level (LEVELS): on the home page, on the home page with a
           detail changed, only for the person it is about, or nowhere
  soften   an instance that is shown with a detail changed gets its own title and summary
  month    lays out each month of the timeline, one request per month: every storyline of the
           month and the instances outside them that are worth a line, each with its text and a
           tier (TIERS), the most important first, with a sentence or two about the whole group
           for the head of the month

The texts are written from the softened instances, so what was taken out cannot come back.
Instances with the two last levels are in no request after `level`, and on no page. An instance
without a usable level counts as private.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Tuple

from analysis.topic_eval.schema import INTEGER, TEXT, one_of, record, rows
from analysis.topic_llm.storylines import (
    DATA_NOTE, INSTANCE_FORMAT, STYLE, Builder, Problems, all_ids, dicts, instance_line, style_problems, text)

LEVEL_BATCH = 50
SOFTEN_BATCH = 40
OVERVIEW_LENGTH, MAIN_LENGTH, LINE_LENGTH = 50, 80, 45  # characters of the texts of a month
# A conversation this many members joined is a moment of the whole group. Counting people and
# not messages keeps long talks between two or three out.
HIGHLIGHT_PEOPLE = 11
LOOSE = (5, 8)  # how many instances outside the storylines a month has
KEY, SHOWN, FOLDED = "重点", "次要", "其余"
TIERS = {KEY: (4, 6), SHOWN: (6, 10), FOLDED: (0, 1000)}  # and how many entries each tier has
OPEN, SOFT, OWN, NEVER = "公开", "淡化", "仅本人", "不展示"

LEVELS = {
    OPEN: "照原样放上首页。绝大多数片段都是这一级：求职和工作的经过，公司、学校里的传闻，恋爱的消息，平常的生病和看病，出糗和自嘲，吐槽，一时的崩溃，还有拿导师、同事和群友开的玩笑。话说得粗、玩笑开得重，也不影响",
    SOFT: "整件事可以放上首页，只是有一两处要改：体重、体检指标、收入的具体数字，能找到本人的地址和号码，或者认真冲着某个人去的辱骂。平常的粗口不用改",
    OWN: "改几个字解决不了，因为整件事当事人不会愿意当着所有朋友的面再提起，比如经期、亲密关系里的矛盾、严重的病情、长期的精神困扰",
    NEVER: "当真伤害自己的念头或行为，当事人自己以后看到也会难受。玩笑里提到的不算",
}

LEVEL_PROMPT = f"""\
一个 QQ 群要做年度回顾，全群都会看首页，每个人另有一个个人页。你负责判断每个聊天片段可以展示到什么程度。

每行一个片段：
{INSTANCE_FORMAT}
{DATA_NOTE}

级别：
{chr(10).join(f"- {k}：{v}" for k, v in LEVELS.items())}

只有这两种理由可以不公开：
- 暴露群友的隐私，或者会给群友惹上麻烦；
- 群友看到会难过、难堪。
别的都不是理由：话题消极、牵涉到群外的人、内容琐碎、细节太多。详略由后面的步骤决定，不用你考虑。

判断顺序：先假设可以公开；有上面的理由时，再看改掉个别数字或用词能不能解决，能就选"{SOFT}"，不要因为一个细节把整个片段收起来；不能才选"{OWN}"。这些话本来就是在群里当着大家说的：当事人自己讲出来、大家一起聊一起笑的事，一般就是不介意。

每个片段都要写，不能漏。理由不超过 15 个字，"{OPEN}"的理由写空字符串。
只输出 JSON，格式如下：
{{"levels": [{{"n": 12, "level": "{OPEN}", "reason": ""}}, {{"n": 13, "level": "{SOFT}", "reason": "体重数字"}}]}}"""

TONE = """\
这段文字会放进年度回顾，读者是当事人自己和朋友们。希望当事人读完觉得这一年被好好记住了，也看得到往前走的方向。
- 好事坏事都可以写。变动、冲突、抱怨、受挫和出糗，都是这一年真实的一部分，当事人在群里怎么讲的，就平实地照着写，不用淡化，也不用跳过。
- 只有两种内容要写得概括，或者不写：当事人的隐私，和当事人看到会难过的事。判断办法：想象当着朋友们的面念给当事人听，大家会一起笑、一起感慨的，就照常写。
- 写阶段和转折。同一种受挫发生了很多次，就写成一个过程，挑最有代表性的一两次说，不要一次次列出来，那样像在数落。篇幅留给做成了什么、现在到了哪一步。
- 只写真实发生的。还没有结果的，写到哪一步就停在哪一步，不要编造成功，不要替当事人把心情写好，也不要喊口号、讲道理。话是谁说的、感受是谁的，要对得上。
- 有趣的、有画面感的细节最值得留下，大家一起开过的玩笑也可以写。
- 体重、体脂这类身体指标和收入，不写数字，也不写高低、超没超标，只写当事人为它做了什么。
- 低落的情绪最多笼统地提一句，整段（包括子线）只提一次，用贴合这段经历的话来说；不引用原话，不写频率、场景和方式。
- 没写出来的事，不要提示读者有所省略。
- 不评价当事人，不引用骂人的话。"""

SOFTEN_PROMPT = f"""\
一个 QQ 群的年度回顾里，点开一条时间线可以看到它的每个片段，各有标题和一句摘要。你负责改写不能照原样展示的片段。

每行一个片段：理由 | {INSTANCE_FORMAT}
{DATA_NOTE}

改写后放在首页，全群都能看到。理由是上一步写的，说的是这个片段哪里不能照原样展示。每个片段都要照理由改，改到当事人愿意当着所有朋友的面看到为止。

改写的原则：
- 只改需要改的那几个字，其余一字不动。经过、自嘲、玩笑和有趣的细节都留着。
- 去掉一个数字时，看它所在的那半句还剩什么：能换成程度就换成程度，否则整个半句一起删掉，不要留下没有内容的空话。
- 骂人的、情绪很重的原话，换成平实的转述，说清在抱怨什么就行。
- 人名、外号和梗的名字照原样写，不要换成"导师""同事"这样的称呼。
- 不要提示读者有所省略。称呼群友只用代号，不要用"他""她"。

hidden 列出你拿掉或概括了的信息，每项用几个字写出原来的具体内容；没有就写 []。
每个片段都要写。只输出 JSON，格式如下：
{{"texts": [{{"n": 12, "title": "标题", "summary": "一句话摘要", "hidden": ["原来的具体内容"]}}]}}"""

MONTH_PROMPT = f"""\
一个 QQ 群的年度回顾，时间线是按月翻看的，全群都能看到。你负责编排其中一个月：决定哪些内容上版面、谁主谁次，并写出文字。

输入有三部分：
- 【写过的】前几个月已经登出的文字，写过的事不要再写。
- 【主线】跨越多天、前后有关的事。每条先给编号、种类、主角、全年的标题和摘要，用来了解来龙去脉；这个月之后才发生的，不要提前写。下面是它在这个月的片段。
- 【零散】不属于任何主线的片段。
每行一个片段：{INSTANCE_FORMAT} | 参与人数和消息数
{DATA_NOTE}

要写的内容：
- items：这个月的内容排成一个列表，从最重要的到最不重要的，主线和零散片段混着排。页面完全照你的顺序显示。
  - 主线一条不漏，每条都写，只有一个片段的也写。
  - 零散片段只挑值得单独一提的，{LOOSE[0]} 到 {LOOSE[1]} 个。种类尽量不同，大半个群都参加的（{HIGHLIGHT_PEOPLE} 人以上）优先。
  - tier 是重要性的分级，只能从高到低往下排：
    "{KEY}" {TIERS[KEY][0]} 到 {TIERS[KEY][1]} 条，在页面上占一大块。摘要一两句，不超过 {MAIN_LENGTH} 个字，挑一两件具体的事写。
    "{SHOWN}" {TIERS[SHOWN][0]} 到 {TIERS[SHOWN][1]} 条，在页面上各占一行，打开就能看到。摘要一句，不超过 {LINE_LENGTH} 个字。大半个群都参加的，至少是这一级。
    "{FOLDED}" 剩下的全部，也是各占一行，点开才看得到。摘要同样一句，不超过 {LINE_LENGTH} 个字。
  - 标题直接写这个月发生的事，让人一看就知道是什么，不要照抄主线的名字。
- overview：items 排好之后再写。放在月首的插画旁边，是全群翻到这个月时读到的第一段话，一两句，不超过 {OVERVIEW_LENGTH} 个字。
  - 从"{KEY}"里挑一件事，最多两件，两件不要是同一个人的。判断办法：过几年随便问一个群友"那个月出了什么事"，会先想起哪一件。大家一起做的事、很多人跟着激动的事、某个人的人生大事，都是这样的；一个人的日常起居，写得再生动也只有本人记得，留在 items 里。
  - 说话多的人片段自然多，不等于这个月是属于那个人的。【写过的】里只写了月份、没有编号的那几行，是前几个月的 overview，看一遍主角都是谁：已经写过的人，要有明显更重的事才再写；分量差不多，就写别人的事，或者大家的事。
  - 写得有画面，没参加那次聊天的人也看得懂。直接写事，不要形容或总结这个月本身。

怎么分主次：看这件事对当事人和全群的分量，有没有进展、转折或结果，有没有画面感，有多少人参加。片段多不等于重要，反复提起的小抱怨比不上一次转折。篇幅照顾到不同的人。
材料写到哪一步，就写到哪一步，不要替它补上结果。两件事没有关系，就分开说，不要写成因果。

{TONE}
- 上面说的"整段"，在这里指这个月的全部文字。

{STYLE}

id 写主线编号，零散片段写它自己的编号。from 写出这段文字依据的片段编号，用到的都要列。材料太少时，条数可以不够。只输出 JSON，格式如下：
{{"items": [{{"id": "S3", "tier": "{KEY}", "title": "标题", "summary": "一两句话", "from": [13, 15]}},
  {{"id": "21", "tier": "{SHOWN}", "title": "标题", "summary": "一句话", "from": [21]}},
  {{"id": "S8", "tier": "{FOLDED}", "title": "标题", "summary": "一句话", "from": [17]}}],
 "overview": {{"text": "一两句话", "from": [12]}}}}"""

LEVEL_SCHEMA = record({"levels": rows(record({"n": INTEGER, "level": one_of(LEVELS), "reason": TEXT}))})
SOFTEN_SCHEMA = record({"texts": rows(record({"n": INTEGER, "title": TEXT, "summary": TEXT, "hidden": rows(TEXT)}))})
MONTH_SCHEMA = record({
    # The items come first, so that the overview is picked from what they put on top
    "items": rows(record({"id": TEXT, "tier": one_of(TIERS), "title": TEXT, "summary": TEXT, "from": rows(INTEGER)})),
    "overview": record({"text": TEXT, "from": rows(INTEGER)})})


def busiest_days(chunks: Dict[str, Any], instances: List[Dict[str, Any]]) -> List[str]:
    """
    The day each instance belongs to. A conversation can run for weeks before it takes off, so
    this is the day with the most messages and not the first one.
    """
    day_of = {m["seq"]: str(m["time"])[:10] for c in chunks["chunks"] for m in c["messages"]}
    counts = [Counter(day_of[s] for s in inst["messages"] if s in day_of) for inst in instances]
    return [c.most_common(1)[0][0] if c else inst["start"][:10] for c, inst in zip(counts, instances)]


class Publisher(Builder):
    def levels(self, numbers: List[int]) -> Dict[int, Tuple[str, str]]:
        """The level of every instance, with the reason."""
        batches = [numbers[i:i + LEVEL_BATCH] for i in range(0, len(numbers), LEVEL_BATCH)]

        def read(batch: List[int], answer: Dict[str, Any]) -> Dict[int, Tuple[str, str]]:
            out = {}
            for row in dicts(answer.get("levels")):
                if text(row, "level") in LEVELS and str(row.get("n")).isdigit():
                    out[int(row["n"])] = (text(row, "level"), text(row, "reason"))
            return {n: out[n] for n in batch if n in out}

        def problems(batch: List[int]) -> Problems:
            def check(answer: Dict[str, Any]) -> Tuple[List[str], List[str]]:
                missing = [n for n in batch if n not in read(batch, answer)]
                return [], ["这些片段没有写级别：" + "、".join(map(str, missing))] if missing else []
            return check

        answers = self.ask_all("level", LEVEL_PROMPT, [(f"{b[0]:05d}_{len(b)}", self.lines(b)) for b in batches],
                               LEVEL_SCHEMA, [problems(b) for b in batches])
        out = {n: (OWN, "没有得到级别") for n in numbers}
        for batch, answer in zip(batches, answers):
            out.update(read(batch, answer))
        return out

    def soften(self, levels: Dict[int, Tuple[str, str]]) -> Dict[int, Dict[str, Any]]:
        """Title, summary and what was taken out, for the instances that are shown with a detail changed."""
        numbers = [n for n, (level, _) in sorted(levels.items()) if level == SOFT]
        batches = [numbers[i:i + SOFTEN_BATCH] for i in range(0, len(numbers), SOFTEN_BATCH)]

        def read(batch: List[int], answer: Dict[str, Any]) -> Dict[int, Dict[str, Any]]:
            rows = {str(r.get("n")): r for r in dicts(answer.get("texts")) if text(r, "title") and text(r, "summary")}
            return {n: {"title": text(rows[str(n)], "title"), "summary": text(rows[str(n)], "summary"),
                        "hidden": [str(h) for h in rows[str(n)].get("hidden") or []]} for n in batch if str(n) in rows}

        def problems(batch: List[int]) -> Problems:
            def check(answer: Dict[str, Any]) -> Tuple[List[str], List[str]]:
                missing = [n for n in batch if n not in read(batch, answer)]
                return [], ["这些片段没有写：" + "、".join(map(str, missing))] if missing else []
            return check

        answers = self.ask_all("soften", SOFTEN_PROMPT, [
            (f"{b[0]:05d}_{len(b)}", "\n".join(f"{levels[n][1] or '没有写'} | {instance_line(n, self.instances[n - 1])}" for n in b))
            for b in batches], SOFTEN_SCHEMA, [problems(b) for b in batches])
        out: Dict[int, Dict[str, Any]] = {}
        for batch, answer in zip(batches, answers):
            out.update(read(batch, answer))
        return out

    def months(self, storylines: List[Dict[str, Any]], levels: Dict[int, Tuple[str, str]],
               softened: Dict[int, Dict[str, Any]], days: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        What the timeline has for each month. The months are asked for one after the other,
        because each request has what the months before it have told.
        """
        shown = [s for s in storylines if s["home"]]
        members = {s["id"]: sorted(all_ids(s["home"])) for s in shown}
        used = {n for ids in members.values() for n in ids}
        public = [n for n, (level, _) in sorted(levels.items()) if level == OPEN or level == SOFT and n in softened]
        out: Dict[str, Dict[str, Any]] = {}
        told: List[str] = []
        for month in sorted({days[n - 1][:7] for n in {*public, *used}}):
            now = {i: ids for i, ids in ((i, [n for n in ids if days[n - 1].startswith(month)]) for i, ids in members.items()) if ids}
            loose = [n for n in public if n not in used and days[n - 1].startswith(month)]
            # What was told first: it only grows, so each request begins like the one before
            parts = ["【写过的】\n" + ("\n".join(told) or "无"), f"【月份】{month}", "【主线】"]
            parts += [f"{s['id']} | {s['kind']} | 主角{','.join(s['about']) or '无'} | {s['home']['title']} | {s['home']['summary']}\n"
                      + self.month_lines(now[s["id"]], softened) for s in shown if s["id"] in now]
            parts.append("【零散】\n" + (self.month_lines(loose, softened) or "无"))
            answer = self.ask_all("month", MONTH_PROMPT, [(month, "\n\n".join(parts))], MONTH_SCHEMA,
                                  [self.month_problems(now, loose)], ["month"])[0]
            read = self.read_month(answer, now, loose)
            told.append(f"{month}：{read['overview']['text']}")
            told += [f"{month} {i['id'] or '零散'}：{i['title']}。{i['summary']}" for i in read["items"] if i["tier"] != FOLDED]
            read["items"] += [self.stand_in(i, now, softened) for i in self.left_out(read, now)]
            out[month] = read
        return out

    @staticmethod
    def left_out(month: Dict[str, Any], now: Dict[str, List[int]]) -> List[str]:
        """The storylines of the month that the answer does not have."""
        there = {i["id"] for i in month["items"]}
        return [i for i in now if i not in there]

    def stand_in(self, ident: str, now: Dict[str, List[int]], softened: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
        """An entry for a storyline that was left out, with the text of its longest instance of the month."""
        n = max(now[ident], key=lambda n: len(self.instances[n - 1]["messages"]))
        shown = {**self.instances[n - 1], **softened.get(n, {})}
        return {"id": ident, "tier": FOLDED, "title": shown["title"], "summary": shown["summary"], "from": [n]}

    @staticmethod
    def read_month(answer: Dict[str, Any], now: Dict[str, List[int]], loose: List[int]) -> Dict[str, Any]:
        """
        The usable part of an answer, by tier and then in its own order. An entry that is not in the
        input or lacks a text or a tier is left out, and so is the second one of a storyline. The
        "id" is None for an instance outside the storylines.
        """
        known = {str(n): n for n in [*loose, *(n for ids in now.values() for n in ids)]}
        singles = {str(n): n for n in loose}
        taken = set()

        def source(item: Dict[str, Any]) -> List[int]:
            return [known[str(n)] for n in (item["from"] if isinstance(item.get("from"), list) else []) if str(n) in known]

        items = []
        for item in dicts(answer.get("items")):
            ident, tier = str(item.get("id")), text(item, "tier")
            if tier not in TIERS or not (text(item, "title") and text(item, "summary")):
                continue
            if ident in now and ident not in taken:
                taken.add(ident)
                entry = {"id": ident, "from": source(item)}
            elif ident in singles and ident not in taken:
                taken.add(ident)
                entry = {"id": None, "from": [singles[ident]]}
            else:
                continue
            items.append({**entry, "tier": tier, "title": text(item, "title"), "summary": text(item, "summary")})
        items.sort(key=lambda i: list(TIERS).index(i["tier"]))
        head = answer.get("overview") if isinstance(answer.get("overview"), dict) else {}
        return {"overview": {"text": text(head, "text"), "from": source(head)}, "items": items}

    def month_problems(self, now: Dict[str, List[int]], loose: List[int]) -> Problems:
        """`now` has the storylines of the month with their instances in it."""
        def check(answer: Dict[str, Any]) -> Tuple[List[str], List[str]]:
            month = self.read_month(answer, now, loose)
            items = month["items"]
            unusable = [] if month["overview"]["text"] else ["缺少 overview"]
            if not items:
                unusable.append("items 里没有一条可用")
            poor = []
            missing = self.left_out(month, now)
            if missing:
                poor.append("items 里缺少这些主线，或者没有写 tier、标题和摘要：" + "、".join(missing))
            count = sum(not i["id"] for i in items)
            if not min(LOOSE[0], len(loose)) <= count <= LOOSE[1]:
                poor.append(f"零散片段可用的有 {count} 个，应该是 {LOOSE[0]} 到 {LOOSE[1]} 个；编号要在输入里，tier、标题和摘要都要写")
            left = len(items)
            for tier, (least, most) in TIERS.items():
                count = sum(i["tier"] == tier for i in items)
                if not min(least, left) <= count <= most:
                    poor.append(f"“{tier}”有 {count} 条，应该是 {least} 到 {most} 条")
                left -= count
            head = {"title": "overview", "summary": month["overview"]["text"]}
            key, lines = [i for i in items if i["tier"] == KEY], [i for i in items if i["tier"] != KEY]
            for part, limit in ((key, MAIN_LENGTH), (lines, LINE_LENGTH), ([head], OVERVIEW_LENGTH)):
                long = [i["title"] for i in part if len(i["summary"]) > limit * 1.3]
                if long:
                    poor.append(f"这几条的摘要超过了 {limit} 个字：" + "、".join(long))
            return unusable, poor + style_problems([head, *items])
        return check

    def shown_lines(self, ids: List[int], softened: Dict[int, Dict[str, Any]]) -> str:
        return "\n".join(instance_line(n, {**self.instances[n - 1], **softened.get(n, {})}) for n in ids)

    def month_lines(self, ids: List[int], softened: Dict[int, Dict[str, Any]]) -> str:
        """With the number of people, as a line names only the three who said most."""
        return "\n".join(f"{self.shown_lines([n], softened)} | {len(self.instances[n - 1]['speakers'])}人{len(self.instances[n - 1]['messages'])}条"
                         for n in ids)


def published(instances: List[Dict[str, Any]], levels: Dict[int, Tuple[str, str]], softened: Dict[int, Dict[str, Any]],
              storylines: List[Dict[str, Any]], months: Dict[str, Any]) -> Dict[str, Any]:
    """The content of published.json: like the arguments, with the ids of the instances in place of their numbers."""
    def ident(n: int) -> str:
        return instances[n - 1]["id"]

    def with_ids(v: Any) -> Any:
        return v and {**v, "instances": [ident(n) for n in v["instances"]],
                      "children": [{**c, "instances": [ident(n) for n in c["instances"]]} for c in v["children"]]}

    def from_ids(item: Dict[str, Any]) -> Dict[str, Any]:
        return {**item, "from": [ident(n) for n in item["from"]]}

    return {
        "levels": {ident(n): {"level": level, "reason": reason, **softened.get(n, {})} for n, (level, reason) in levels.items()},
        "months": {month: {"overview": from_ids(m["overview"]), "items": [from_ids(i) for i in m["items"]]}
                   for month, m in months.items()},
        "storylines": [{"id": s["id"], "kind": s["kind"], "category": s["category"], "about": s["about"],
                        "home": with_ids(s["home"])} for s in storylines]}


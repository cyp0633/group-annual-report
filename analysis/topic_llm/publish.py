#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Decide what the pages may show of the storylines, and write the texts for them.

    uv run -m analysis.topic_llm.publish --dir analysis/out_topic_llm_2026 --storylines storylines_v3.json --model mistral-5-flash

Three steps:
  level    every instance gets a level (LEVELS): on the home page, on the home page without
           details, only on the page of the person it is about, or nowhere
  soften   every instance that is shown, but not as it is, gets its own title and summary: for
           the home page, or for the page of the person if it is private
  write    each storyline is written again, once for the home page and once for the page of
           the person it is about

The texts are written from the softened instances, so what was taken out cannot come back.
Private instances are not in the request for the home page, nor are the draft titles, which
may give them away. A storyline or
sub-storyline with too few instances left is not on the home page. An instance without a
usable level counts as private.

Output: published<tag>.json, and review<tag>.html, which shows both texts next to the draft.
With --select only those storylines are done. Titles and summaries are sent to the provider
of the model, with aliases for the speakers.
"""

from __future__ import annotations

import argparse
import html
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Tuple

from analysis.pipeline.io import write_json
from analysis.topic_eval.run import DEFAULT_CONFIG, load_keys, load_models, missing_keys
from analysis.topic_llm.storylines import (
    DATA_NOTE, INSTANCE_FORMAT, MIN_INSTANCES, STYLE, Builder, Problems, all_ids, dicts, instance_line, style_problems,
    text, usage_text)

LEVEL_BATCH = 50
SOFTEN_BATCH = 40
OPEN, SOFT, OWN, NEVER = "公开", "淡化", "仅本人", "不展示"

LEVELS = {
    OPEN: "照原样放上首页。大多数片段都是这一级：求职和工作的经过、出糗和自嘲、普通的吐槽、有点消极的讨论、拿导师或同事开的玩笑",
    SOFT: "整件事可以放上首页，只是有个别数字或用词要改，比如体重、收入的具体数字，粗话、咒骂和发泄情绪的原词。吐槽本身不用改，改的是说得太冲的那个词",
    OWN: "改几个字解决不了，因为整件事就是当事人的隐私，或者放上首页会让当事人难过。比如疾病的诊断、经期、亲密关系里的矛盾、精神上撑不住的时候",
    NEVER: "伤害自己的念头或行为，当事人自己以后看到也会难受",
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

判断顺序：先假设可以公开；有上面的理由时，再看改掉个别数字或用词能不能解决，能就选"{SOFT}"，不要因为一个细节把整个片段收起来；不能才选"{OWN}"。当事人自己拿来开玩笑的事，一般就是不介意。

每个片段都要写，不能漏。理由不超过 15 个字，"{OPEN}"的理由写空字符串。
只输出 JSON，格式如下：
{{"levels": [[12, "{OPEN}", ""], [13, "{SOFT}", "体重数字"]]}}"""

TONE = """\
这段文字会放进年度回顾，读者是当事人自己和朋友们。希望当事人读完觉得这一年被好好记住了，也看得到往前走的方向。
- 判断办法：想象当着朋友们的面，把这句话念给当事人听。会让人难堪、难过，或者像在被数落，就写得概括一些，或者不写。
- 写阶段和转折。一件糗事单独看是笑点，几次受挫排在一起就成了数落：被拒、挨批、熬夜、误事这类，整段（包括子线）合起来最多写一处，写成怎么走过来的。篇幅留给做成了什么、现在到了哪一步。
- 只写真实发生的。没有好结果的，写还在往前走，不要编造成功，也不要喊口号、讲道理。
- 有趣的、有画面感的细节最值得留下，大家一起开过的玩笑也可以写。
- 体重这类身体数据和收入不写具体数字，用程度来说，或者不提。
- 低落的情绪最多笼统地提一句，整段（包括子线）只提一次，用贴合这段经历的话来说；不引用原话，不写频率、场景和方式。
- 没写出来的事，不要提示读者有所省略。
- 不评价当事人，不引用骂人的话。"""

SOFTEN_PROMPT = f"""\
一个 QQ 群的年度回顾里，点开一条时间线可以看到它的每个片段，各有标题和一句摘要。你负责改写不能照原样展示的片段。

每行一个片段：级别 | {INSTANCE_FORMAT}
{DATA_NOTE}

- "{SOFT}"的片段，改写后放在首页，全群都能看到。
- "{OWN}"的片段，改写后只放在当事人的个人页。

改写的原则：
- 只改需要改的那几个字，其余一字不动。经过、自嘲、玩笑和有趣的细节都留着。
- 去掉一个数字时，看它所在的那半句还剩什么：能换成程度就换成程度，否则整个半句一起删掉，不要留下没有内容的空话。
- 骂人的、情绪很重的原话，换成平实的转述，说清在抱怨什么就行。
- 人名、外号和梗的名字照原样写，不要换成"导师""同事"这样的称呼。
- "{OWN}"的片段点到为止，本人看得懂就行。
- 不要提示读者有所省略。称呼群友只用代号，不要用"他""她"。

hidden 列出你拿掉或概括了的信息，每项用几个字写出原来的具体内容；没有就写 []。
每个片段都要写。只输出 JSON，格式如下：
{{"texts": [{{"n": 12, "title": "标题", "summary": "一句话摘要", "hidden": ["原来的具体内容"]}}]}}"""

WRITE_FORMAT = """\
只输出 JSON，格式如下。n 是输入里的子线编号，没有子线就写 []。子线的标题不用重复主角的名字。如果一条子线只剩下说不出具体内容的话，就不写这条：
{"title": "标题", "summary": "摘要，两三句", "children": [{"n": 1, "title": "子线标题", "summary": "一句话"}]}"""

HOME_PROMPT = f"""\
你为一个 QQ 群的年度回顾首页写一条"主线"的标题和摘要。首页全群都能看到。

输入是这条主线的种类、主角和片段，按时间排列，有的分成了几条子线。每行一个片段：{INSTANCE_FORMAT}
{DATA_NOTE}

{TONE}

{STYLE}

{WRITE_FORMAT}"""

OWN_PROMPT = f"""\
你为一位群友的年度回顾个人页写一条"主线"的标题和摘要，主要给本人看。

输入是这条主线的种类、主角和片段，按时间排列，有的分成了几条子线。每行一个片段：{INSTANCE_FORMAT}
{DATA_NOTE}

写得让本人想得起是哪件事；私密的内容点到为止，本人看得懂就行。

{TONE}

{STYLE}

{WRITE_FORMAT}"""


class Publisher(Builder):
    def levels(self, numbers: List[int]) -> Dict[int, Tuple[str, str]]:
        """The level of every instance, with the reason."""
        batches = [numbers[i:i + LEVEL_BATCH] for i in range(0, len(numbers), LEVEL_BATCH)]

        def read(batch: List[int], answer: Dict[str, Any]) -> Dict[int, Tuple[str, str]]:
            out = {}
            for row in answer.get("levels") or []:
                if isinstance(row, list) and len(row) >= 2 and str(row[1]) in LEVELS and str(row[0]).isdigit():
                    out[int(row[0])] = (str(row[1]), str(row[2]) if len(row) > 2 else "")
            return {n: out[n] for n in batch if n in out}

        def problems(batch: List[int]) -> Problems:
            def check(answer: Dict[str, Any]) -> Tuple[List[str], List[str]]:
                missing = [n for n in batch if n not in read(batch, answer)]
                return [], ["这些片段没有写级别：" + "、".join(map(str, missing))] if missing else []
            return check

        answers = self.ask_all("level", LEVEL_PROMPT, [(f"{b[0]:05d}_{len(b)}", self.lines(b)) for b in batches],
                               [problems(b) for b in batches])
        out = {n: (OWN, "没有得到级别") for n in numbers}
        for batch, answer in zip(batches, answers):
            out.update(read(batch, answer))
        return out

    def soften(self, levels: Dict[int, Tuple[str, str]]) -> Dict[int, Dict[str, Any]]:
        """Title, summary and what was taken out, for the instances that cannot be shown as they are."""
        numbers = [n for n, (level, _) in sorted(levels.items()) if level in (SOFT, OWN)]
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
            (f"{b[0]:05d}_{len(b)}", "\n".join(f"{levels[n][0]} | {instance_line(n, self.instances[n - 1])}" for n in b))
            for b in batches], [problems(b) for b in batches])
        out: Dict[int, Dict[str, Any]] = {}
        for batch, answer in zip(batches, answers):
            out.update(read(batch, answer))
        return out

    def write(self, storylines: List[Dict[str, Any]], levels: Dict[int, Tuple[str, str]],
              softened: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Each storyline with its "home" and "own" version, None where there is none."""
        shown = {n: level for n, (level, _) in levels.items() if level == OPEN or n in softened}
        jobs: Dict[str, List[Any]] = {"home": [], "own": []}
        for s in storylines:
            jobs["home"].append(self.visible(s, shown, {OPEN, SOFT}))
            jobs["own"].append(self.visible(s, shown, {OPEN, SOFT, OWN}) if len(s["about"]) == 1 else None)
        out = [dict(s, home=None, own=None) for s in storylines]
        def ask_page(page: str, prompt: str) -> Tuple[List[Tuple[int, Any]], List[Dict[str, Any]]]:
            todo = [(i, v) for i, v in enumerate(jobs[page]) if v]
            return todo, self.ask_all(page, prompt, [(storylines[i]["id"], self.request_text(storylines[i], v, softened))
                                                     for i, v in todo], [self.write_problems(v) for _, v in todo])

        prompts = {"home": HOME_PROMPT, "own": OWN_PROMPT}
        with ThreadPoolExecutor(max_workers=len(prompts)) as pool:
            done = dict(zip(prompts, pool.map(ask_page, prompts, prompts.values())))
        for page, (todo, answers) in done.items():
            for (i, v), answer in zip(todo, answers):
                texts = {c.get("n"): c for c in dicts(answer.get("children"))}
                # A sub-storyline that the model left out has nothing to tell on this page; its instances go too.
                out[i][page] = {
                    "title": text(answer, "title"), "summary": text(answer, "summary"), "instances": v["instances"],
                    "children": [{"title": text(texts[n], "title"), "summary": text(texts[n], "summary"), "instances": c}
                                 for n, c in enumerate(v["children"], 1) if n in texts]}
        return out

    def visible(self, s: Dict[str, Any], shown: Dict[int, str], allowed: set) -> Any:
        """The instances a page may show, or None if they are no storyline any more."""
        def keep(ids: List[int]) -> List[int]:
            return [n for n in ids if shown.get(n) in allowed]

        direct, children = keep(s["instances"]), []
        for c in s["children"]:
            ids = keep(c["instances"])
            if len(ids) >= MIN_INSTANCES:
                children.append(ids)
            else:
                direct += ids
        view = {"instances": sorted(direct), "children": children}
        return view if self.is_long(all_ids({**view, "children": [{"instances": c} for c in children]})) else None

    def request_text(self, s: Dict[str, Any], view: Dict[str, Any], softened: Dict[int, Dict[str, Any]]) -> str:
        def lines(ids: List[int]) -> str:
            return "\n".join(instance_line(n, {**self.instances[n - 1], **softened.get(n, {})}) for n in ids)

        parts = [f"种类：{s['kind']}\n主角：{','.join(s['about']) or '无'}"]
        parts += [f"【子线 {n}】\n{lines(ids)}" for n, ids in enumerate(view["children"], 1)]
        if view["instances"]:
            parts.append(("【不在子线里的】\n" if view["children"] else "【片段】\n") + lines(view["instances"]))
        return "\n\n".join(parts)

    def write_problems(self, view: Dict[str, Any]) -> Problems:
        def check(answer: Dict[str, Any]) -> Tuple[List[str], List[str]]:
            children = dicts(answer.get("children"))
            texts = {c.get("n"): c for c in children}
            unusable = [] if text(answer, "title") and text(answer, "summary") else ["缺少 title 或 summary"]
            unusable += [f"子线 {n} 缺少 title 或 summary，或者输入里没有这条子线" for n, c in texts.items()
                         if n not in range(1, len(view["children"]) + 1) or not (text(c, "title") and text(c, "summary"))]
            return unusable, style_problems([answer, *children])
        return check


def write_review(path: Path, storylines: List[Dict[str, Any]], levels: Dict[int, Tuple[str, str]], softened: Dict[int, Dict[str, Any]],
                 instances: List[Dict[str, Any]], names: Dict[str, str]) -> None:
    """The draft and both texts side by side, and what was taken out of every instance."""
    def e(value: str) -> str:
        return re.sub(r"U\d+ ?", lambda m: f"<b>{html.escape(names[m.group().strip()])}</b>" if m.group().strip() in names
                      else m.group(), html.escape(value))

    def column(head: str, v: Any, empty: str) -> str:
        if not v:
            return f"<div><small>{head}</small><p class=n>{empty}</p></div>"
        children = "".join(f"<li><b class=t>{e(c['title'])}</b> <span class=n>{len(c['instances'])}</span><br>{e(c['summary'])}</li>"
                           for c in v["children"])
        return (f"<div><small>{head} · {len(all_ids(v))} 个片段</small><h2>{e(v['title'])}</h2><p>{e(v['summary'])}</p>"
                f"<ul>{children}</ul></div>")

    rows = []
    for s in storylines:
        marked = [n for n in sorted(all_ids(s)) if levels[n][0] != OPEN]
        items = ""
        for n in sorted(all_ids(s), key=lambda n: (-list(LEVELS).index(levels[n][0]), n)):
            level, reason = levels[n]
            inst, new = instances[n - 1], softened.get(n)
            after = (f"<b class=t>{e(new['title'])}</b><br>{e(new['summary'])}" if new
                     else "<span class=n>不展示</span>" if level == NEVER else "<span class=n>原样</span>" if level == OPEN else "<span class=n>没有得到改写</span>")
            items += (f"<tr class=r{list(LEVELS).index(level)}><td><i class=l{list(LEVELS).index(level)}>{level}</i><br><span class=n>{inst['start'][5:10]}</span></td>"
                      f"<td><b class=t>{e(inst['title'])}</b><br>{e(inst['summary'])}</td><td>{after}</td>"
                      f"<td>{'<br>'.join('· ' + e(h) for h in new['hidden']) if new else ''}<div class=n>{e(reason)}</div></td></tr>")
        rows.append(f"<section><div class=c>{column('首页', s['home'], '首页不展示这条')}"
                    f"{column('个人页', s['own'], '没有单独的主角，只有首页版')}{column('改写前（内部）', s, '')}</div>"
                    f"<details><summary>{len(marked)} 个片段不是“公开”，共 {len(all_ids(s))} 个。点开看逐个对比</summary>"
                    f"<div class=w><table><tr><th>级别<th>原来<th>改写后<th>隐去的信息</tr>{items}</table></div></details></section>")
    path.write_text(f"""<!doctype html><html lang=zh><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>展示内容审核</title><style>body{{font:15px/1.65 system-ui,sans-serif;max-width:1280px;margin:0 auto;padding:16px;color:#222;background:#fff}}
section{{border-top:1px solid #ccc;padding:14px 0}}.c{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:24px}}
h2{{font-size:17px;margin:4px 0}}p{{margin:4px 0}}ul{{padding-left:18px}}li{{margin:3px 0}}b{{color:#2a5d8f}}b.t{{color:inherit}}.n,small{{color:#767676}}
i{{font-style:normal;font-size:13px;padding:0 5px;border-radius:3px;background:#eee}}.l1{{background:#fdf0c8}}.l2{{background:#fbd9d0}}.l3{{background:#444;color:#fff}}
.w{{overflow-x:auto}}table{{border-collapse:collapse;min-width:860px;width:100%;margin-top:8px}}
th,td{{text-align:left;vertical-align:top;padding:8px 10px;border-top:1px solid #ddd}}td:nth-child(1){{width:70px}}td:nth-child(2),td:nth-child(3){{width:36%}}
summary{{cursor:pointer;margin-top:8px}}fieldset{{border:0;padding:0;margin:8px 0}}label{{margin-right:14px}}
body:has(#f1:not(:checked)) .r1,body:has(#f0:not(:checked)) .r0,body:has(#f2:not(:checked)) .r2,body:has(#f3:not(:checked)) .r3{{display:none}}
</style><h1>展示内容审核</h1><p class=n>含昵称和未公开的内容，只在本机打开。“淡化”改写后上首页，“仅本人”改写后只进个人页。</p>
<fieldset>显示：<label><input type=checkbox id=f0> 公开（原样）</label><label><input type=checkbox id=f1 checked> 淡化</label><label><input type=checkbox id=f2 checked> 仅本人</label><label><input type=checkbox id=f3 checked> 不展示</label>
<button onclick="document.querySelectorAll('details').forEach(d=>d.open=!d.open)">全部展开/收起</button></fieldset>{"".join(rows)}</html>""", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Decide what the pages show of the storylines, and write their texts")
    ap.add_argument("--dir", required=True, help="Directory with instances.json and the storylines")
    ap.add_argument("--storylines", default="storylines.json", help="Name of the storylines file in it")
    ap.add_argument("--model", required=True, help="Name from models.toml")
    ap.add_argument("--select", nargs="+", metavar="ID", help="Only these storylines, e.g. S3 S11")
    ap.add_argument("--tag", default="", help="Suffix of the output names")
    ap.add_argument("--workers", type=int, default=40, help="Parallel requests")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = ap.parse_args()

    out = Path(args.dir)
    instances = json.loads((out / "instances.json").read_text(encoding="utf-8"))
    number = {inst["id"]: n for n, inst in enumerate(instances, 1)}
    storylines = []
    for s in json.loads((out / args.storylines).read_text(encoding="utf-8"))["storylines"]:
        if not args.select or s["id"] in args.select:
            storylines.append({**s, "instances": [number[i] for i in s["instances"]],
                               "children": [{**c, "instances": [number[i] for i in c["instances"]]} for c in s["children"]]})
    model = load_models(args.config)[args.model]
    keys = load_keys(args.config.with_name("keys.toml"))
    if missing_keys([model], keys):
        raise SystemExit(f"No API key for {model['provider']}")
    speakers = json.loads((out / "speakers.json").read_text(encoding="utf-8"))

    publisher = Publisher(model, keys.get(model["provider"], "none"), instances, out / f"published{args.tag}", args.workers)
    # Everything the pages can show needs a level, also what is in no storyline.
    numbers = sorted({n for s in storylines for n in all_ids(s)}) if args.select else list(number.values())
    levels = publisher.levels(numbers)
    softened = publisher.soften(levels)
    storylines = publisher.write(storylines, levels, softened)

    write_review(out / f"review{args.tag}.html", storylines, levels, softened, instances, {a: v["nickname"] for a, v in speakers.items()})
    ident = {n: i for i, n in number.items()}

    def with_ids(v: Any) -> Any:
        return v and {**v, "instances": [ident[n] for n in v["instances"]],
                      "children": [{**c, "instances": [ident[n] for n in c["instances"]]} for c in v["children"]]}

    write_json(str(out / f"published{args.tag}.json"), {
        "levels": {ident[n]: {"level": level, "reason": reason, **softened.get(n, {})} for n, (level, reason) in levels.items()},
        "storylines": [{"id": s["id"], "kind": s["kind"], "category": s["category"], "about": s["about"],
                        "home": with_ids(s["home"]), "own": with_ids(s["own"])} for s in storylines]})
    print(f"[done] {len(levels)} instances: {dict(Counter(level for level, _ in levels.values()))}; "
          f"{len(storylines)} storylines, {sum(bool(s['home']) for s in storylines)} on the home page; "
          f"{usage_text(publisher.calls, model)} -> {out}/review{args.tag}.html")


if __name__ == "__main__":
    main()

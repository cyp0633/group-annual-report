#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
One local page with the results of every step, to read them and to note what is wrong.

    uv run -m analysis.topic_llm.steps --dir analysis/out_topic_llm_2026 --tag _v5

Opens on localhost; nothing leaves this computer and no model is asked. What happened between
the steps of `arrange` (--tag is the one it ran with) is worked out again from the saved answers,
also when the prompts have changed since. A step without results is left out.

A click on an instance shows its messages and what every step did with it. Notes and decisions
are saved at once to notes.json in the same directory, so that many can be collected before
anything is run again:
  notes      {key: {text, label, at, time}}
  questions  [{id, group, title, detail, choices, choice}], written by hand, answered on the page
"""

from __future__ import annotations

import argparse
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from analysis.pipeline.io import write_json
from analysis.topic_eval.run import DEFAULT_CONFIG, load_models, usage_cost
from analysis.topic_eval.threads import SYSTEM_PROMPT_V2
from analysis.topic_llm import arrange, publish, replay, storylines as st, verdict

PAGE = Path(__file__).with_suffix(".html")


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def answers_in(folder: Path) -> Dict[str, Dict[str, Any]]:
    """Saved results by name, without those that have no answer."""
    results = {p.stem: read(p) for p in sorted(folder.glob("*.json"))}
    return {name: r for name, r in results.items() if isinstance(r, dict) and r.get("status") == "ok"}


class Rearranged(arrange.Arranger):
    """`arrange` with the saved answers in place of asking, whichever prompt they were given to."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.asked: Dict[str, Dict[str, int]] = {}

    def ask_all(self, step: str, system: str, jobs: List[Any], *_: Any, **__: Any) -> List[Dict[str, Any]]:
        there = answers_in(self.out / step)
        counts = {"requests": len(jobs), "current": sum(
            bool(st.saved(self.models[step], system, user, self.out / step / f"{name}.json")) for name, user in jobs)}
        # A step can ask in several rounds, with a prompt for each
        self.asked[step] = {k: v + self.asked.get(step, {}).get(k, 0) for k, v in counts.items()}
        return [st.answer_json(there[name]) if name in there else {} for name, _ in jobs]


class Results:
    """Everything the page shows, except the messages, in `data`."""

    def __init__(self, args: argparse.Namespace) -> None:
        self.dir: Path = args.dir
        self.known = load_models(args.config)
        self.models = {m["model"]: m for m in reversed(self.known.values())}  # the first of those that differ in how much they think
        self.chunks = read(self.dir / "chunks.json")
        self.instances = read(self.dir / "instances.json")
        self.threads = read(self.dir / "threads.json")
        self.number = {inst["id"]: n for n, inst in enumerate(self.instances, 1)}
        self.speakers = read(self.dir / "speakers.json")
        self.messages: Dict[int, List[Dict[str, Any]]] = {}
        for chunk in self.chunks["chunks"]:
            for m in chunk["messages"]:
                self.messages.setdefault(m["seq"], []).append(m)
        self.steps: List[Dict[str, Any]] = []
        self.data: Dict[str, Any] = {
            "year": self.chunks["year"], "steps": self.steps,
            "names": {alias: s["nickname"] for alias, s in self.speakers.items()},
            "qq": {str(s["qq"]): s["nickname"] for s in self.speakers.values()},
            "instances": [{
                "id": i["id"], "title": i["title"], "summary": i["summary"], "start": i["start"], "end": i["end"],
                "category": i.get("category", ""), "about": i.get("about") or [], "starter": i.get("starter"),
                "speakers": i["speakers"], "messages": len(i["messages"]), "parts": len(i["parts"])} for i in self.instances]}
        self.add_stats(self.dir / args.stats)
        self.add_split()
        folder = self.dir / f"arranged{args.tag}"
        self.add_levels(folder)
        self.add_arranged(folder)
        self.add_months(folder)
        if args.replays:
            self.add_replays(self.dir / args.replays)
        self.add_verdicts(self.dir / args.verdicts, folder)

    def add(self, ident: str, name: str, facts: Dict[str, str], *folders: Optional[Path], prompt: str = "", state: str = "") -> None:
        """A step in the menu, with the cost of the saved answers in `folders`."""
        step: Dict[str, Any] = {"id": ident, "name": name, "facts": facts, "prompt": prompt, "state": state}
        results = [r for f in folders if f for r in answers_in(f).values() if r.get("output_tokens") is not None]
        if results and (model := self.model_of(results[0].get("params", {}))):
            tokens_in, _, tokens_out, cost = usage_cost(results, model)
            step["model"] = model["name"]
            step["usage"] = {"requests": len(results), "input": tokens_in, "output": tokens_out, "cost": round(cost, 2)}
        self.steps.append(step)

    def model_of(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """The entry of models.toml that an answer came from; if that is gone, one of the same model."""
        same = [m for m in self.known.values() if m["model"] == params.get("model")]
        thinking = lambda p: (p.get("extra_body") or {}).get("reasoning")
        return next((m for m in same if thinking(m.get("params", {})) == thinking(params)), self.models.get(params.get("model")))

    def add_stats(self, folder: Path) -> None:
        files = {key: read(folder / f"{name}.json") for key, name in {
            "users": "users", "style": "user_messaging_style", "streak": "user_checkin_streak_days", "activity": "user_activity_metrics",
            "media": "media_stats", "awards": "hall_of_fame", "months": "wordcloud_monthly", "words": "wordcloud_user_yearly"}.items()}
        if any(v is None for v in files.values()):
            return
        members = [{
            "qq": qq, "messages": u["message_count"], "days": files["activity"][qq]["active_days"], "streak": files["streak"].get(qq),
            "words": files["style"][qq]["avg_message_length_words"], "questions": files["style"][qq]["question_rate"],
            "reply": files["style"][qq]["median_reply_latency_seconds"], "chronotype": files["style"][qq]["chronotype_label"],
            "withdrawn": u["withdrawn_message_count"], "repeats": u["repeat_count"],
            "images": files["media"]["by_user"].get(qq, {}).get("image", {}).get("count", 0),
            "voices": files["media"]["by_user"].get(qq, {}).get("voice", {}).get("count", 0),
        } for qq, u in files["users"].items() if qq in files["style"] and qq in files["activity"]]
        top = lambda clouds: {k: [[w["term"], w["count"]] for w in words[:120]] for k, words in clouds.items()}
        self.data["stats"] = {"members": sorted(members, key=lambda m: -m["messages"]), "awards": files["awards"],
                              "months": top(files["months"]), "words": top(files["words"])}
        self.add("stats", "统计", {"输入": "全年的消息", "做法": "本机计算，不用模型", "输出": "每人的数字、奖项、每月和每人的词频"})

    def add_split(self) -> None:
        chunks = self.chunks["chunks"]
        self.data["chunks"] = [{"start": c["messages"][0]["time"], "end": c["messages"][-1]["time"], "messages": len(c["messages"])}
                               for c in chunks]
        models = {t["model"] for t in self.threads}
        self.add("split", "拆分", {
            "输入": f"全年 {sum(len(c['messages']) for c in chunks):,} 条消息，按时间切成 {len(chunks)} 段",
            "一次请求": f"一段，最多 {self.chunks['max_messages']:,} 条，前面附上一段末尾的 {len(chunks[-1].get('context', []))} 条",
            "输出": f"{len(self.threads):,} 个对话，各有标题、摘要、类别、发起人、主角和所含消息；跨段的由程序接上，得到 {len(self.instances):,} 个片段",
        }, self.dir / "runs" / next(iter(models)), prompt=SYSTEM_PROMPT_V2)

    def add_arranged(self, folder: Path) -> None:
        """Follows every storyline of `arrange` from the vote in its heap to the texts."""
        if not (folder / "sort").exists():
            return
        used = {step: next(iter(answers_in(folder / step).values()), {}).get("params", {}) for step in arrange.STEPS}
        a = Rearranged({step: self.model_of(used[step]) or self.known[name] for step, name in arrange.MODELS.items()}, {}, self.instances, folder, 1)
        a.grade()
        brief = lambda s: {k: s[k] for k in ("kind", "title", "summary", "about")}
        listed = lambda s: {**brief(s), "votes": sorted(s["votes"].items()), "from": s.get("joined", []), "parts": s.get("parts", [])}
        heaps = a.heaps()
        found = a.sort()
        self.data["sort"] = [{"name": name, "size": len(ids), "stories": [
            listed(s) for s in found if s["group"] == name]} for name, ids in heaps]
        stories = a.part(a.settle(a.join(found)))
        before = [set(s["votes"]) for s in stories]
        a.fill(stories)
        added = {id(s): sorted(set(s["votes"]) - b) for s, b in zip(stories, before)}
        self.data["join"] = [{**listed(s), "added": added[id(s)]} for s in stories if "joined" in s or "parts" in s]
        written = a.write_texts(stories)
        self.data["write"] = [{"id": f"S{i}", **brief(s), "category": s["category"], "instances": s["instances"], "children": s["children"]}
                              for i, s in enumerate(written, 1)]

        runs, count = arrange.RUNS, sum(len(st.all_ids(s)) for s in written)
        for ident, name, prompt, facts in (
            ("sort", "整理", f"{arrange.PERSON_PROMPT}\n\n\n【按类别的那些用这一份】\n\n{arrange.CATEGORY_PROMPT}", {
                "输入": f"{len(a.open):,} 个能上首页的片段，用改写后的文字", "一次请求": f"一个人全年的片段，或一个类别里没有主角的片段，共 {len(heaps)} 堆，每堆问 {runs} 遍",
                "输出": f"{len(found)} 条候选主线：至少 {arrange.ENOUGH} 遍都有的才留下"}),
            ("join", "合并和补漏", f"【合并】\n{arrange.JOIN_PROMPT}\n\n\n【并进更大的一条】\n{arrange.PART_PROMPT}\n\n\n【补漏】\n{arrange.FILL_PROMPT}", {
                "输入": "候选主线，和活动前后一天里没有归属的片段", "一次请求": f"合并时是全部候选；补漏时是一次活动和最多 {arrange.FILL_BATCH} 个片段。都问 {runs} 遍",
                "输出": f"{len(stories)} 条主线，其中 {sum('joined' in s for s in stories)} 条由几条合成，补进 {sum(map(len, added.values()))} 个片段"}),
            ("write", "成文", arrange.WRITE_PROMPT, {
                "输入": "每条主线的片段", "一次请求": "一条主线", "输出": f"{len(written)} 条主线的子线、标题和摘要，共 {count:,} 个片段"}),
        ):
            asked = [a.asked[k] for k in (("join", "part", "fill") if ident == "join" else (ident,)) if k in a.asked]
            old = "" if all(x["current"] == x["requests"] for x in asked) else "提示词后来改过，这是改之前的结果"
            self.add(ident, name, facts, *(folder / k for k in (("join", "part", "fill") if ident == "join" else (ident,))), prompt=prompt, state=old)

    def numbers(self, value: Any) -> Any:
        """The same, with the numbers of the instances in place of their ids."""
        if isinstance(value, dict):
            return {k: self.numbers(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.numbers(v) for v in value]
        return self.number.get(value, value) if isinstance(value, str) else value

    def add_levels(self, folder: Path) -> None:
        levels: Dict[int, Dict[str, Any]] = {}
        for result in answers_in(folder / "level").values():
            for row in st.dicts(st.answer_json(result).get("levels")):
                levels[int(row["n"])] = {"level": row["level"], "reason": row.get("reason") or ""}
        for result in answers_in(folder / "soften").values():
            for row in st.dicts(st.answer_json(result).get("texts")):
                if int(row["n"]) in levels:
                    levels[int(row["n"])]["new"] = {k: row.get(k) for k in ("title", "summary", "hidden")}
        if not levels:
            return
        self.data["levels"] = levels
        self.add("level", "定级", {
            "输入": "片段的标题和摘要", "一次请求": f"{publish.LEVEL_BATCH} 个片段",
            "输出": f"每个片段一个级别（{'、'.join(publish.LEVELS)}）和理由"}, folder / "level", prompt=publish.LEVEL_PROMPT)
        self.add("soften", "改写", {
            "输入": f"{publish.SOFT}的片段", "一次请求": f"最多 {publish.SOFTEN_BATCH} 个片段",
            "输出": "改过的标题和摘要，以及拿掉了什么"}, folder / "soften", prompt=publish.SOFTEN_PROMPT)

    def add_months(self, folder: Path) -> None:
        months = (read(folder.with_name(folder.name.replace("arranged", "published") + ".json")) or {}).get("months")
        if not months:
            return
        self.data["months"] = self.numbers(dict(sorted(months.items())))
        self.add("month", "每月", {
            "输入": "主线、能公开的零散片段，和前几个月已经写过的文字", "一次请求": "一个月，按顺序一个接一个",
            "输出": "月首的一两句话，和排好主次的条目"}, folder / "month", prompt=publish.MONTH_PROMPT)

    def add_replays(self, folder: Path) -> None:
        found = read(folder.with_name(folder.name + ".json"))
        if not found:
            return
        self.data["replays"] = [{"n": self.number[i], "lines": lines} for i, lines in sorted(found.items()) if i in self.number]
        self.add("replay", "原话", {
            "输入": f"公开的片段里至少 {replay.MIN_MESSAGES} 条消息、{replay.MIN_PEOPLE} 个人说话的，连同聊天原文",
            "一次请求": f"约 {replay.BATCH_CHARACTERS:,} 字的片段", "输出": "值得摆出原文的片段，和要摆的那几条消息"},
            folder / "pick", prompt=replay.PROMPT, state="试跑")

    def add_verdicts(self, folder: Path, arranged: Path) -> None:
        fits, texts = (answers_in(folder / step) for step in ("fit", "verdict"))
        storylines, published = (arranged.with_name(arranged.name.replace("arranged", name) + ".json") for name in ("storylines", "published"))
        if not texts or not storylines.exists():
            return
        year = verdict.Year(self.dir, storylines.name, published)
        rows = []
        for who in sorted(texts, key=lambda a: int(a[1:])):
            answer = st.answer_json(texts[who])
            style = max(verdict.STYLES, key=lambda s: len(set(verdict.STYLES[s].fields) & set(answer)))
            rows.append({"who": who, "style": style, "text": verdict.tidied(answer), "fit": st.answer_json(fits[who]) if who in fits else None,
                         "material": year.material(who)})
        self.data["verdicts"] = rows
        common = {"输入": "一个人的主线、按月挑出的片段（有的附原文）和逗笑过群友的话", "一次请求": "一个人"}
        self.add("fit", "选体裁", {**common, "输出": f"{'、'.join(verdict.STYLES)}各得几分"}, folder / "fit",
                 prompt=f"{verdict.shared_prompt(year.year)}\n\n……（这个人的材料）\n\n【任务】\n{verdict.FIT_TASK}")
        self.add("verdict", "判词", {**common, "输出": "扉页、判词和插画的画面描述"}, folder / "verdict",
                 prompt=f"{verdict.shared_prompt(year.year)}\n\n……（这个人的材料）\n\n【任务】\n{verdict.VERDICT_TASK}\n\n体裁：……\n\n"
                 + "\n\n".join(f"{name}：{style.form}" for name, style in verdict.STYLES.items()))

    def chunk(self, i: int) -> Dict[str, Any]:
        chunk = self.chunks["chunks"][i]
        threads = [t for t in self.threads if t["chunk"] == chunk["id"]]
        owner = {m: k for k, t in enumerate(threads) for m in t["ids"]}
        part = {p: n for n, inst in enumerate(self.instances, 1) for p in inst["parts"]}
        return {"messages": [{**self.line(m), "id": m["id"], "thread": owner.get(m["id"]), "reply": m.get("reply_to")} for m in chunk["messages"]],
                "threads": [{"title": t["title"], "summary": t["summary"], "category": t.get("category", ""), "about": t.get("about") or [],
                             "starter": t.get("starter"), "size": len(t["ids"]), "n": part.get(t["id"]), "continues": bool(t.get("continues"))}
                            for t in threads]}

    def transcript(self, n: int) -> List[Dict[str, Any]]:
        inst = self.instances[n - 1]
        found = [m for seq in inst["messages"] for m in self.messages.get(seq, []) if inst["start"] <= m["time"] <= inst["end"]]
        return [self.line(m) for m in sorted(found, key=lambda m: m["time"])]

    @staticmethod
    def line(m: Dict[str, Any]) -> Dict[str, Any]:
        return {"time": m["time"], "who": m["speaker"], "text": m["text"]}


def make_handler(results: Results, path: Path) -> Any:
    lock = threading.Lock()
    data = json.dumps(results.data, ensure_ascii=False).encode()

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status: int, body: bytes = b"", kind: str = "application/json") -> None:
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            url = urlparse(self.path)
            at = parse_qs(url.query).get("n", [""])[0]
            if url.path == "/":
                return self.respond(200, PAGE.read_bytes(), "text/html")
            if url.path == "/data":
                return self.respond(200, data)
            if url.path == "/notes":
                with lock:
                    return self.respond(200, json.dumps(read(path) or {}, ensure_ascii=False).encode())
            if url.path == "/chunk" and at.isdigit() and int(at) < len(results.chunks["chunks"]):
                return self.respond(200, json.dumps(results.chunk(int(at)), ensure_ascii=False).encode())
            if url.path == "/messages" and at.isdigit() and 1 <= int(at) <= len(results.instances):
                return self.respond(200, json.dumps(results.transcript(int(at)), ensure_ascii=False).encode())
            self.respond(404)

        def do_POST(self) -> None:
            """One note ({key, note}, null to delete) or one decision ({question, choice})."""
            # Another website can only send this type after asking, which is never answered here
            if self.path != "/notes" or self.headers.get("Content-Type") != "application/json":
                return self.respond(400)
            sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with lock:
                saved = read(path) or {}
                if "key" in sent:
                    notes = saved.setdefault("notes", {})
                    notes.pop(sent["key"], None)
                    if sent["note"]:
                        notes[sent["key"]] = sent["note"]
                for question in saved.get("questions", []):
                    if question["id"] == sent.get("question"):
                        question["choice"] = sent["choice"]
                temporary = path.with_suffix(".tmp")
                write_json(str(temporary), saved)
                os.replace(temporary, path)
            self.respond(204)

        def log_message(self, *_: Any) -> None:
            pass

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="Look through the results of every step in the browser and take notes")
    ap.add_argument("--dir", type=Path, required=True, help="Directory with instances.json and the results")
    ap.add_argument("--tag", default="", help="The --tag of the run of arrange")
    ap.add_argument("--replays", default="replays", help="Name of the replays in it, without .json")
    ap.add_argument("--verdicts", default="verdict", help="Name of the directory of the verdicts in it")
    ap.add_argument("--stats", default="stats", help="Name of a directory in it that run_pipeline wrote with --out")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = ap.parse_args()

    results = Results(args)
    path = args.dir / "notes.json"
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(results, path))
    print(f"[ready] {len(results.steps)} steps at http://localhost:{args.port}, notes in {path} (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()

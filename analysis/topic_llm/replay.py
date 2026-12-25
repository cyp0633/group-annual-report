#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Pick the messages that the timeline replays as chat bubbles.

    uv run -m analysis.topic_llm.replay --dir analysis/out_topic_llm_2026 --input raw_test.jsonl --year 2026

Run it after arrange. Only instances that were graded as public there are read. The grade was
given for the title and the summary, so the prompt here asks for the same care with every
single message.

The model answers with the numbers of the messages, and the texts are copied from the chat, so
it cannot change or invent a quote. The one thing it writes is what a picture showed, since the
pictures themselves are not in the export. When several people say the same thing one after
another, the model picks the first and the others are added here.

Output: replays<tag>.json, instance id -> lines (see ReplayLine in frontend/src/types/topics.ts),
and replays<tag>.html, which shows them inside the whole conversation. Take out by hand what
should not be shown, then run export. Every answer is saved in replays<tag>/, so running this
again asks nothing twice, but it does write replays<tag>.json anew.

This sends the text of those conversations, with aliases for the speakers, to the provider of
the model, cleaned in the same way as for `split`.
"""

from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from analysis.pipeline.io import write_json
from analysis.topic_eval.dataset import Chat, load_chat, mask_personal_data
from analysis.topic_eval.run import DEFAULT_CONFIG, load_keys, load_models, missing_keys
from analysis.topic_eval.schema import INTEGER, TEXT, record, rows
from analysis.topic_llm.publish import OPEN
from analysis.topic_llm.storylines import DATA_NOTE, Builder, Problems, dicts, text, usage_text

BATCH_CHARACTERS = 12_000
MIN_MESSAGES, MIN_PEOPLE = 5, 2  # shorter ones are told by their summary
ONE_IN = 6  # instances of a request for each replay; without a limit the models take half of them
MAX_LINES = 10
MAX_TEXT = 150  # characters of a message that still reads as a bubble
MAX_IMAGE = 20
ECHO_PEOPLE = 3  # as many have to say the same for a pile
QUOTE_LENGTH = 60

PICTURE = "<图片"
_re_at = re.compile(r"<AT (\d+)>")
_re_leading_at = re.compile(r"^\s*<AT (\d+)>\s*")
_re_ws = re.compile(r"\s+")
_re_sound = re.compile(r"\W+")

PROMPT = f"""\
一个 QQ 群要做年度回顾。时间线上的每个聊天片段已经有了标题和摘要，你负责挑出值得把聊天原文摆出来的片段，以及摆哪几条。页面会照 QQ 的样子显示这几条消息，读者就是群友自己。

输入是若干个片段。每个片段先是一行"## 片段编号 标题 | 摘要"，然后每行一条消息：
消息编号 | 时间 | 发言人 | 内容
"↩编号"表示回复那条消息。{DATA_NOTE}

先看这个片段值不值得：
- 判断办法：想象群友一年后翻到这几条，会不会笑出来、心里一动，或者一下想起当时的样子。让人有感觉的是说话的方式：意外的宣布、接得妙的话、一本正经的胡说、突然真诚的一句。
- 原文只是在交换信息、讨论问题，把摘要的内容又说了一遍，就不要摆。
- 名额很少，每批开头会写最多选几段。把这一批的片段放在一起比，只留最好的，从好到差排列。不够好就少选，不必用完名额。

值得的，再选消息：
- 选 1 到 {MAX_LINES} 条，越少越好。只看这几条就要能懂：先是引出话头的那句，中间留推动它的，停在最有意思的那句，不要拖到气氛散掉之后。
- 选完再逐条试着删掉：删了照样看得懂、一样有意思，就删。
- 旁边同时在聊的别的事、重复的附和，都不选。
- 几个人接连说同一句话时，只选第一条，其余的程序会叠上去。
- 图片只有文字描述，读者看不到原图。没有它也看得懂就不选；非选不可的，在 images 里用不超过 15 个字说清画面，只写看得见的内容。
- 超过 {MAX_TEXT} 字的长消息不选。

这些消息不选，片段因此讲不通的，整个跳过：
- 暴露群友的隐私，或者会给群友惹上麻烦。标题和摘要已经检查过，原文没有，所以要逐条看，尤其是能让外人对上真人的姓名、单位、住址，以及收入和身体数据；
- 当事人或别的群友看到会难过、难堪，或者只有骂人的话。当事人自己拿来开玩笑的，一般就是不介意。

只输出 JSON，没有值得的就写空列表。lines 按时间顺序，images 只写选中的图片消息：
{{"replays": [{{"n": 3, "lines": [41, 43, 47], "images": [{{"n": 43, "text": "一只猫捂着脸"}}]}}]}}"""

SCHEMA = record({"replays": rows(record({"n": INTEGER, "lines": rows(INTEGER), "images": rows(record({"n": INTEGER, "text": TEXT}))}))})


def sound(content: str) -> str:
    """What a message says, without the punctuation, to notice when others repeat it."""
    content = _re_leading_at.sub("", content)
    return _re_sound.sub("", content).lower() if PICTURE not in content else ""


class Transcript:
    """The messages of the instances, for the model and for the page."""

    def __init__(self, chat: Chat) -> None:
        self.chat = chat
        self.by_seq: Dict[int, List[Dict[str, Any]]] = {}
        for m in chat.messages:
            self.by_seq.setdefault(m["seq"], []).append(m)
        # Mentions only carry the number, so the name is the one that person had by then
        self.names: Dict[Tuple[int, str], str] = {}
        current = dict(chat.nicknames)
        for m in chat.messages:
            current[int(m["sender_qq"])] = m.get("sender_nickname") or current[int(m["sender_qq"])]
            for uid in _re_at.findall(m.get("content") or ""):
                self.names[(m["seq"], uid)] = current.get(int(uid), "某人")

    def messages(self, inst: Dict[str, Any]) -> List[Dict[str, Any]]:
        """In time order. A seq that was used twice counts only where it falls into the instance."""
        found = [m for s in inst["messages"] for m in self.by_seq.get(s, [])
                 if inst["start"] <= str(m["timestamp"]) <= inst["end"]]
        return sorted(found, key=lambda m: str(m["timestamp"]))

    def shown(self, m: Dict[str, Any]) -> str:
        """The text as it stands in the bubble: no pictures, no links, names in place of numbers."""
        content = m.get("content") or ""
        quoted, leading = self.chat.quoted(m), _re_leading_at.match(content)
        if quoted is not None and leading and int(leading.group(1)) == int(quoted["sender_qq"]):
            content = content[leading.end():]
        content = _re_at.sub(lambda a: f"@{self.names.get((m['seq'], a.group(1)), '某人')} ", content)
        content = mask_personal_data(content).replace("<图片>", "")
        content = re.sub(r"<链接: [^>]*>", "<链接>", content)
        content = _re_ws.sub(" ", content).strip()
        return content or {"red_packet": "<红包>", "video": "<视频>"}.get(m.get("msg_type", ""), "")

    def line(self, m: Dict[str, Any], image: str = "") -> Dict[str, Any]:
        out = {"uid": int(m["sender_qq"]), "name": m.get("sender_nickname") or "", "time": str(m["timestamp"]), "text": self.shown(m)}
        quoted = self.chat.quoted(m)
        if image:
            out["image"] = image
        if quoted is not None:
            words = self.shown(quoted) or "<图片>"
            out["quote"] = {"name": quoted.get("sender_nickname") or "", "text": words[:QUOTE_LENGTH] + ("…" if len(words) > QUOTE_LENGTH else "")}
        return out


def build_lines(script: Transcript, messages: List[Dict[str, Any]], picked: List[int], images: Dict[int, str]) -> List[Dict[str, Any]]:
    """The lines of a replay. `picked` are positions in `messages`."""
    said: Dict[str, List[int]] = {}
    for at, m in enumerate(messages):
        if words := sound(m.get("content") or ""):
            said.setdefault(words, []).append(at)
    out, done = [], set()
    before: Optional[Dict[str, Any]] = None
    for at in sorted(set(picked)):
        if at in done:
            continue
        m = messages[at]
        line = script.line(m, images.get(at, ""))
        quoted = script.chat.quoted(m)
        if quoted is not None and before is quoted:
            line.pop("quote")  # it stands right above
        same = [i for i in said.get(sound(m.get("content") or ""), []) if i >= at]
        people = {int(messages[i]["sender_qq"]): i for i in reversed(same)}
        if len(people) >= ECHO_PEOPLE:
            line["echo"] = [{k: v for k, v in script.line(messages[i]).items() if k in ("uid", "name", "time")}
                            for i in sorted(people.values()) if i != at]
            done.update(same)
        out.append(line)
        before = m
    return out


def write_review(path: Path, rows: List[Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]], script: Transcript) -> None:
    e = html.escape
    parts = []
    for inst, lines, messages in rows:
        shown = {x["time"] + str(x["uid"]) for line in lines for x in [line, *line.get("echo", [])]}
        bubbles = "".join(
            f"<p><small>{e(x['time'][5:16])} {e(x['name'])}</small><br>"
            + (f"<q>{e(x['quote']['name'])}：{e(x['quote']['text'])}</q><br>" if x.get("quote") else "")
            + (f"<b>{e(x['text'])}</b>" if x["text"] else "") + (f" <i>图片：{e(x['image'])}</i>" if x.get("image") else "")
            + (f" <small>＋{len(x['echo'])} 人</small>" if x.get("echo") else "") + "</p>" for x in lines)
        whole = "".join(f"<li{' class=on' if str(m['timestamp']) + str(m['sender_qq']) in shown else ''}>{e(str(m['timestamp'])[11:16])} "
                        f"{e(m.get('sender_nickname') or '')}：{e(script.shown(m) or '<图片>')}</li>" for m in messages)
        parts.append(f"<section><small>{e(inst['id'])}</small><h2>{e(inst['title'])}</h2><p class=s>{e(inst['summary'])}</p>{bubbles}"
                     f"<details><summary>全部 {len(messages)} 条</summary><ol>{whole}</ol></details></section>")
    path.write_text(f"""<!doctype html><meta charset="utf-8"><title>原话回放</title><style>
body{{font:15px/1.6 system-ui;max-width:760px;margin:24px auto;padding:0 16px;color:#222}}section{{border-top:1px solid #ccc;padding:12px 0}}
h2{{font-size:18px;margin:0}}.s,small,q{{color:#777}}p{{margin:6px 0}}li{{color:#777}}li.on{{color:#111;font-weight:600}}b{{font-weight:600}}
</style><h1>原话回放，{len(rows)} 段</h1>{"".join(parts)}""", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Pick the messages that the timeline replays as chat bubbles")
    ap.add_argument("--dir", required=True, help="Directory with instances.json and the published file")
    ap.add_argument("--input", required=True, help="The chat that was split")
    ap.add_argument("--year", type=int, help="Same as for split")
    ap.add_argument("--published", default="published.json", help="Name of the published file in --dir")
    ap.add_argument("--model", default="deepseek-v4.1-flash-low", help="Name from models.toml")
    ap.add_argument("--select", nargs="+", metavar="ID", help="Only these instances")
    ap.add_argument("--limit", type=int, help="Only the first N requests, spread over the year, to try it out")
    ap.add_argument("--dry-run", action="store_true", help="Only say how much would be sent")
    ap.add_argument("--tag", default="", help="Suffix of the output names")
    ap.add_argument("--workers", type=int, default=20, help="Parallel requests")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = ap.parse_args()

    out = Path(args.dir)

    def read(name: str) -> Any:
        return json.loads((out / name).read_text(encoding="utf-8"))

    levels = read(args.published)["levels"]
    chat = load_chat(args.input, args.year, out / "speakers.json")
    script = Transcript(chat)
    instances = [i for i in read("instances.json") if levels.get(i["id"], {}).get("level") == OPEN
                 and (not args.select or i["id"] in args.select)
                 and len(i["messages"]) >= MIN_MESSAGES and len(i["speakers"]) >= MIN_PEOPLE]

    # Each request numbers its own messages from 1
    batches: List[Dict[str, Any]] = []
    size = 0
    for n, inst in enumerate(instances):
        messages = script.messages(inst)
        texts = [chat.render(m) for m in messages]
        length = sum(len(t) + 20 for t in texts)
        if not batches or size + length > BATCH_CHARACTERS:
            batches.append({"numbers": {}, "home": {}, "lines": []})
            size = 0
        batch, size = batches[-1], size + length
        batch["home"][n] = messages
        batch["lines"].append(f"\n## {n} {inst['title']} | {inst['summary']}")
        first = len(batch["numbers"]) + 1
        number = {m["seq"]: first + at for at, m in enumerate(messages)}
        for at, (m, words) in enumerate(zip(messages, texts)):
            batch["numbers"][first + at] = (n, at)
            quoted = chat.quoted(m)
            reply = f"↩{number[quoted['seq']]} " if quoted is not None and quoted["seq"] in number else ""
            batch["lines"].append(f"{first + at} | {str(m['timestamp'])[11:16]} | {chat.speakers[int(m['sender_qq'])]} | {reply}{words}")
    if args.limit and args.limit < len(batches):
        batches = [batches[i * len(batches) // args.limit] for i in range(args.limit)]
    asked = sum(len(b["home"]) for b in batches)
    print(f"[plan] {asked} instances in {len(batches)} requests, {sum(len(x) for b in batches for x in b['lines']):,} characters")
    if args.dry_run:
        return

    def most(batch: Dict[str, Any]) -> int:
        return max(1, round(len(batch["home"]) / ONE_IN))

    def picks(raw: Dict[str, Any]) -> Tuple[Optional[int], List[int], Dict[int, str]]:
        n = int(raw["n"]) if str(raw.get("n")).isdigit() else None
        lines = [int(x) for x in raw.get("lines") or [] if str(x).isdigit()]
        images = {int(i["n"]): text(i, "text") for i in dicts(raw.get("images")) if str(i.get("n")).isdigit()}
        return n, lines, images

    def problems(batch: Dict[str, Any]) -> Problems:
        def check(answer: Dict[str, Any]) -> Tuple[List[str], List[str]]:
            if not isinstance(answer.get("replays"), list):
                return ["缺少 replays 列表"], []
            unusable, poor = [], []
            if len(dicts(answer["replays"])) > most(batch):
                poor.append(f"最多选 {most(batch)} 段，只留最好的")
            for raw in dicts(answer["replays"]):
                n, lines, images = picks(raw)
                name = f"片段 {text(raw, 'n')}"
                if n not in batch["home"] or not lines or any(batch["numbers"].get(x, (None,))[0] != n for x in lines):
                    unusable.append(f"{name}：lines 只能写这个片段里的消息编号，至少一条")
                    continue
                if len(lines) > MAX_LINES:
                    poor.append(f"{name}：最多选 {MAX_LINES} 条")
                for x in lines:
                    m = batch["home"][n][batch["numbers"][x][1]]
                    if len(script.shown(m)) > MAX_TEXT:
                        poor.append(f"{name}：消息 {x} 太长，不选它，讲不通就跳过整个片段")
                    if "<图片" in (m.get("content") or "") and not images.get(x) and not script.shown(m):
                        unusable.append(f"{name}：消息 {x} 是图片，要在 images 里写出画面，或者不选")
                poor += [f"{name}：图片 {k} 的说明不超过 15 个字" for k, v in images.items() if len(v) > MAX_IMAGE]
            return unusable, poor
        return check

    model = load_models(args.config)[args.model]
    keys = load_keys(args.config.with_name("keys.toml"))
    if missing_keys([model], keys):
        raise SystemExit(f"No API key for {model['provider']}")
    builder = Builder(model, keys.get(model["provider"], "none"), instances, out / f"replays{args.tag}", args.workers)
    names = [f"{next(iter(b['home'])):05d}_{len(b['home'])}" for b in batches]
    answers = builder.ask_all("pick", PROMPT, [(name, f"这一批有 {len(b['home'])} 段，最多选 {most(b)} 段。\n" + "\n".join(b["lines"])) for name, b in zip(names, batches)],
                              SCHEMA, [problems(b) for b in batches])

    replays, review = {}, []
    for batch, answer in zip(batches, answers):
        for raw in dicts(answer.get("replays"))[:most(batch)]:
            n, lines, images = picks(raw)
            messages = batch["home"][n]
            kept = [x for x in lines if len(script.shown(messages[batch["numbers"][x][1]])) <= MAX_TEXT]
            at = {x: batch["numbers"][x][1] for x in kept}
            built = build_lines(script, messages, list(at.values()),
                                {at[x]: v for x, v in images.items() if x in at and "<图片" in (messages[at[x]].get("content") or "")})
            built = [line for line in built if line["text"] or line.get("image")]
            if built:
                replays[instances[n]["id"]] = built
                review.append((instances[n], built, messages))
    write_json(str(out / f"replays{args.tag}.json"), replays)
    review.sort(key=lambda r: r[0]["start"])
    write_review(out / f"replays{args.tag}.html", review, script)
    print(f"[done] {len(replays)} of {asked} instances are replayed, {sum(len(x) for x in replays.values())} lines; "
          f"{usage_text(builder.calls, model)} -> {out}/replays{args.tag}.html")


if __name__ == "__main__":
    main()

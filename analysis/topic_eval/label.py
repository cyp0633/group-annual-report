#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Label message pairs by hand: are these two messages about the same thing?

    uv run -m analysis.topic_eval.label

Opens a local page (nothing leaves this computer) and saves every answer at once to
labels.json. The questions depend only on the dataset, not on any model, so they can be
answered before the models have run, and new models are scored with the same labels.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

from analysis.pipeline.io import write_json
from analysis.topic_eval.dataset import DEFAULT_OUT, load_dataset

ANSWERS = ("same", "different", "unsure")

# Each question asks about one message at every one of these distances. Near pairs are
# mostly about the same thing and far ones mostly not, so both kinds are covered.
DISTANCE_RANGES = ((1, 3), (4, 10), (11, 25), (26, 60))

# Nobody can tell what a shorter message is about, so it is not asked about.
MIN_TEXT_CHARS = 5

_re_placeholder = re.compile(r"<[^<>]*>")

# labels.json: {seq of the question's message: {seq of the other message: answer}}
Labels = Dict[str, Dict[str, str]]


def labels_path(out_dir: str) -> Path:
    return Path(out_dir) / "labels.json"


def load_labels(out_dir: str) -> Labels:
    path = labels_path(out_dir)
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_questions(chunks: List[Dict[str, Any]], per_chunk: int) -> List[Dict[str, Any]]:
    """
    Random questions as {chunk: index, message: id, others: [ids]}.

    They are ordered in rounds over all chunks, so that stopping early still covers the
    whole dataset. A larger `per_chunk` only adds questions at the end.
    """
    by_chunk = []
    for index, chunk in enumerate(chunks):
        rng = random.Random(chunk["id"])
        usable = [
            m["id"] for m in chunk["messages"]
            if len(_re_placeholder.sub("", m["text"]).strip()) >= MIN_TEXT_CHARS
        ]
        rng.shuffle(usable)
        questions = []
        for message in usable[:per_chunk]:
            others = []
            for low, high in DISTANCE_RANGES:
                candidates = [i for i in usable if low <= abs(i - message) <= high]
                if candidates:
                    others.append(rng.choice(sorted(candidates)))
            questions.append({"chunk": index, "message": message, "others": others})
        by_chunk.append(questions)
    return [qs[i] for i in range(per_chunk) for qs in by_chunk if i < len(qs)]


def page_data(dataset: Dict[str, Any], speakers: Dict[str, Any], questions: List[Dict[str, Any]],
              labels: Labels) -> Dict[str, Any]:
    chunks = []
    for chunk in dataset["chunks"]:
        quoted = dict(chunk["replies"])
        chunks.append([
            {
                "id": m["id"],
                "seq": m["seq"],
                "time": m["time"][5:16].replace("T", " "),
                "speaker": speakers.get(m["speaker"], {}).get("nickname") or m["speaker"],
                "text": m["text"],
                # Replies help to label correctly.
                "quoted": quoted.get(m["id"]),
            }
            for m in chunk["messages"]
        ])
    return {"chunks": chunks, "questions": questions, "labels": labels}


PAGE = """<!DOCTYPE html>
<html lang="zh"><meta charset="utf-8"><title>话题标注</title>
<style>
:root { color-scheme: light; }
body { font: 15px/1.5 system-ui, sans-serif; margin: 0; color: #222; background: #fff; }
header { position: sticky; top: 0; background: #fff; border-bottom: 1px solid #ccc; padding: 10px 20px; }
main { padding: 10px 20px 60vh; max-width: 900px; }
h1 { font-size: 16px; margin: 0 0 4px; }
p { margin: 4px 0; }
button { font: inherit; padding: 4px 14px; margin-right: 8px; cursor: pointer; }
.hint, .meta { color: #666; font-size: 13px; }
.msg { padding: 3px 8px; border-left: 4px solid transparent; overflow-wrap: anywhere; }
.a { background: #fff3c4; border-color: #e0a800; }
.b { background: #d8ebff; border-color: #2f7fd1; }
.tag { font-weight: 600; }
</style>
<header>
  <h1>黄色和蓝色这两条，是在聊同一件事吗？ <span id="progress" class="meta"></span></h1>
  <p class="hint">聊着聊着换成了另一件事，就算不同；中间隔了别的话题、后来又接着聊，仍算相同。只是同一个大类（比如都在聊游戏）不算相同。</p>
  <div id="a" class="msg a"></div>
  <div id="b" class="msg b"></div>
  <p>
    <button data-answer="same">1 是</button>
    <button data-answer="different">2 不是</button>
    <button data-answer="unsure">3 看不准</button>
    <button id="back">← 上一题</button>
    <span id="state" class="meta"></span>
  </p>
</header>
<main id="chat"></main>
<script id="data" type="application/json">__DATA__</script>
<script>
const data = JSON.parse(document.getElementById("data").textContent);
const names = { same: "是", different: "不是", unsure: "看不准" };
const $ = id => document.getElementById(id);
const pairs = data.questions.flatMap(q => {
  const chunk = data.chunks[q.chunk];
  return q.others.map(other => ({ chunk: q.chunk, a: chunk[q.message - 1], b: chunk[other - 1] }));
});
const answerOf = p => (data.labels[p.a.seq] || {})[p.b.seq];
let current = pairs.findIndex(p => !answerOf(p));
if (current < 0) current = pairs.length;
let shownChunk = null, saving = false;

function fill(node, m, tag) {
  node.replaceChildren();
  const add = (text, cls) => {
    const span = document.createElement("span");
    span.textContent = text;
    if (cls) span.className = cls;
    node.append(span);
  };
  add(`${m.id} ${m.time} `, "meta");
  if (tag) add(`${tag} `, "tag");
  add(`${m.speaker}: `, "tag");
  if (m.quoted) add(`↩ 回复 ${m.quoted} `, "meta");
  add(m.text);
}

function show() {
  const done = pairs.filter(answerOf).length;
  $("progress").textContent = `已完成 ${done} / ${pairs.length}`;
  const finished = current >= pairs.length;
  document.querySelectorAll("[data-answer]").forEach(b => { b.disabled = finished; });
  $("back").disabled = current === 0;
  if (finished) {
    $("a").textContent = "全部标完了，可以关闭页面。";
    $("b").textContent = "";
    $("state").textContent = "";
    $("chat").replaceChildren();
    shownChunk = null;
    return;
  }
  const pair = pairs[current];
  if (shownChunk !== pair.chunk) {
    $("chat").replaceChildren(...data.chunks[pair.chunk].map(m => {
      const div = document.createElement("div");
      div.id = `m${m.id}`;
      div.className = "msg";
      fill(div, m);
      return div;
    }));
    shownChunk = pair.chunk;
  }
  document.querySelectorAll("#chat .msg").forEach(div => { div.className = "msg"; });
  $(`m${pair.a.id}`).classList.add("a");
  $(`m${pair.b.id}`).classList.add("b");
  fill($("a"), pair.a, "黄");
  fill($("b"), pair.b, "蓝");
  const old = answerOf(pair);
  $("state").textContent = old ? `之前选的是：${names[old]}` : "";
  // Start reading at the earlier of the two messages, just below the header.
  const first = $(`m${Math.min(pair.a.id, pair.b.id)}`);
  const top = first.getBoundingClientRect().top + scrollY - document.querySelector("header").offsetHeight - 90;
  scrollTo({ top });
}

async function answer(value) {
  if (saving || current >= pairs.length) return;
  saving = true;
  const { a, b } = pairs[current];
  try {
    const response = await fetch("/answer", {
      method: "POST",
      body: JSON.stringify({ message: a.seq, other: b.seq, answer: value }),
    });
    if (!response.ok) throw new Error(response.status);
    (data.labels[a.seq] ||= {})[b.seq] = value;
    current += 1;
    show();
  } catch (error) {
    $("state").textContent = `没有保存成功，请确认标注程序还在运行（${error.message}）`;
  } finally {
    saving = false;
  }
}

function back() {
  if (current > 0) { current -= 1; show(); }
}

document.querySelectorAll("[data-answer]").forEach(b => b.addEventListener("click", () => answer(b.dataset.answer)));
$("back").addEventListener("click", back);
addEventListener("keydown", event => {
  if (event.repeat || event.ctrlKey || event.metaKey || event.altKey) return;
  const value = { 1: "same", 2: "different", 3: "unsure" }[event.key];
  if (value) answer(value);
  else if (event.key === "ArrowLeft" || event.key === "Backspace") { event.preventDefault(); back(); }
});
show();
</script></html>
"""


def render_page(data: Dict[str, Any]) -> bytes:
    # Escaping "<" keeps chat text from closing the script element.
    return PAGE.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")).encode("utf-8")


def make_handler(dataset: Dict[str, Any], speakers: Dict[str, Any], questions: List[Dict[str, Any]], out_dir: str):
    labels = load_labels(out_dir)
    lock = threading.Lock()
    path = labels_path(out_dir)

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status: int, body: bytes = b"") -> None:
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path != "/":
                return self.respond(404)
            with lock:
                body = render_page(page_data(dataset, speakers, questions, labels))
            self.respond(200, body)

        def do_POST(self) -> None:
            record = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path != "/answer" or record["answer"] not in ANSWERS:
                return self.respond(400)
            with lock:
                labels.setdefault(str(record["message"]), {})[str(record["other"])] = record["answer"]
                # Replace the file in one step, so that a crash cannot leave half of it.
                temporary = path.with_suffix(".tmp")
                write_json(str(temporary), labels)
                os.replace(temporary, path)
            self.respond(204)

        def log_message(self, *args: Any) -> None:
            pass

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="Label message pairs for the topic evaluation in the browser")
    ap.add_argument("--out", default=DEFAULT_OUT, help="Directory with dataset.json; answers go to labels.json")
    ap.add_argument("--per-chunk", type=int, default=3, help="Questions per chunk, about 4 message pairs each")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    dataset = load_dataset(args.out)
    speakers_path = Path(args.out) / "speakers.json"
    speakers = json.loads(speakers_path.read_text(encoding="utf-8")) if speakers_path.exists() else {}
    questions = build_questions(dataset["chunks"], args.per_chunk)

    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(dataset, speakers, questions, args.out))
    print(f"{sum(len(q['others']) for q in questions)} pairs to label at http://localhost:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\n[done] {labels_path(args.out)}")


if __name__ == "__main__":
    main()

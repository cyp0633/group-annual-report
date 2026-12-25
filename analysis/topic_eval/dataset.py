#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Build the evaluation dataset: cleaned chunks of chat, as the models get to see them.

Every message is shown in full, images with their whole description and OCR text, and a
reply points to the message it quotes. The scores come from the hand-made labels.

    uv run -m analysis.topic_eval.dataset --input raw_test.jsonl --year 2026
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from analysis.pipeline.chatlab import is_chatlab_file
from analysis.pipeline.io import ensure_dir, is_withdrawn, load_messages, parse_ts, write_json

DEFAULT_OUT = "analysis/out_topic_eval"

# How much of a quoted message from an earlier chunk is shown with the reply.
MAX_QUOTE_CHARS = 50

# Messages without any text of their own still take part in the conversation.
EMPTY_MESSAGE_LABELS = {"video": "<视频>", "red_packet": "<红包>", "call": "<通话>"}

_re_at = re.compile(r"<AT (\d+)>")
_re_leading_at = re.compile(r"^\s*<AT (\d+)>\s*")
_re_url = re.compile(r"https?://([^/\s?#]+)[^\s\u4e00-\u9fff]*")
_re_email = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_re_long_number = re.compile(r"(?<!\d)\d{7,}(?!\d)")  # phone, QQ, ID card, order numbers
_re_ws = re.compile(r"\s+")


def split_chunks(times: List[datetime], max_messages: int) -> List[Tuple[int, int]]:
    """
    Split a message list into [start, end) ranges of at most `max_messages`.

    Each cut is made at the longest silence in the second half of the allowed range.
    """
    chunks = []
    start = 0
    while len(times) - start > max_messages:
        candidates = range(start + max_messages // 2, start + max_messages + 1)
        cut = max(candidates, key=lambda i: times[i] - times[i - 1])
        chunks.append((start, cut))
        start = cut
    chunks.append((start, len(times)))
    return chunks


def load_captions(path: str) -> Dict[Tuple[int, int], List[str]]:
    """
    Image descriptions and OCR text from a ChatLab export, as (seq, sender_qq) -> one text
    per image.

    load_messages() leaves them out on purpose, so they are read separately here and
    stay recognisable as <图片: ...> in the model input.
    """
    captions: Dict[Tuple[int, int], List[str]] = {}
    if not is_chatlab_file(path):
        return captions
    with open(path, "r", encoding="utf-8-sig") as f:
        for line in f:
            if '"altText"' not in line and '"ocrText"' not in line:
                continue
            rec = json.loads(line)
            seq, sender = rec.get("qq", {}).get("seq"), str(rec.get("sender"))
            if not seq or not sender.isdigit():
                continue
            texts = []
            for e in rec["qq"].get("elements") or []:
                if e.get("kind") != "image":
                    continue
                text = (e.get("altText") or "").strip()
                ocr = " ".join(e.get("ocrText") or []).strip()
                texts.append(" ".join(x for x in (text, f"图中文字: {ocr}" if ocr else "") if x))
            captions[(int(seq), int(sender))] = texts
    return captions


def mask_personal_data(text: str) -> str:
    text = _re_email.sub("<邮箱>", text)
    text = _re_url.sub(r"<链接: \1>", text)
    return _re_long_number.sub("<号码>", text)


def clean_text(msg: Dict[str, Any], speakers: Dict[int, str], captions: List[str], replied_to: Optional[int]) -> str:
    """Render one message for the model, without personal data."""
    text = msg.get("content") or ""
    # QQ puts "@author" in front of a reply by itself; the prompt marks replies anyway.
    leading = _re_leading_at.match(text)
    if leading and replied_to == int(leading.group(1)):
        text = text[leading.end():]
    text = _re_at.sub(lambda m: f"@{speakers.get(int(m.group(1)), '某人')}", text)
    text = mask_personal_data(text)
    for caption in captions:
        # Brackets inside, including the masks, would end the <图片: ...> placeholder early.
        caption = mask_personal_data(caption).replace("<", "＜").replace(">", "＞")
        if caption:
            text = text.replace("<图片>", f"<图片: {caption}>", 1)
        else:
            text = text.replace("<图片>", "<图片 >", 1)  # skip it, keep the order of the rest
    text = text.replace("<图片 >", "<图片>")
    text = _re_ws.sub(" ", text).strip()
    return text or EMPTY_MESSAGE_LABELS.get(msg.get("msg_type", ""), "<空消息>")


@dataclass
class Chat:
    """The messages people sent, and what is needed to render them for a model."""

    messages: List[Dict[str, Any]]
    speakers: Dict[int, str]  # QQ number -> alias, see `give_aliases`
    nicknames: Dict[int, str]
    quotable: Dict[int, Dict[str, Any]]  # seq -> message, for seqs that were used only once
    captions: Dict[Tuple[int, int], List[str]]

    def quoted(self, m: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """The message that `m` replies to, if it is known."""
        return self.quotable.get(m.get("quote_seq") or m.get("reply_seq"))

    def render(self, m: Dict[str, Any]) -> str:
        sender = int(m["sender_qq"])
        quoted = self.quoted(m)
        return clean_text(m, self.speakers, self.captions.get((m["seq"], sender), []),
                          int(quoted["sender_qq"]) if quoted else None)

    def ranges(self, max_messages: int) -> List[Tuple[int, int]]:
        return split_chunks([parse_ts(m["timestamp"]) for m in self.messages], max_messages)

    def speaker_table(self) -> Dict[str, Any]:
        """Maps the aliases back to people; it must stay local."""
        return {alias: {"qq": qq, "nickname": self.nicknames.get(qq, "")} for qq, alias in self.speakers.items()}


def give_aliases(messages: List[Dict[str, Any]], known: Optional[Path] = None) -> Dict[int, str]:
    """
    {QQ number: alias}, U1 for whoever sent the most messages.

    `known` is the speakers.json of an earlier run. Everybody in it keeps their alias and new
    people get the next numbers: the aliases are in every request, so a changed rank would
    make all saved answers useless.
    """
    out = {}
    if known and known.exists():
        out = {int(who["qq"]): alias for alias, who in json.loads(known.read_text(encoding="utf-8")).items()}
    last = max((int(alias[1:]) for alias in out.values()), default=0)
    ranked = [qq for qq, _ in Counter(int(m["sender_qq"]) for m in messages).most_common()]
    out |= {qq: f"U{i}" for i, qq in enumerate((qq for qq in ranked if qq not in out), last + 1)}
    return out


def load_chat(path: str, year: Optional[int], known: Optional[Path] = None) -> Chat:
    """`known` is a speakers.json whose aliases stay as they are."""
    _, messages = load_messages(path, year=year)
    # Keep what people sent; leave out system notices and whatever the sender took back.
    messages = [
        m for m in messages
        if m.get("sender_qq") and m.get("msg_type") != "system" and not is_withdrawn(m)
    ]
    # A seq that was used twice cannot tell which message was quoted.
    seq_counts = Counter(m["seq"] for m in messages)
    return Chat(
        messages=messages,
        speakers=give_aliases(messages, known),
        nicknames={int(m["sender_qq"]): m.get("sender_nickname", "") for m in messages},
        quotable={m["seq"]: m for m in messages if seq_counts[m["seq"]] == 1},
        captions=load_captions(path),
    )


def _rows(chat: Chat, start: int, end: int, context_id: Optional[Dict[int, int]] = None) -> Tuple[
        List[Dict[str, Any]], List[List[int]]]:
    """
    Messages [start, end) as the model sees them, plus the reply pairs among them.

    A reply has `reply_to`, the id of the quoted message, `reply_to_context`, the id of a
    quoted message in `context_id` (seq -> id), or `reply_to_earlier`, the speaker and start
    of a quoted message from before.
    """
    rows, replies = [], []
    local_id: Dict[int, int] = {}
    for i, m in enumerate(chat.messages[start:end], 1):
        row = {
            "id": i,
            "seq": m["seq"],
            "time": m["timestamp"],
            "speaker": chat.speakers[int(m["sender_qq"])],
            "text": chat.render(m),
        }
        quoted = chat.quoted(m)
        if quoted is not None and quoted["seq"] in local_id:
            row["reply_to"] = local_id[quoted["seq"]]
            replies.append([i, row["reply_to"]])
        elif quoted is not None and context_id and quoted["seq"] in context_id:
            row["reply_to_context"] = context_id[quoted["seq"]]
        elif quoted is not None:
            text = chat.render(quoted)
            if len(text) > MAX_QUOTE_CHARS:
                text = text[:MAX_QUOTE_CHARS] + "…"
            row["reply_to_earlier"] = f"{chat.speakers[int(quoted['sender_qq'])]}: {text}"
        rows.append(row)
        local_id[m["seq"]] = i
    return rows, replies


def build_chunk(chat: Chat, start: int, end: int, context: Optional[int] = None) -> Dict[str, Any]:
    """
    Messages [start, end) as the model sees them, plus the reply pairs among them.

    With `context`, the chunk also gets up to that many messages from just before it, shown
    read-only, which selects the second prompt (see threads.py). `start` and `end` are the
    positions in the whole chat, so a context message can be found in the chunk before.
    """
    chunk: Dict[str, Any] = {}
    context_id = None
    if context is not None:
        rows, _ = _rows(chat, max(0, start - context), start)
        chunk["context"] = rows
        context_id = {r["seq"]: r["id"] for r in rows}
    rows, replies = _rows(chat, start, end, context_id)
    return {
        "id": f"{rows[0]['time'][:10].replace('-', '')}-{rows[0]['seq']}",
        "start": start,
        "end": end,
        "messages": rows,
        "replies": replies,
        **chunk,
    }


def build_dataset(
    path: str,
    year: Optional[int],
    n_chunks: int,
    max_messages: int,
    seed: int,
    context: Optional[int] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Return (dataset, speakers). `speakers` maps the aliases back and must stay local."""
    chat = load_chat(path, year)
    ranges = chat.ranges(max_messages)
    # Only the last range can be shorter than half a chunk.
    eligible = [r for r in ranges if r[1] - r[0] >= max_messages // 2]
    if n_chunks < len(eligible):
        eligible = sorted(random.Random(seed).sample(eligible, n_chunks))

    dataset = {
        "year": year,
        "seed": seed,
        "max_messages": max_messages,
        "total_messages": len(chat.messages),
        "context": context,
        "chunks": [build_chunk(chat, start, end, context) for start, end in eligible],
    }
    return dataset, chat.speaker_table()


def load_dataset(out_dir: str) -> Dict[str, Any]:
    path = Path(out_dir) / "dataset.json"
    if not path.exists():
        raise SystemExit(f"{path} not found; run `python -m analysis.topic_eval.dataset` first")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the topic evaluation dataset")
    ap.add_argument("--input", required=True, help="Path to a ChatLab JSONL export or messages.json")
    ap.add_argument("--year", type=int, default=None, help="Only use messages sent in this year")
    ap.add_argument("--out", default=DEFAULT_OUT, help="Output directory")
    ap.add_argument("--chunks", type=int, default=20, help="Number of chunks to sample")
    ap.add_argument("--max-messages", type=int, default=300, help="Maximum messages per chunk")
    ap.add_argument("--seed", type=int, default=0, help="Random seed for sampling chunks")
    ap.add_argument("--context", type=int, default=None,
                    help="Show this many earlier messages before each chunk; uses the second prompt")
    args = ap.parse_args()

    dataset, speakers = build_dataset(args.input, args.year, args.chunks, args.max_messages, args.seed,
                                      args.context)
    ensure_dir(args.out)
    write_json(str(Path(args.out) / "dataset.json"), dataset)
    write_json(str(Path(args.out) / "speakers.json"), speakers)

    n_messages = sum(len(c["messages"]) for c in dataset["chunks"])
    n_replies = sum(len(c["replies"]) for c in dataset["chunks"])
    print(
        f"[done] {len(dataset['chunks'])} chunks, {n_messages} of {dataset['total_messages']} messages, "
        f"{n_replies} reply pairs -> {args.out}/dataset.json"
    )


if __name__ == "__main__":
    main()

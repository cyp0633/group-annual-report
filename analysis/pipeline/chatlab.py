#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Read ChatLab JSONL exports (generator: qq-chat-jsonl) as pipeline messages.

The export has one JSON record per line: a header, the members, then the messages.
This module converts it to the message dicts that extract/extract.py produces, so
the rest of the pipeline does not need to know which format it was given:

    seq, timestamp ("YYYY-mm-dd HH:MM:SS"), sender_qq, sender_nickname, content,
    msg_type, content_data, quote_seq, quote_text, withdrawn, withdrawn_after

and one that messages.json does not have: reaction_count, the emoji reactions (表情回应) a
message got. The export does not say who sent them.

`content` only ever holds what the sender typed plus short <...> placeholders.
File names, image descriptions (altText) and OCR text are deliberately left out, so
that they cannot leak into word clouds, keywords or embeddings.
"""

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterator, List, Optional, Tuple

# QQ timestamps are shown in Beijing time, whatever the timezone of this machine.
CST = timezone(timedelta(hours=8))

# Top-level `type` of records that are not chat messages.
TYPE_POKE = 22
TYPE_SYSTEM = 80
TYPE_RECALL = 81
TYPE_PLACEHOLDER = 99

# QQ's own account for service notices.
QQ_SERVICE_ACCOUNT = "10000"

SHARE_KINDS = {"card", "mini_program", "share", "contact", "location"}

_re_notice_seq = re.compile(r"(?:msgSeq|[?&]seq)=([0-9]+)")
_re_mail_suffix = re.compile(r"<[^<>\s]+@[^<>\s]+>$")
_re_title_prefix = re.compile(r"^【[^】]*】")


def is_chatlab_file(path: str) -> bool:
    """True if the file looks like a ChatLab JSONL export."""
    with open(path, "r", encoding="utf-8-sig") as f:
        first_line = f.read(4096).lstrip().split("\n", 1)[0]
    return first_line.startswith("{") and '"_type"' in first_line


def _iter_records(path: str) -> Iterator[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{line_no}: invalid JSON record: {e}") from e


def _sender_qq(sender: Any) -> int:
    """QQ number of a sender, or 0 for system notices (as in the old extractor)."""
    sender = str(sender or "")
    if sender.isdigit() and sender != QQ_SERVICE_ACCOUNT:
        return int(sender)
    return 0


def _nickname(rec: Dict[str, Any]) -> str:
    """Group nickname at the time of the message, falling back to the account name."""
    name = str(rec.get("groupNickname") or "").strip()
    # Part of the 2022-2023 history reads "【title】nickname(QQ)" or "nickname<mail>".
    suffix = f"({rec.get('sender')})"
    if name.endswith(suffix):
        name = _re_title_prefix.sub("", name[: -len(suffix)])
    name = _re_mail_suffix.sub("", name).strip()
    return name or str(rec.get("accountName") or "").strip()


def _render_inline(elements: List[Dict[str, Any]], uid_to_qq: Dict[str, int]) -> str:
    """Render text, mentions, emoji and images; everything else is ignored."""
    parts = []
    for e in elements:
        kind = e.get("kind")
        text = e.get("text") or ""
        if kind == "text":
            qq = uid_to_qq.get(e.get("mentionUid") or "")
            parts.append(f"<AT {qq}>" if qq else text)
        elif kind == "emoji":
            # Newer faces carry their name ("/捂脸"), older ones only an id.
            name = text.lstrip("/")
            parts.append(f"<表情: {name}>" if name else "<表情>")
        elif kind == "image":
            parts.append("<图片>")
    return "".join(parts)


def _convert_share(e: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    title = (e.get("title") or "").strip()
    desc = (e.get("description") or "").strip()
    # A mini program's title is only the app name; the shared item is the description.
    if e["kind"] == "mini_program" and desc:
        title = desc
    urls = e.get("urls") or []
    # The platform is derived from the URL in compute_media_stats.
    payload = {"title": title, "desc": desc, "url": urls[0] if urls else None}
    share = {"title": title, "app_msg": json.dumps(payload, ensure_ascii=False)}
    return (f"<分享: {title}>" if title else "<分享>"), share


def _convert_chat_message(
    rec: Dict[str, Any],
    uid_to_qq: Dict[str, int],
) -> Dict[str, Any]:
    """Fields derived from the message body: content, msg_type, content_data, quote_*."""
    elements = rec["qq"].get("elements")
    if not elements:
        # Plain text messages are exported without elements.
        return {"content": rec.get("content") or "", "msg_type": "text"}

    out: Dict[str, Any] = {}
    parts: List[str] = []
    data: Dict[str, Any] = {}
    msg_type = "text"

    for e in elements:
        kind = e.get("kind")
        if kind in ("text", "emoji", "image"):
            parts.append(_render_inline([e], uid_to_qq))
            if kind == "image" and msg_type == "text":
                msg_type = "image"
        elif kind == "reply":
            target = e.get("targetSeq") or rec["qq"].get("linkedGroupSeq")
            if target:
                out["quote_seq"] = int(target)
            quote_text = _render_inline(e.get("elements") or [], uid_to_qq)
            if quote_text:
                out["quote_text"] = quote_text
        elif kind == "file":
            name = e.get("name") or "未知文件"
            parts.append(f"<文件: {name}>")
            msg_type = "file"
            data["file"] = {"name": name, "size": e.get("sizeBytes") or 0}
        elif kind == "voice":
            duration = e.get("durationSeconds") or 0
            transcript = (e.get("transcript") or "").strip()
            label = f"语音 {duration}s" if duration else "语音"
            parts.append(f"<{label}: {transcript}>" if transcript else f"<{label}>")
            msg_type = "voice"
            data["voice"] = {"duration": duration, "text": transcript}
        elif kind == "forward":
            summary = (e.get("description") or e.get("title") or "[聊天记录]").strip()
            parts.append(f"<聊天记录: {summary}>")
            msg_type = "share"
            data["share"] = {"title": summary, "source": "chat_history"}
        elif kind in SHARE_KINDS:
            text, data["share"] = _convert_share(e)
            parts.append(text)
            msg_type = "share"
        elif msg_type == "text":
            # video, red_packet, call, ...: counted, but they have no text of their own.
            msg_type = kind

    content = "".join(parts)
    if not content and any(e.get("kind") == "reply" for e in elements):
        content = "<引用消息>"
    if msg_type == "text" and len({e.get("kind") for e in elements}) > 1:
        msg_type = "mixed"

    out["content"] = content
    out["msg_type"] = msg_type
    if data:
        out["content_data"] = data
    return out


def _featured_target_seq(tip_json: Optional[str]) -> Optional[int]:
    """seq of the message that a "设为精华消息" notice refers to."""
    if not tip_json:
        return None
    try:
        items = json.loads(tip_json).get("items") or []
    except (ValueError, AttributeError):
        items = []
    for item in items:
        param = item.get("param") if isinstance(item, dict) else None
        if isinstance(param, dict) and param.get("seq"):
            return int(param["seq"])
    match = _re_notice_seq.search(tip_json)
    return int(match.group(1)) if match else None


def _convert_notice(rec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert a system notice, poke or other record that nobody typed.

    Notices reuse the seq of a neighbouring chat message, so they are returned without
    one: otherwise they would shadow that message in every seq lookup. Their text goes
    to content_data only, which keeps it out of the text analysis.
    """
    element = next(iter(rec["qq"].get("elements") or []), {})
    text = element.get("text") or rec.get("content") or ""
    system: Dict[str, Any] = {"type": element.get("event") or "notice", "text": text}
    if "被设为了精华消息" in text:
        system = {
            "type": "featured_message",
            "target_seq": _featured_target_seq(element.get("tipJson")),
        }
    return {"content": "", "msg_type": "system", "content_data": {"system": system}}


def _is_withdraw_tip(notice: Dict[str, Any]) -> bool:
    text = notice["content_data"]["system"].get("text") or ""
    return "撤回" in text and "消息" in text


def load_chatlab(path: str, year: Optional[int] = None) -> Tuple[int, List[Dict[str, Any]]]:
    """
    Load a ChatLab JSONL export as (group_id, messages), sorted by time.

    With `year`, only messages sent in that year (Beijing time) are returned.
    """
    group_id = -1
    uid_to_qq: Dict[str, int] = {}
    messages: List[Dict[str, Any]] = []
    seq_to_sender: Dict[int, int] = {}
    recalls: Dict[int, Dict[str, Any]] = {}  # seq -> the row QQ leaves for a recalled message
    recalled_at: Dict[int, datetime] = {}  # seq -> when it was recalled, if a notice says so

    for rec in _iter_records(path):
        record_type = rec.get("_type")
        if record_type == "header":
            group_id = int(rec.get("meta", {}).get("groupId") or -1)
            continue
        if record_type == "member":
            uid = rec.get("qq", {}).get("uid")
            if uid and str(rec.get("platformId", "")).isdigit():
                uid_to_qq[uid] = int(rec["platformId"])
            continue
        # Placeholders are empty rows that QQ keeps locally next to a real message.
        if record_type != "message" or rec.get("type") == TYPE_PLACEHOLDER:
            continue

        sent_at = datetime.fromtimestamp(rec["timestamp"], CST).replace(tzinfo=None)
        in_range = year is None or sent_at.year == year
        raw_seq = rec["qq"].get("seq")
        seq = int(raw_seq) if raw_seq else None
        sender = _sender_qq(rec.get("sender"))
        msg: Dict[str, Any] = {"timestamp": sent_at.isoformat(sep=" ")}

        # Only notices come without a sender or a seq.
        if rec.get("type") in (TYPE_SYSTEM, TYPE_POKE) or not sender or seq is None:
            notice = _convert_notice(rec)
            if seq is not None and _is_withdraw_tip(notice):
                recalled_at[seq] = min(sent_at, recalled_at.get(seq, sent_at))
            if in_range:
                msg.update(sender_qq=0, sender_nickname="", **notice)
                messages.append(msg)
            continue

        seq_to_sender[seq] = sender
        if not in_range:
            continue
        msg.update(seq=seq, sender_qq=sender, sender_nickname=_nickname(rec))
        if rec.get("type") == TYPE_RECALL:
            msg.update(
                content="",
                msg_type="system",
                content_data={"system": {"type": "withdraw_notice", "target_seq": seq}},
            )
            recalls.setdefault(seq, msg)
        else:
            msg.update(_convert_chat_message(rec, uid_to_qq))
            reactions = sum(r.get("count") or 0 for r in rec["qq"].get("reactions") or [])
            if reactions:
                msg["reaction_count"] = reactions
            messages.append(msg)

    _merge_withdrawals(messages, recalls, recalled_at)
    _resolve_featured(messages, seq_to_sender)
    messages.sort(key=lambda m: (m["timestamp"], m.get("seq", 0)))
    return group_id, messages


def _merge_withdrawals(
    messages: List[Dict[str, Any]],
    recalls: Dict[int, Dict[str, Any]],
    recalled_at: Dict[int, datetime],
) -> None:
    """
    Mark withdrawn messages, adding recall rows only where the original is gone.

    A recall row has the seq and the send time of the original. If the client kept the
    original as well, both rows are the same message and must be counted once. The time
    of the recall is only known from a notice with the same seq, which not every export
    period has; without one `withdrawn` is set but `withdrawn_after` is not.
    """
    originals: Dict[int, List[Dict[str, Any]]] = {}
    for msg in messages:
        seq = msg.get("seq")
        if seq in recalls or seq in recalled_at:
            originals.setdefault(seq, []).append(msg)

    for seq, recall in recalls.items():
        if seq not in originals:
            originals[seq] = [recall]
            messages.append(recall)

    for seq, candidates in originals.items():
        # A seq is very rarely used twice; the recall row tells which one was withdrawn.
        sender = recalls[seq]["sender_qq"] if seq in recalls else None
        for msg in candidates:
            if sender is not None and msg["sender_qq"] != sender:
                continue
            msg["withdrawn"] = True
            if seq in recalled_at:
                delta = recalled_at[seq] - datetime.fromisoformat(msg["timestamp"])
                if delta >= timedelta(0):
                    msg["withdrawn_after"] = int(delta.total_seconds())


def _resolve_featured(messages: List[Dict[str, Any]], seq_to_sender: Dict[int, int]) -> None:
    """Attribute featured messages to their author, counting each message once."""
    seen = set()
    for msg in messages:
        system = (msg.get("content_data") or {}).get("system") or {}
        if system.get("type") != "featured_message":
            continue
        seq = system["target_seq"]
        if seq in seen:
            system["type"] = "featured_message_duplicate"
            continue
        seen.add(seq)
        system["target_qq"] = seq_to_sender.get(seq)

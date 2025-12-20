import sqlite3
import json
from datetime import datetime
import argparse
import re
from urllib.parse import urlsplit
from message_pb2 import Message
from withdraw_pb2 import Message40600Envelope


def timestamp_to_datetime(timestamp):
    """将时间戳转换为可读的日期时间格式"""
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


def decode_message(blob_content):
    """解码BLOB数据并解析protobuf消息"""
    try:
        message = Message()
        message.ParseFromString(blob_content)
        return message
    except Exception as e:
        print(f"Error decoding message: {e}")
        return None


def _decode_bytes_maybe_text(val):
    if not isinstance(val, (bytes, bytearray)):
        return val
    try:
        text = val.decode("utf-8")
        if text.isprintable():
            return text
    except Exception:
        pass
    return val.hex()


def decode_group_40600(blob, orig_timestamp):
    """Decode column 40600 via generated proto; return withdrawn_after seconds if known."""

    if not blob:
        return None
    env = Message40600Envelope()
    try:
        env.ParseFromString(blob)
    except Exception:
        return None
    if not env.HasField("extra"):
        return None

    extra = env.extra
    withdraw_ts = None
    if extra.HasField("timestamp_hint"):
        withdraw_ts = extra.timestamp_hint
    if extra.HasField("withdraw_rich") and extra.withdraw_rich.HasField("withdraw_time"):
        withdraw_ts = extra.withdraw_rich.withdraw_time

    if withdraw_ts is None:
        return None

    try:
        delta = int(withdraw_ts) - int(orig_timestamp)
    except Exception:
        return None
    if delta < 0:
        return None
    return delta


def extract_ark_content(content):
    """尝试从Ark(JSON/XML)内容中提取标题或摘要"""
    if not content:
        return None

    try:
        content = content.strip()
        # 尝试解析JSON
        if content.startswith("{"):
            data = json.loads(content)
            # 常见结构: meta.detail.title, meta.news.title, prompt, desc
            meta = data.get("meta", {})
            for key in meta:  # 遍历meta下的所有key (如 news, detail, music...)
                item = meta[key]
                if isinstance(item, dict):
                    title = item.get("title") or item.get("desc")
                    if title:
                        return title

            return data.get("prompt") or data.get("desc")

        # 尝试解析XML (简单正则)
        elif content.startswith("<"):
            import re

            # 匹配 <title>...</title>
            title_match = re.search(r"<title>(.*?)</title>", content, re.IGNORECASE)
            if title_match:
                return title_match.group(1)
            # 匹配 source
            source_match = re.search(r'source="(.*?)"', content, re.IGNORECASE)
            if source_match:
                return f"分享: {source_match.group(1)}"

    except Exception:
        pass

    return None


def parse_multi_msg_application(app_message_str):
    """提取转发聊天记录卡片的关键信息，避免保留冗余字段"""
    if not app_message_str:
        return None

    try:
        data = json.loads(app_message_str)
    except Exception:
        return None

    if not isinstance(data, dict) or data.get("app") != "com.tencent.multimsg":
        return None

    meta_detail = data.get("meta", {}).get("detail", {})
    news_items = meta_detail.get("news") or []
    preview = [item.get("text") for item in news_items if isinstance(item, dict) and item.get("text")]

    summary = (
        meta_detail.get("summary")
        or data.get("prompt")
        or data.get("desc")
        or "[聊天记录]"
    )

    source = meta_detail.get("source")
    resid = meta_detail.get("resid")
    uniseq = meta_detail.get("uniseq")

    filename = None
    tsum = None
    extra_raw = data.get("extra")
    if isinstance(extra_raw, str):
        try:
            extra_json = json.loads(extra_raw)
            if isinstance(extra_json, dict):
                filename = extra_json.get("filename")
                tsum = extra_json.get("tsum")
        except Exception:
            pass

    return {
        "summary": summary,
        "source": source,
        "count": len(preview) if preview else None,
        "preview": preview or None,
        "filename": filename,
        "tsum": tsum,
        "resid": resid,
        "uniseq": uniseq,
    }


def _strip_message_suffix(text):
    if not text:
        return None
    if text.endswith("的消息"):
        return text[: -len("的消息")]
    return text


def _extract_seq_from_notice_url(value):
    if not value:
        return None
    match = re.search(r"(?:msgSeq|seq)=([0-9]+)", str(value))
    return int(match.group(1)) if match else None


def parse_featured_notice(raw_notice, nickname_to_qq, seq_to_sender=None):
    """从系统提示中提取精华消息设置事件"""
    if not raw_notice:
        return None

    notice_json = None
    if isinstance(raw_notice, str):
        try:
            notice_json = json.loads(raw_notice)
        except Exception:
            notice_json = None

    target_nickname = None
    target_seq = None
    target_label = None

    if isinstance(notice_json, dict):
        items = notice_json.get("items") or []
        texts = []
        for item in items:
            if not isinstance(item, dict):
                continue
            txt = item.get("txt")
            if txt:
                texts.append(str(txt))
            param = item.get("param") or {}
            if isinstance(param, dict):
                if not target_seq and param.get("seq"):
                    target_seq = param.get("seq")
                    if txt:
                        target_label = str(txt)
            if not target_seq:
                target_seq = _extract_seq_from_notice_url(item.get("jp"))
            if not target_seq:
                target_seq = _extract_seq_from_notice_url(item.get("url"))
            if not target_label and txt and target_seq:
                target_label = str(txt)
            if not target_nickname and item.get("type") == "qq":
                target_nickname = item.get("nm")
        text_concat = "".join(texts)
    else:
        text_concat = str(raw_notice)

    if "精华消息" not in text_concat:
        return None

    if not target_nickname and target_label:
        candidate = _strip_message_suffix(target_label)
        if candidate and candidate not in ("你", "你的", "我"):
            target_nickname = candidate

    target_qq = nickname_to_qq.get(target_nickname) if target_nickname else None

    if not target_qq and target_seq and seq_to_sender:
        sender_info = seq_to_sender.get(int(target_seq))
        if sender_info:
            target_nickname = target_nickname or sender_info.get("nickname")
            target_qq = sender_info.get("qq")

    if target_nickname and not target_qq and not (target_seq and seq_to_sender):
        print(
            f"Warning: QQ not found for nickname '{target_nickname}' in featured message notice"
        )

    if not target_nickname and not target_qq and not target_seq:
        if isinstance(notice_json, dict):
            notice_repr = json.dumps(notice_json, ensure_ascii=False)
        else:
            notice_repr = str(raw_notice)
        print(
            "Warning: featured message notice missing target info; "
            f"text='{text_concat}', raw={notice_repr}"
        )

    return {
        "type": "featured_message",
        "target_nickname": target_nickname,
        "target_qq": target_qq,
        "target_seq": target_seq,
    }


def _extract_seq_from_text(text):
    match = re.search(r"seq=([0-9]+)", text) if text else None
    return int(match.group(1)) if match else None


def parse_withdraw_notice(raw_notice, nickname_to_qq):
    """尝试从系统提示中提取撤回消息事件"""
    if not raw_notice:
        return None

    notice_json = None
    if isinstance(raw_notice, dict):
        notice_json = raw_notice
    elif isinstance(raw_notice, str):
        try:
            notice_json = json.loads(raw_notice)
        except Exception:
            notice_json = None

    actor_nickname = None
    actor_qq = None
    target_seq = None
    text_concat = ""

    if isinstance(notice_json, dict):
        items = notice_json.get("items") or []
        texts = []
        for item in items:
            if not isinstance(item, dict):
                continue
            if not actor_nickname and item.get("type") == "qq":
                actor_nickname = item.get("nm")
                actor_qq = item.get("uin") or item.get("uid")

            param = item.get("param") or {}
            if isinstance(param, dict) and not target_seq and param.get("seq"):
                try:
                    target_seq = int(param.get("seq"))
                except Exception:
                    target_seq = param.get("seq")

            txt = item.get("txt")
            if txt:
                txt_str = str(txt)
                texts.append(txt_str)
                if not target_seq:
                    seq_from_txt = _extract_seq_from_text(txt_str)
                    if seq_from_txt:
                        target_seq = seq_from_txt

        text_concat = "".join(texts)
    else:
        raw_str = str(raw_notice)
        if "撤回" not in raw_str:
            return None

        text_concat = raw_str
        nick_match = re.search(r'nm="([^"]+)"', raw_str)
        if nick_match:
            actor_nickname = nick_match.group(1)

        qq_match = re.search(r'(?:ext_uin|uin)="([0-9]+)"', raw_str)
        if qq_match:
            actor_qq = qq_match.group(1)

        seq_from_txt = _extract_seq_from_text(raw_str)
        if seq_from_txt:
            target_seq = seq_from_txt

    if "撤回" not in text_concat:
        return None

    if actor_nickname and not actor_qq:
        actor_qq = nickname_to_qq.get(actor_nickname)

    return {
        "type": "withdraw_notice",
        "actor_nickname": actor_nickname,
        "actor_qq": actor_qq,
        "target_seq": target_seq,
        "text": text_concat,
    }


def _detect_source_from_url(url):
    if not url:
        return None
    try:
        host = urlsplit(url).netloc.lower()
    except Exception:
        return None

    mapping = {
        "bilibili.com": "bilibili",
        "b23.tv": "bilibili",
        "xhslink.com": "xiaohongshu",
        "xiaohongshu.com": "xiaohongshu",
        "weibo.com": "weibo",
        "weibocn.com": "weibo",
        "m.weibo.cn": "weibo",
        "weico.cc": "weibo",
        "douyin.com": "douyin",
        "iesdouyin.com": "douyin",
        "tiktok.com": "tiktok",
        "acfun.cn": "acfun",
        "youtube.com": "youtube",
        "youtu.be": "youtube",
        "zhihu.com": "zhihu",
        "x.com": "twitter",
        "twitter.com": "twitter",
        "mp.weixin.qq.com": "wechat_mp",
        "qq.com": "qq",
    }

    for domain, name in mapping.items():
        if host.endswith(domain):
            return name
    return None


def parse_share_application(app_message_str):
    """解析一般分享卡片，返回精简的结构化信息"""
    if not app_message_str:
        return None

    try:
        data = json.loads(app_message_str)
    except Exception:
        return None

    if not isinstance(data, dict):
        return None

    meta = data.get("meta", {}) if isinstance(data.get("meta", {}), dict) else {}
    prompt = data.get("prompt") or data.get("desc")

    candidates = []
    for v in meta.values():
        if isinstance(v, dict):
            candidates.append(v)
        elif isinstance(v, list):
            candidates.extend([i for i in v if isinstance(i, dict)])

    title = data.get("title") or data.get("appname") or prompt
    desc = data.get("desc")
    url = None
    source = data.get("appname") or data.get("app_name")
    picture = None

    for entry in candidates:
        title = title or entry.get("title") or entry.get("name") or entry.get("desc")
        desc = desc or entry.get("summary") or entry.get("desc")
        url = url or entry.get("jumpUrl") or entry.get("jump_url") or entry.get("url")
        source = source or entry.get("source") or entry.get("author")
        picture = picture or entry.get("preview") or entry.get("picture") or entry.get("pic_url") or entry.get("img_url")

    if not title:
        title = prompt or "分享"

    detected_source = _detect_source_from_url(url)
    source = source or detected_source or "share"

    preview_payload = {
        "title": title,
        "desc": desc,
        "url": url,
        "source": source,
        "prompt": prompt,
        "picture": picture,
    }

    try:
        app_msg_content = json.dumps(preview_payload, ensure_ascii=False)
    except Exception:
        app_msg_content = None

    return {
        "title": title,
        "source": source,
        "app_msg": app_msg_content,
    }


def replace_at_mentions(content, nickname_to_qq):
    """
    Replace @nickname patterns with <AT user_id> format.
    Only replaces when @ is immediately followed by a known nickname.
    Processes longer nicknames first to avoid partial matches.
    """
    if not content or not nickname_to_qq:
        return content

    # Sort nicknames by length (longest first) to avoid partial matches
    sorted_nicknames = sorted(
        nickname_to_qq.items(), key=lambda x: len(x[0]), reverse=True
    )

    result = content
    for nickname, qq_id in sorted_nicknames:
        if not nickname:  # Skip empty nicknames
            continue
        # Escape special regex characters in nickname
        escaped_nickname = re.escape(nickname)
        # Match @ followed immediately by the nickname
        # Ensure it's followed by whitespace, end of string, or punctuation (not alphanumeric/Chinese)
        # This prevents matching @nickname in email addresses or other contexts
        pattern = r"@" + escaped_nickname + r"(?=\s|$|[^\w\-\u4e00-\u9fff@])"
        replacement = f"<AT {qq_id}>"
        result = re.sub(pattern, replacement, result)

    return result


def fetch_messages(
    db_path,
    group_id,
    start_time=None,
    end_time=None,
    parse_share=True,
    parse_system=True,
):
    """从数据库中获取消息"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    query = 'SELECT "40050", "40033", "40800", "40090", "40003", "40850", "40600" FROM group_msg_table WHERE "40027" = ?'
    params = [group_id]

    if start_time:
        query += ' AND "40050" >= ?'
        params.append(start_time)
    if end_time:
        query += ' AND "40050" <= ?'
        params.append(end_time)

    query += ' ORDER BY "40050" ASC'

    try:
        cursor.execute(query, params)
        results = cursor.fetchall()

        # First pass: build nickname to QQ mapping and seq -> sender mapping
        nickname_to_qq = {}
        seq_to_sender = {}
        for (
            timestamp,
            sender_qq,
            content,
            sender_nickname,
            msg_seq,
            reply_msg_seq,
            withdraw_blob,
        ) in results:
            if sender_nickname and sender_qq:
                # Store mapping, keeping the most recent QQ for each nickname if duplicates exist
                nickname_to_qq[sender_nickname] = sender_qq
            if msg_seq and sender_qq:
                seq_to_sender[int(msg_seq)] = {
                    "qq": sender_qq,
                    "nickname": sender_nickname,
                }

        all_messages = []
        seen_featured_seq = set()
        for (
            timestamp,
            sender_qq,
            content,
            sender_nickname,
            msg_seq,
            reply_msg_seq,
            withdraw_blob,
        ) in results:
            if content:  # 确保内容不为空
                message = decode_message(content)
                if message:
                    # 初始化消息数据
                    msg_data = {
                        "timestamp": timestamp_to_datetime(timestamp),
                        "sender_qq": sender_qq,
                        "sender_nickname": sender_nickname,
                        "seq": msg_seq,
                    }
                    if reply_msg_seq:
                        msg_data["reply_seq"] = reply_msg_seq

                    # 处理引用/回复消息 (Type 7)
                    # 引用消息通常作为消息的一个segment存在，提取后作为metadata
                    quote_found = False
                    start_index = 0
                    skip_message = False

                    # 预扫描引用消息
                    for single_msg in message.messages:
                        if single_msg.messageType == 7:
                            msg_data["quote_seq"] = single_msg.originalMsgSeq
                            msg_data["quote_text"] = single_msg.displayReplyText
                            quote_found = True

                    # 构建正文内容和结构化数据
                    content_segments = []
                    content_data = {}  # 存储分析用的结构化数据
                    primary_type = "text"  # 默认为文本

                    types_found = set()

                    for single_msg in message.messages:
                        m_type = single_msg.messageType
                        types_found.add(m_type)

                        if m_type == 1:  # 文字
                            if single_msg.messageText:
                                content_segments.append(single_msg.messageText)

                        elif m_type == 2:  # 图片
                            content_segments.append("<图片>")
                            if primary_type == "text":
                                primary_type = "image"

                        elif m_type == 3:  # 文件
                            fname = single_msg.fileName or "未知文件"
                            content_segments.append(f"<文件: {fname}>")
                            primary_type = "file"
                            content_data["file"] = {
                                "name": fname,
                                "size": single_msg.fileSize,
                                "path": single_msg.filePath,
                            }

                        elif m_type == 4:  # 语音 (PTT)
                            ptt_text = single_msg.pttText or single_msg.pttTextRecog
                            duration = single_msg.pttDuration

                            duration_str = f" {duration}s" if duration else ""
                            if ptt_text:
                                content_segments.append(
                                    f"<语音{duration_str}: {ptt_text}>"
                                )
                            else:
                                content_segments.append(f"<语音{duration_str}>")

                            primary_type = "voice"
                            content_data["voice"] = {
                                "duration": duration,
                                "text": ptt_text,
                            }

                        elif m_type == 6:  # 表情
                            face_text = single_msg.emojiText
                            if face_text:
                                    decoded_withdraw = decode_group_40600(withdraw_blob, timestamp)
                            else:
                                content_segments.append("<表情>")

                        elif m_type == 7:  # 引用
                            pass

                        elif m_type == 8:  # 提示/灰条
                            notice = single_msg.noticeInfo or single_msg.noticeInfo2
                            if parse_system:
                                featured_info = parse_featured_notice(
                                    notice, nickname_to_qq, seq_to_sender
                                )
                                withdraw_info = parse_withdraw_notice(
                                    notice, nickname_to_qq
                                )

                                if featured_info:
                                    nickname = featured_info.get("target_nickname")
                                    content_segments.append(
                                        f"<精华消息: {nickname}>" if nickname else "<精华消息>"
                                    )
                                    primary_type = "system"
                                    content_data["system"] = featured_info
                                elif withdraw_info:
                                    actor = withdraw_info.get("actor_nickname")
                                    content_segments.append(
                                        f"<撤回消息: {actor}>" if actor else "<撤回消息>"
                                    )
                                    primary_type = "system"
                                    content_data["system"] = withdraw_info
                                else:
                                    # 保留未知系统提示的原始内容
                                    content_segments.append(notice or "<系统消息>")
                                    primary_type = "system"
                                    content_data["system_raw"] = notice
                            else:
                                # 关闭系统解析时保留原始内容
                                content_segments.append(notice or "<系统消息>")
                                primary_type = "system"
                                content_data["system_raw"] = notice

                        elif m_type == 10:  # 应用/卡片/分享
                            if not parse_share:
                                content_segments.append(
                                    single_msg.applicationMessage or "<应用消息>"
                                )
                                primary_type = "share"
                                content_data["share_raw"] = single_msg.applicationMessage
                            else:
                                multi_msg_info = parse_multi_msg_application(
                                    single_msg.applicationMessage
                                )

                                if multi_msg_info:
                                    summary = multi_msg_info.get("summary") or "[聊天记录]"
                                    content_segments.append(f"<聊天记录: {summary}>")
                                    primary_type = "share"

                                    preview_payload = {
                                        "summary": summary,
                                        "source": multi_msg_info.get("source"),
                                        "count": multi_msg_info.get("count"),
                                        "preview": multi_msg_info.get("preview"),
                                    }
                                    app_msg_content = json.dumps(
                                        preview_payload, ensure_ascii=False
                                    )

                                    content_data["share"] = {
                                        "title": summary,
                                        "source": "chat_history",
                                        "app_msg": app_msg_content,
                                    }
                                else:
                                    share_info = parse_share_application(
                                        single_msg.applicationMessage
                                    )

                                    if share_info:
                                        title = share_info.get("title")
                                        source = share_info.get("source")
                                        content_segments.append(
                                            f"<分享: {title}>" if title else "<分享>"
                                        )
                                        primary_type = "share"
                                        content_data["share"] = {
                                            "title": title,
                                            "source": source,
                                            "app_msg": share_info.get("app_msg"),
                                        }
                                    else:
                                        ark_title = extract_ark_content(
                                            single_msg.applicationMessage
                                        )
                                        if ark_title:
                                            content_segments.append(f"<分享: {ark_title}>")
                                        else:
                                            content_segments.append("<分享>")

                                        primary_type = "share"
                                        app_msg_content = (
                                            single_msg.applicationMessage
                                            if single_msg.applicationMessage
                                            else None
                                        )
                                        content_data["share"] = {
                                            "title": ark_title,
                                            "app_msg": app_msg_content,
                                        }

                        elif m_type == 26:  # 动态消息
                            feed_title = single_msg.feedTitle.text
                            if feed_title:
                                content_segments.append(f"<动态: {feed_title}>")
                            else:
                                content_segments.append("<动态消息>")
                            primary_type = "share"
                            content_data["share"] = {
                                "title": feed_title,
                                "type": "feed",
                            }

                        elif m_type == 14:  # Markdown
                            content_segments.append("<Markdown消息>")

                        # 其他未处理类型...

                    full_content = "".join(content_segments)

                    # 如果只有引用而没有正文
                    if not full_content and quote_found:
                        full_content = "<引用消息>"

                    # 混合类型判定 (例如图片+文字，通常视为富文本或维持Primary)
                    if (
                        len(types_found) > 1
                        and primary_type == "text"
                        and "image" not in str(types_found)
                    ):
                        primary_type = "mixed"

                    if skip_message:
                        continue

                    if (
                        primary_type == "system"
                        and content_data.get("system", {}).get("type") == "featured_message"
                    ):
                        featured_seq = content_data["system"].get("target_seq")
                        if featured_seq:
                            if featured_seq in seen_featured_seq:
                                continue
                            seen_featured_seq.add(featured_seq)

                    msg_data["content"] = full_content
                    msg_data["msg_type"] = primary_type
                    if content_data:
                        msg_data["content_data"] = content_data

                    decoded_withdraw = decode_group_40600(withdraw_blob, timestamp)
                    if decoded_withdraw is not None:
                        msg_data["withdrawn_after"] = decoded_withdraw

                    all_messages.append(msg_data)

        # Second pass: replace @ mentions in all message contents
        for msg_data in all_messages:
            if "content" in msg_data and msg_data["content"]:
                msg_data["content"] = replace_at_mentions(
                    msg_data["content"], nickname_to_qq
                )

        conn.close()
        return all_messages
    except Exception as e:
        print(f"Error fetching messages: {e}")
        return []


def main():
    parser = argparse.ArgumentParser(description="Extract QQ group chat messages")
    parser.add_argument("db_path", help="Path to the SQLite database file")
    parser.add_argument("group_id", type=int, help="Group ID to extract messages from")
    parser.add_argument("--start", type=int, help="Start timestamp (optional)")
    parser.add_argument("--end", type=int, help="End timestamp (optional)")
    parser.add_argument("--output", help="Output JSON file path (optional)")
    parser.add_argument(
        "--no-parse-share",
        dest="parse_share",
        action="store_false",
        help="Do not parse share/application messages; keep raw content",
    )
    parser.add_argument(
        "--no-parse-system",
        dest="parse_system",
        action="store_false",
        help="Do not parse system/notice messages; keep raw content",
    )
    parser.set_defaults(parse_share=True, parse_system=True)

    args = parser.parse_args()

    messages = fetch_messages(
        args.db_path,
        args.group_id,
        args.start,
        args.end,
        parse_share=args.parse_share,
        parse_system=args.parse_system,
    )

    # 将结果转换为JSON
    output = {"group_id": args.group_id, "messages": messages}

    # 输出结果
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

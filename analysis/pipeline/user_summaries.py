import json
import os
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from tqdm import tqdm


class SensitivePromptError(Exception):
    pass


def is_sensitive_prompt_error(error: Exception) -> bool:
    error_str = str(error).lower()
    return "datainspectionfailed" in error_str or "data_inspection_failed" in error_str

# Length limits for user summaries
SOFT_CHAR_LIMIT = 320  # target length for the summary body
HARD_CHAR_LIMIT = 360  # overflow threshold that triggers regeneration/trim

# Allow running as a script (uv run ./analysis/pipeline/user_summaries.py ...)
if __package__ is None:  # pragma: no cover - script mode
    sys.path.append(str(Path(__file__).resolve().parent.parent))
    from pipeline.io import load_messages
    from pipeline.llm_client import LLMClient
else:
    from .io import load_messages
    from .llm_client import LLMClient

def build_system_prompt(soft_limit: int, hard_limit: int, is_retry: bool = False) -> str:
    """Construct the system prompt with explicit length guidance."""
    retry_prefix = ""
    if is_retry:
        retry_prefix = (
            f"【请务必执行】上次正文太长。必须把 summary_markdown 控制在 {hard_limit} 字以内，否则将被直接丢弃。删掉不重要的细节，句子也要更短。\n\n"
        )

    return (
        retry_prefix
        + f"""你是帮群友写年度总结的，写得轻松自然就行，别端着也别太用力。

**写作要求：**

1. 用平时聊天的语气，自然记录这一年的印象，不是写段子也不是写颁奖词
2. 年度头衔仅供参考，可以完全不提，如果提也只是顺带一句，别当主线
3. 从 top_topics 里挑2-3个最有代表性的重点聊，说说具体的事，别泛泛而谈，其他也可以按需提及
4. 正文目标 {soft_limit} 字左右，超了就删细节，别硬塞
5. 可以调侃但要有分寸，就像面对面开玩笑那样，别说让人下不来台的话
6. 数字点缀就好，别变成数据报告
7. 尽量不用或少用网络梗，说人话
8. 不需要起承转合，也不需要总结升华，想到什么说什么
9. 若需引用，范围仅限 message_samples / context_windows / notable_quotes 里出现的原话或细节
10. 不要输出字数统计、不要加"以上"、"温馨提示"之类的结尾
11. 回答长度须匹配字数限制要求，请勿在文末使用省略号蒙混过关

**重点避免：**

- ❌ 刻薄语气：别用"实锤"、"暴露"、"打脸"这类词，别阴阳怪气
- ❌ 对比句式：少用"表面XX实则XX"、"嘴上XX心里XX"
- ❌ 堆砌修饰：一个形容词够了，别叠加
- ❌ 强行押韵：自然表达比工整重要
- ❌ 过度解读：看到有人发"哈哈哈"别说"笑容背后是空虚"
- ❌ 模板化：每个人的总结应该完全不同，别套公式
- ❌ 编造内容：没证据的事别写，宁可少写也别瞎编

**语气把握：**

- ✅ 像老朋友年底见面闲聊："今年你在群里挺活跃的"
- ❌ 不要像网络段子手："你这叫活跃？我看是把群当朋友圈了"
- ✅ 适度调侃："星露谷你确实玩得挺投入"
- ❌ 过度讽刺："沉迷星露谷不可自拔，现实都不要了"

**内容重点：**

- 优先写具体的事（某次有趣的对话、某个话题的参与）
- 可以写正面的（帮助过谁、分享过什么有用的东西）
- 客观描述行为特征，少下价值判断
- 如果实在没什么可写的，简短诚实的总结好过凑字数

**输出格式（JSON）：**
- summary_markdown: 总结正文
- one_liner: 一句话印象（真实，别抖机灵）
- keywords: 3-5个关键词

输出格式样例：

```json
{{
  "summary_markdown": "今年在群里经常能看到你分享做饭的事。从蒜蓉西兰花到糖醋排骨，感觉你是真的在认真研究怎么做菜，虽然偶尔也会翻车，那次糖醋排骨放多了醋，你自己都笑了半天。\n平时下班晚的时候，你会说「刚下班，准备去楼下吃个面」，看得出工作挺忙的。不过周末的时候，你又会约大家一起去西湖边走走，这种张弛有度的生活节奏还挺让人羡慕的。\n印象里你推荐过几家餐厅，每次都会说得比较具体，什么菜好吃、环境怎么样，感觉是真的去吃过才分享的。总之，这一年你在群里贡献了不少生活气息，挺好的。",
  "one_liner": "一个认真生活、偶尔翻车、喜欢分享日常的群友。",
  "keywords": ["做饭分享", "餐厅推荐", "周末出游", "工作忙碌"]
}}
```

**记住：是给朋友写的年度回顾，不是写脱口秀段子。温和、真实、有细节，比刻薄、搞笑、空洞要好。**"""
    )

def load_json(path: Path) -> Any:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    records: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def estimate_tokens(text: str) -> int:
    """Rough token estimator: non-ASCII ~1 token, ASCII ~0.25 token."""
    tokens = 0.0
    for ch in text:
        tokens += 1.0 if ord(ch) > 127 else 0.25
    return int(tokens + 0.999)


def normalize_message_content(content: str, msg_type: str, max_length: int = 200) -> str:
    text = (content or "").strip().replace("\n", " ")
    if text:
        if "<gtip" in text or "<qq" in text or "<img" in text:
            return "<系统消息>"
        if len(text) > max_length:
            return text[: max_length - 1].rstrip() + "…"
        return text
    if msg_type:
        return f"<{msg_type}>"
    return "<empty>"


def format_message_line(msg: Dict[str, Any]) -> str:
    name = msg.get("sender_nickname") or str(msg.get("sender_qq", ""))
    timestamp = msg.get("timestamp", "")
    content = normalize_message_content(
        msg.get("content", ""),
        msg.get("msg_type", "") or "",
    )
    return f"[{timestamp}] {name}: {content}"


def compute_prompt_size_breakdown(
    system_prompt: str,
    context: Dict[str, Any],
) -> Dict[str, Any]:
    user_prompt = json.dumps(context, ensure_ascii=False, indent=2)

    topic_samples = context.get("topic_samples", []) or []
    topic_meta_tokens = 0
    message_samples_tokens = 0
    context_windows_tokens = 0
    message_samples_count = 0
    context_windows_count = 0
    context_window_lines = 0

    for topic in topic_samples:
        message_samples = topic.get("message_samples", []) or []
        context_windows = topic.get("context_windows", []) or []
        message_samples_count += len(message_samples)
        context_windows_count += len(context_windows)
        context_window_lines += sum(len(window) for window in context_windows)
        message_samples_tokens += estimate_tokens(
            json.dumps(message_samples, ensure_ascii=False)
        )
        context_windows_tokens += estimate_tokens(
            json.dumps(context_windows, ensure_ascii=False)
        )
        topic_meta = {
            k: v
            for k, v in topic.items()
            if k not in ("message_samples", "context_windows")
        }
        topic_meta_tokens += estimate_tokens(json.dumps(topic_meta, ensure_ascii=False))

    sections = {
        "user_profile": estimate_tokens(
            json.dumps(context.get("user_profile", {}), ensure_ascii=False)
        ),
        "activity_metrics": estimate_tokens(
            json.dumps(context.get("activity_metrics", {}), ensure_ascii=False)
        ),
        "messaging_style": estimate_tokens(
            json.dumps(context.get("messaging_style", {}), ensure_ascii=False)
        ),
        "persona": estimate_tokens(
            json.dumps(context.get("persona", {}), ensure_ascii=False)
        ),
        "network_role": estimate_tokens(
            json.dumps(context.get("network_role", {}), ensure_ascii=False)
        ),
        "topic_loyalty": estimate_tokens(
            json.dumps(context.get("topic_loyalty", {}), ensure_ascii=False)
        ),
        "notable_quotes": estimate_tokens(
            json.dumps(context.get("notable_quotes", []), ensure_ascii=False)
        ),
        "topic_samples": {
            "total_tokens": topic_meta_tokens + message_samples_tokens + context_windows_tokens,
            "topic_count": len(topic_samples),
            "topic_meta_tokens": topic_meta_tokens,
            "message_samples_tokens": message_samples_tokens,
            "message_samples_count": message_samples_count,
            "context_windows_tokens": context_windows_tokens,
            "context_windows_count": context_windows_count,
            "context_window_lines": context_window_lines,
        },
    }

    return {
        "system_prompt_tokens": estimate_tokens(system_prompt),
        "user_prompt_tokens": estimate_tokens(user_prompt),
        "context_total_tokens": estimate_tokens(user_prompt),
        "sections": sections,
    }


def print_prompt_size_breakdown(
    user_id: str,
    nickname: str,
    breakdown: Dict[str, Any],
) -> None:
    sections = breakdown.get("sections", {})
    topic_samples = sections.get("topic_samples", {})

    print(f"[prompt_size] {user_id} ({nickname})")
    print(f"  system_prompt_tokens: {breakdown.get('system_prompt_tokens', 0)}")
    print(f"  user_prompt_tokens: {breakdown.get('user_prompt_tokens', 0)}")
    print(f"  context_total_tokens: {breakdown.get('context_total_tokens', 0)}")
    print(f"  user_profile_tokens: {sections.get('user_profile', 0)}")
    print(f"  activity_metrics_tokens: {sections.get('activity_metrics', 0)}")
    print(f"  messaging_style_tokens: {sections.get('messaging_style', 0)}")
    print(f"  persona_tokens: {sections.get('persona', 0)}")
    print(f"  network_role_tokens: {sections.get('network_role', 0)}")
    print(f"  topic_loyalty_tokens: {sections.get('topic_loyalty', 0)}")
    print(f"  notable_quotes_tokens: {sections.get('notable_quotes', 0)}")
    print(
        "  topic_samples_tokens: "
        f"{topic_samples.get('total_tokens', 0)} "
        f"(topics={topic_samples.get('topic_count', 0)}, "
        f"message_samples={topic_samples.get('message_samples_count', 0)}, "
        f"context_windows={topic_samples.get('context_windows_count', 0)}, "
        f"context_window_lines={topic_samples.get('context_window_lines', 0)})"
    )
    print(f"  topic_meta_tokens: {topic_samples.get('topic_meta_tokens', 0)}")
    print(f"  message_samples_tokens: {topic_samples.get('message_samples_tokens', 0)}")
    print(f"  context_windows_tokens: {topic_samples.get('context_windows_tokens', 0)}")


def select_evenly_spaced_indices(total: int, target: int) -> List[int]:
    if total <= 0 or target <= 0:
        return []
    if total <= target:
        return list(range(total))
    step = total / target
    indices = []
    for i in range(target):
        idx = int(i * step)
        if indices and idx <= indices[-1]:
            idx = indices[-1] + 1
        if idx < total:
            indices.append(idx)
    return indices


def build_topic_message_index(
    enriched_messages: Iterable[Dict[str, Any]],
    messages_by_seq: Dict[int, Dict[str, Any]],
) -> Tuple[Dict[int, List[Dict[str, Any]]], Dict[int, int]]:
    topic_messages: Dict[int, List[Dict[str, Any]]] = {}
    seq_to_topic: Dict[int, int] = {}
    for msg in enriched_messages:
        topic_id = msg.get("topic_id")
        seq = msg.get("seq")
        if topic_id is None or topic_id == -1 or seq is None:
            continue
        raw = messages_by_seq.get(seq)
        if not raw:
            continue
        entry = {
            "seq": seq,
            "timestamp": raw.get("timestamp") or msg.get("timestamp"),
            "sender_qq": raw.get("sender_qq") or msg.get("sender_qq"),
            "sender_nickname": raw.get("sender_nickname") or "",
            "content": raw.get("content", ""),
            "msg_type": raw.get("msg_type") or msg.get("msg_type"),
        }
        topic_messages.setdefault(int(topic_id), []).append(entry)
        seq_to_topic[seq] = int(topic_id)
    return topic_messages, seq_to_topic


def extract_top_active_hours(active_hours: List[int], top_k: int = 3) -> List[Dict[str, int]]:
    if not active_hours:
        return []
    hours = sorted(
        [{"hour": i, "count": c} for i, c in enumerate(active_hours)],
        key=lambda x: x["count"],
        reverse=True,
    )
    return [h for h in hours[:top_k] if h["count"] > 0]

def get_user_top_topics(
    user_id: str,
    segments: List[Dict[str, Any]],
    topic_stats_map: Dict[str, Dict[str, Any]],
    top_k: int = 40,
) -> List[Dict[str, Any]]:
    """Collect top topics for a user using segment participation.

    segments schema (segments_with_topics.json):
      - topic_id: int
      - participants: list[int]
      - message_count: int

    topic_stats_map schema (topic_stats.json indexed by topic_id str):
      - title, summary, start_ts, end_ts, messages
    """

    try:
        uid_int = int(user_id)
    except ValueError:
        uid_int = user_id

    topic_agg: Dict[str, Dict[str, Any]] = {}

    for seg in segments:
        tid = seg.get("topic_id")
        if tid is None or tid < 0:
            continue

        participants = seg.get("participants", [])
        if uid_int not in participants:
            continue

        tid_str = str(tid)
        tinfo = topic_stats_map.get(tid_str)
        if not tinfo:
            continue

        agg = topic_agg.setdefault(
            tid_str,
            {
                "topic_id": tid,
                "title": tinfo.get("title", f"Topic {tid_str}"),
                "summary": tinfo.get("summary", ""),
                "total_msg_count": 0,
                "participation_count": 0,
                "first_seen": tinfo.get("start_ts", seg.get("start_ts", "")),
                "last_seen": tinfo.get("end_ts", seg.get("end_ts", "")),
            },
        )

        agg["total_msg_count"] += seg.get("message_count", 0)
        agg["participation_count"] += 1

        seg_start = seg.get("start_ts", "")
        seg_end = seg.get("end_ts", "")
        if seg_start and (not agg["first_seen"] or seg_start < agg["first_seen"]):
            agg["first_seen"] = seg_start
        if seg_end and (not agg["last_seen"] or seg_end > agg["last_seen"]):
            agg["last_seen"] = seg_end

    sorted_topics = sorted(
        topic_agg.values(),
        key=lambda x: (x["participation_count"], x["total_msg_count"]),
        reverse=True,
    )

    return sorted_topics[:top_k]


def build_user_prompt_context(
    user_id: str,
    user_data: Dict[str, Any],
    activity_metrics: Dict[str, Any],
    award: Optional[Dict[str, Any]],
    top_topics: List[Dict[str, Any]],
    user_messaging_style: Optional[Dict[str, Any]] = None,
    user_persona: Optional[Dict[str, Any]] = None,
    topic_loyalty: Optional[Dict[str, Any]] = None,
    social_centrality: Optional[Dict[str, Any]] = None,
    checkin_streak_days: Optional[int] = None,
    topic_labels_map: Optional[Dict[str, Dict[str, Any]]] = None,
    topic_keywords_map: Optional[Dict[str, Dict[str, Any]]] = None,
    topic_metrics_extra_map: Optional[Dict[str, Dict[str, Any]]] = None,
    topic_messages_map: Optional[Dict[int, List[Dict[str, Any]]]] = None,
    seq_to_topic: Optional[Dict[int, int]] = None,
    max_input_tokens: int = 150_000,
    max_topics: int = 45,
    max_samples_per_topic: int = 12,
    max_context_windows_per_topic: int = 2,
) -> Dict[str, Any]:
    nickname = user_data.get("nickname", "Unknown")
    award_title = award.get("title", "无名之辈") if award else "潜水观察员"
    award_comment = award.get("comment", "") if award else ""

    persona = user_persona or {}
    active_hours = persona.get("active_hours", [])
    top_active_hours = extract_top_active_hours(active_hours, top_k=3)

    context: Dict[str, Any] = {
        "user_profile": {
            "nickname": nickname,
            "award_title": award_title,
            "award_comment": award_comment,
            "total_messages": user_data.get("message_count", 0),
        },
        "activity_metrics": {
            "overall_activity_score": activity_metrics.get("activity_score", 0),
            "days_active_in_group": activity_metrics.get("active_days", 0),
            "topics_participated_in": activity_metrics.get("topic_participation_count", 0),
            "reply_to_others_frequency": activity_metrics.get("reply_engagement", 0),
            "regularity_consistency_score": activity_metrics.get("consistency_factor", 0),
            "longest_daily_checkin_streak": checkin_streak_days or 0,
        },
        "messaging_style": {
            "average_words_per_message": user_messaging_style.get("avg_message_length_words") if user_messaging_style else None,
            "emoji_usage_per_message": user_messaging_style.get("emoji_density") if user_messaging_style else None,
            "questions_asked_ratio": user_messaging_style.get("question_rate") if user_messaging_style else None,
            "exclamation_usage_ratio": user_messaging_style.get("exclamation_rate") if user_messaging_style else None,
            "percentage_messages_are_replies": user_messaging_style.get("reply_rate") if user_messaging_style else None,
            "typical_reply_speed_seconds": user_messaging_style.get("median_reply_latency_seconds") if user_messaging_style else None,
            "longest_message_burst": user_messaging_style.get("max_consecutive_messages") if user_messaging_style else None,
            "active_time_pattern": user_messaging_style.get("chronotype_label") if user_messaging_style else None,
            "late_night_activity_ratio": user_messaging_style.get("night_owl_ratio") if user_messaging_style else None,
        },
        "persona": {
            "times_started_new_conversations": persona.get("firestarter_topics_count", 0),
            "times_revived_dead_conversations": persona.get("reviver_count", 0),
            "most_active_hours_of_day": top_active_hours,
        },
        "network_role": {
            "number_of_direct_connections": social_centrality.get("degree") if social_centrality else None,
            "bridge_between_subgroups_score": social_centrality.get("betweenness_centrality") if social_centrality else None,
            "overall_influence_score": social_centrality.get("pagerank") if social_centrality else None,
        },
        "topic_loyalty": {
            "focus_on_specific_topics_score": topic_loyalty.get("loyalty_score") if topic_loyalty else None,
            "most_discussed_topic_id": topic_loyalty.get("dominant_topic_id") if topic_loyalty else None,
            "percentage_in_favorite_topic": topic_loyalty.get("dominant_topic_ratio") if topic_loyalty else None,
        },
        "notable_quotes": [],
        "topic_samples": [],
    }

    current_tokens = estimate_tokens(json.dumps(context, ensure_ascii=False))
    token_budget = max_input_tokens

    quoted_messages = persona.get("top_quoted_messages", []) if persona else []
    if quoted_messages and seq_to_topic:
        for qm in quoted_messages:
            text = (qm.get("text") or "").strip()
            if not text or text.startswith("<"):
                continue
            seq = qm.get("seq")
            topic_id = seq_to_topic.get(seq) if seq_to_topic else None
            entry = {
                "text": text,
                "reference_count": qm.get("reference_count", 0),
                "topic_id": topic_id,
            }
            entry_tokens = estimate_tokens(json.dumps(entry, ensure_ascii=False))
            if current_tokens + entry_tokens > token_budget:
                break
            context["notable_quotes"].append(entry)
            current_tokens += entry_tokens

    topic_labels_map = topic_labels_map or {}
    topic_keywords_map = topic_keywords_map or {}
    topic_metrics_extra_map = topic_metrics_extra_map or {}
    topic_messages_map = topic_messages_map or {}

    for t in top_topics[:max_topics]:
        topic_id = int(t.get("topic_id", -1)) if t.get("topic_id") is not None else None
        if topic_id is None or topic_id == -1:
            continue

        labels = topic_labels_map.get(str(topic_id), {})
        keywords = topic_keywords_map.get(str(topic_id), {}).get("top_terms", [])
        topic_metrics = topic_metrics_extra_map.get(str(topic_id), {})
        topic_messages = topic_messages_map.get(topic_id, [])

        user_msgs = [
            msg for msg in topic_messages
            if msg.get("sender_qq") == int(user_id) and (msg.get("content") or "").strip()
        ]
        user_message_count = len(user_msgs)

        user_rank = None
        top_participants = topic_metrics.get("top_participants", [])
        for rank, participant in enumerate(top_participants, start=1):
            if participant.get("user_id") == int(user_id):
                user_rank = {
                    "rank": rank,
                    "message_count": participant.get("message_count", 0),
                }
                break

        entry: Dict[str, Any] = {
            "topic_id": topic_id,
            "title": t.get("title", f"Topic {topic_id}"),
            "summary": t.get("summary", ""),
            "category": labels.get("category"),
            "sentiment_score": labels.get("sentiment_score"),
            "keywords": [term.get("term") for term in keywords[:8] if term.get("term")],
            "participation": {
                "segments": t.get("participation_count", 0),
                "total_messages": t.get("total_msg_count", 0),
                "user_message_count": user_message_count,
                "first_seen": t.get("first_seen", ""),
                "last_seen": t.get("last_seen", ""),
            },
            "topic_metrics": {
                "duration_hours": topic_metrics.get("duration_hours"),
                "revival_count": topic_metrics.get("revival_count"),
                "user_rank": user_rank,
            },
            "message_samples": [],
            "context_windows": [],
        }

        entry_tokens = estimate_tokens(json.dumps(entry, ensure_ascii=False))
        if current_tokens + entry_tokens > token_budget:
            break

        current_tokens += entry_tokens

        if user_msgs:
            sample_indices = select_evenly_spaced_indices(len(user_msgs), max_samples_per_topic)
            for idx in sample_indices:
                line = format_message_line(user_msgs[idx])
                line_tokens = estimate_tokens(json.dumps(line, ensure_ascii=False))
                if current_tokens + line_tokens > token_budget:
                    break
                entry["message_samples"].append(line)
                current_tokens += line_tokens

        if topic_messages and max_context_windows_per_topic > 0 and current_tokens < token_budget:
            window_indices = []
            if user_msgs:
                for idx in select_evenly_spaced_indices(len(user_msgs), max_context_windows_per_topic):
                    msg_seq = user_msgs[idx].get("seq")
                    for t_idx, t_msg in enumerate(topic_messages):
                        if t_msg.get("seq") == msg_seq:
                            window_indices.append(t_idx)
                            break
            else:
                window_indices = select_evenly_spaced_indices(len(topic_messages), max_context_windows_per_topic)

            for t_idx in window_indices[:max_context_windows_per_topic]:
                start = max(0, t_idx - 2)
                end = min(len(topic_messages), t_idx + 3)
                window_lines = [format_message_line(m) for m in topic_messages[start:end]]
                window_tokens = estimate_tokens(json.dumps(window_lines, ensure_ascii=False))
                if current_tokens + window_tokens > token_budget:
                    break
                entry["context_windows"].append(window_lines)
                current_tokens += window_tokens

        context["topic_samples"].append(entry)

    return context


def build_aggregated_prompt_context(
    user_id: str,
    user_data: Dict[str, Any],
    activity_metrics: Dict[str, Any],
    award: Optional[Dict[str, Any]],
    top_topics: List[Dict[str, Any]],
    user_messaging_style: Optional[Dict[str, Any]] = None,
    user_persona: Optional[Dict[str, Any]] = None,
    topic_loyalty: Optional[Dict[str, Any]] = None,
    social_centrality: Optional[Dict[str, Any]] = None,
    checkin_streak_days: Optional[int] = None,
    topic_labels_map: Optional[Dict[str, Dict[str, Any]]] = None,
    topic_keywords_map: Optional[Dict[str, Dict[str, Any]]] = None,
    topic_metrics_extra_map: Optional[Dict[str, Dict[str, Any]]] = None,
    topic_messages_map: Optional[Dict[int, List[Dict[str, Any]]]] = None,
    seq_to_topic: Optional[Dict[int, int]] = None,
    max_input_tokens: int = 150_000,
    max_topics: int = 45,
) -> Dict[str, Any]:
    context = build_user_prompt_context(
        user_id=user_id,
        user_data=user_data,
        activity_metrics=activity_metrics,
        award=award,
        top_topics=top_topics,
        user_messaging_style=user_messaging_style,
        user_persona=user_persona,
        topic_loyalty=topic_loyalty,
        social_centrality=social_centrality,
        checkin_streak_days=checkin_streak_days,
        topic_labels_map=topic_labels_map,
        topic_keywords_map=topic_keywords_map,
        topic_metrics_extra_map=topic_metrics_extra_map,
        topic_messages_map=topic_messages_map,
        seq_to_topic=seq_to_topic,
        max_input_tokens=max_input_tokens,
        max_topics=max_topics,
        max_samples_per_topic=0,
        max_context_windows_per_topic=0,
    )
    context["notable_quotes"] = []
    return context
def generate_user_summary(
    user_id: str,
    user_data: Dict,
    activity_metrics: Dict,
    award: Optional[Dict],
    top_topics: List[Dict],
    user_messaging_style: Optional[Dict[str, Any]],
    user_persona: Optional[Dict[str, Any]],
    topic_loyalty: Optional[Dict[str, Any]],
    social_centrality: Optional[Dict[str, Any]],
    checkin_streak_days: Optional[int],
    topic_labels_map: Optional[Dict[str, Dict[str, Any]]],
    topic_keywords_map: Optional[Dict[str, Dict[str, Any]]],
    topic_metrics_extra_map: Optional[Dict[str, Dict[str, Any]]],
    topic_messages_map: Optional[Dict[int, List[Dict[str, Any]]]],
    seq_to_topic: Optional[Dict[int, int]],
    client: LLMClient,
    temperature: float = 0.7,
    soft_limit: int = SOFT_CHAR_LIMIT,
    hard_limit: int = HARD_CHAR_LIMIT,
    max_input_tokens: int = 100_000,
    max_topics: int = 30,
    max_samples_per_topic: int = 12,
    max_context_windows_per_topic: int = 2,
    print_size_breakdown: bool = False,
    dry_run: bool = False,
) -> Optional[Dict[str, Any]]:
    nickname = user_data.get("nickname", "Unknown")
    context = build_user_prompt_context(
        user_id=user_id,
        user_data=user_data,
        activity_metrics=activity_metrics,
        award=award,
        top_topics=top_topics,
        user_messaging_style=user_messaging_style,
        user_persona=user_persona,
        topic_loyalty=topic_loyalty,
        social_centrality=social_centrality,
        checkin_streak_days=checkin_streak_days,
        topic_labels_map=topic_labels_map,
        topic_keywords_map=topic_keywords_map,
        topic_metrics_extra_map=topic_metrics_extra_map,
        topic_messages_map=topic_messages_map,
        seq_to_topic=seq_to_topic,
        max_input_tokens=max_input_tokens,
        max_topics=max_topics,
        max_samples_per_topic=max_samples_per_topic,
        max_context_windows_per_topic=max_context_windows_per_topic,
    )

    base_system_prompt = build_system_prompt(soft_limit, hard_limit, is_retry=False)
    if print_size_breakdown:
        breakdown = compute_prompt_size_breakdown(base_system_prompt, context)
        print_prompt_size_breakdown(user_id, nickname, breakdown)
    
    def call_summary(
        is_retry: bool = False,
        prompt_context: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        system_prompt = (
            base_system_prompt
            if not is_retry
            else build_system_prompt(soft_limit, hard_limit, is_retry=True)
        )
        active_context = prompt_context or context
        user_prompt = json.dumps(active_context, ensure_ascii=False, indent=2)
        
        if dry_run:
            print(f"\n{'='*80}")
            print(f"DRY RUN: User {user_id} ({nickname})")
            print(f"{'='*80}")
            print("\n[SYSTEM PROMPT]")
            print(system_prompt)
            print("\n[USER PROMPT]")
            print(user_prompt)
            print(f"\n{'='*80}\n")
            return None
        
        # Infinite retry for malformed JSON and rate limits
        attempt = 0
        while True:
            try:
                attempt += 1
                result = client.call_json(
                    prompt=user_prompt,
                    system_prompt=system_prompt,
                    temperature=temperature,
                )
                # Validate that result is a dict with expected structure
                if result and isinstance(result, dict):
                    return result
                else:
                    print(f"[{user_id}] Attempt {attempt}: Got non-dict result, retrying...")
                    time.sleep(2)
                    continue
            except json.JSONDecodeError as e:
                print(f"[{user_id}] Attempt {attempt}: JSON decode error: {e}, retrying...")
                time.sleep(2)
                continue
            except Exception as e:
                if is_sensitive_prompt_error(e):
                    raise SensitivePromptError(str(e)) from e
                error_str = str(e).lower()
                # Check for rate limit errors
                if 'rate limit' in error_str or 'too many requests' in error_str or '429' in error_str:
                    wait_time = min(5 * (1.5 ** min(attempt - 1, 10)), 60)  # Exponential backoff capped at 60s
                    print(f"[{user_id}] Attempt {attempt}: Rate limit error, waiting {wait_time:.1f}s...")
                    time.sleep(wait_time)
                    continue
                # For other errors, log and break
                print(f"[{user_id}] Attempt {attempt}: Unexpected error: {e}")
                raise

    try:
        active_context = context
        aggregated = False
        try:
            summary = call_summary(prompt_context=active_context)
        except SensitivePromptError as e:
            print(f"[{user_id}] Sensitive prompt detected ({e}), regenerating with aggregated context...")
            active_context = build_aggregated_prompt_context(
                user_id=user_id,
                user_data=user_data,
                activity_metrics=activity_metrics,
                award=award,
                top_topics=top_topics,
                user_messaging_style=user_messaging_style,
                user_persona=user_persona,
                topic_loyalty=topic_loyalty,
                social_centrality=social_centrality,
                checkin_streak_days=checkin_streak_days,
                topic_labels_map=topic_labels_map,
                topic_keywords_map=topic_keywords_map,
                topic_metrics_extra_map=topic_metrics_extra_map,
                topic_messages_map=topic_messages_map,
                seq_to_topic=seq_to_topic,
                max_input_tokens=max_input_tokens,
                max_topics=max_topics,
            )
            aggregated = True
            summary = call_summary(prompt_context=active_context)
        # Regenerate if length overflows
        if summary:
            body = summary.get("summary_markdown", "") or ""
            if len(body) > hard_limit:
                print(
                    f"Summary for user {user_id} too long ({len(body)} chars > {hard_limit}), regenerating with stricter limit..."
                )
                try:
                    retry_summary = call_summary(is_retry=True, prompt_context=active_context)
                except SensitivePromptError as e:
                    if aggregated:
                        raise
                    print(f"[{user_id}] Sensitive prompt detected ({e}), regenerating with aggregated context...")
                    active_context = build_aggregated_prompt_context(
                        user_id=user_id,
                        user_data=user_data,
                        activity_metrics=activity_metrics,
                        award=award,
                        top_topics=top_topics,
                        user_messaging_style=user_messaging_style,
                        user_persona=user_persona,
                        topic_loyalty=topic_loyalty,
                        social_centrality=social_centrality,
                        checkin_streak_days=checkin_streak_days,
                        topic_labels_map=topic_labels_map,
                        topic_keywords_map=topic_keywords_map,
                        topic_metrics_extra_map=topic_metrics_extra_map,
                        topic_messages_map=topic_messages_map,
                        seq_to_topic=seq_to_topic,
                        max_input_tokens=max_input_tokens,
                        max_topics=max_topics,
                    )
                    aggregated = True
                    retry_summary = call_summary(is_retry=True, prompt_context=active_context)
                if retry_summary:
                    body = retry_summary.get("summary_markdown", "") or ""
                    # If still too long, trim to hard limit to avoid UI overflow
                    if len(body) > hard_limit:
                        trimmed = (body[: hard_limit - 1]).rstrip()
                        retry_summary["summary_markdown"] = trimmed + "…"
                        summary = retry_summary
                    else:
                        summary = retry_summary
        return summary
    except Exception as e:
        print(f"Error generating summary for {user_id}: {e}")
        return None

def run_user_summaries(
    out_dir: str,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model: str = "kimi-k2-thinking",
    max_users: int = 100,
    max_workers: int = 4,
    rate_limit_delay: Optional[float] = None,
    rpm: Optional[int] = 60,
    tpm: Optional[int] = 100_000,
    max_output_tokens: Optional[int] = None,
    max_retries: Optional[int] = None,
    retry_delay: Optional[float] = None,
    use_responses: Optional[bool] = None,
    reasoning_effort: Optional[str] = None,
    reasoning_max_tokens: Optional[int] = None,
    messages_path: Optional[str] = None,
    year: Optional[int] = None,
    max_input_tokens: int = 100_000,
    max_topics: int = 30,
    max_samples_per_topic: int = 12,
    max_context_windows_per_topic: int = 2,
    print_size_breakdown: bool = False,
    dry_run: bool = False,
):
    out_path = Path(out_dir)
    users_path = out_path / "users.json"
    metrics_path = out_path / "user_activity_metrics.json"
    messaging_style_path = out_path / "user_messaging_style.json"
    persona_path = out_path / "user_persona.json"
    topic_loyalty_path = out_path / "topic_loyalty.json"
    social_centrality_path = out_path / "social_centrality.json"
    checkin_streak_path = out_path / "user_checkin_streak_days.json"
    topic_metrics_extra_path = out_path / "topic_metrics_extra.json"
    topic_labels_path = out_path / "topics_labels_extra.json"
    topic_keywords_path = out_path / "topic_keywords.json"
    enriched_messages_path = out_path / "enriched_messages.jsonl"
    # Try to find awards in current or sibling dirs
    awards_path = out_path / "users_awards.json"
    if not awards_path.exists():
        # Try 1mo folder as fallback or check if it's in a different place
        # Assuming standard structure out_frontend vs out_frontend_1mo
        parent = out_path.parent
        possible_paths = list(parent.glob("*/users_awards.json"))
        if possible_paths:
            awards_path = possible_paths[0]
            
    topic_stats_path = out_path.parent / "out_topics" / "topic_stats.json"
    segments_path = out_path.parent / "out_topics" / "segments_with_topics.json"
    
    print(f"Loading data from {out_path}...")
    users = load_json(users_path)
    metrics = load_json(metrics_path)
    messaging_style = load_json(messaging_style_path) or {}
    user_persona = load_json(persona_path) or {}
    topic_loyalty = load_json(topic_loyalty_path) or {}
    social_centrality = load_json(social_centrality_path) or {}
    checkin_streaks = load_json(checkin_streak_path) or {}
    topic_metrics_extra = load_json(topic_metrics_extra_path) or {}
    topic_labels_extra = load_json(topic_labels_path) or {}
    topic_keywords = load_json(topic_keywords_path) or {}
    enriched_messages = load_jsonl(enriched_messages_path)
    awards_list = load_json(awards_path)
    topic_stats = load_json(topic_stats_path)
    segments = load_json(segments_path)
    
    if isinstance(topic_labels_extra, list):
        topic_labels_extra = {str(t["topic_id"]): t for t in topic_labels_extra if "topic_id" in t}

    if not users or not topic_stats or not segments:
        print("Missing required input files.")
        return

    topic_stats_map = {str(t["topic_id"]): t for t in topic_stats}

    # Index awards by user_id
    awards_map = {}
    if awards_list:
        for a in awards_list:
            awards_map[str(a["user_id"])] = a

    messages_by_seq: Dict[int, Dict[str, Any]] = {}
    if messages_path:
        messages_file = Path(messages_path)
    else:
        default_messages = Path("messages_12mo.json")
        messages_file = default_messages if default_messages.exists() else Path("messages.json")

    if messages_file.exists():
        _, messages = load_messages(str(messages_file), year=year)
        for msg in messages:
            seq = msg.get("seq")
            if seq is not None:
                messages_by_seq[int(seq)] = msg
    else:
        print(f"[warn] {messages_file} not found; summaries will not include message samples")

    topic_messages_map, seq_to_topic = build_topic_message_index(
        enriched_messages,
        messages_by_seq,
    )

    # Filter active users (e.g. > 50 messages)
    active_users = [
        uid for uid, u in users.items() 
        if u.get("message_count", 0) > 50
    ]
    
    # Sort by message count desc
    active_users.sort(key=lambda u: users[u].get("message_count", 0), reverse=True)
    active_users = active_users[:max_users]
    
    print(f"Generating summaries for {len(active_users)} users...")
    
    client = LLMClient(
        api_key=api_key,
        base_url=base_url,
        model=model,
        max_retries=max_retries,
        retry_delay=retry_delay,
        rate_limit_delay=rate_limit_delay,
        rpm=rpm,
        tpm=tpm,
        max_output_tokens=max_output_tokens,
        use_responses=use_responses,
        reasoning_effort=reasoning_effort,
        reasoning_max_tokens=reasoning_max_tokens,
    )

    results: Dict[str, Dict[str, Any]] = {}
    results_lock = threading.Lock()
    out_file = out_path / "user_annual_summaries.json"
    
    # Load existing results if file exists
    if out_file.exists():
        try:
            with open(out_file, "r", encoding="utf-8") as f:
                results = json.load(f)
            print(f"Loaded {len(results)} existing summaries from {out_file}")
        except Exception as e:
            print(f"Could not load existing summaries: {e}")
            results = {}
    
    def save_results_to_file():
        """Thread-safe save of all results to JSON file."""
        with results_lock:
            if not dry_run:
                with open(out_file, "w", encoding="utf-8") as f:
                    json.dump(results, f, ensure_ascii=False, indent=2)

    def worker(uid: str) -> Optional[tuple[str, Dict[str, Any]]]:
        user_data = users[uid]
        user_metrics = metrics.get(uid, {})
        user_award = awards_map.get(uid)
        user_style = messaging_style.get(uid)
        persona = user_persona.get(uid)
        loyalty = topic_loyalty.get(uid)
        centrality = social_centrality.get(uid)
        checkin_days = checkin_streaks.get(uid)

        top_topics = get_user_top_topics(uid, segments, topic_stats_map, top_k=40)
        if not top_topics:
            return None

        summary = generate_user_summary(
            uid,
            user_data,
            user_metrics,
            user_award,
            top_topics,
            user_style,
            persona,
            loyalty,
            centrality,
            checkin_days,
            topic_labels_extra,
            topic_keywords,
            topic_metrics_extra,
            topic_messages_map,
            seq_to_topic,
            client,
            max_input_tokens=max_input_tokens,
            max_topics=max_topics,
            max_samples_per_topic=max_samples_per_topic,
            max_context_windows_per_topic=max_context_windows_per_topic,
            print_size_breakdown=print_size_breakdown,
            dry_run=dry_run,
        )
        if summary:
            # Save immediately after generation
            with results_lock:
                results[uid] = summary
            save_results_to_file()
            print(f"✓ Saved summary for user {uid} ({users[uid].get('nickname', 'Unknown')})")
            return uid, summary
        return None

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(worker, uid): uid for uid in active_users}
        for fut in tqdm(as_completed(futures), total=len(futures)):
            res = fut.result()
            # Results already saved incrementally in worker, just update progress
            
    # Final save to ensure everything is persisted
    if not dry_run:
        save_results_to_file()
        print(f"✓ Final save: {len(results)} summaries saved to {out_file}")
    else:
        print(f"\nDRY RUN: Would have saved {len(results)} summaries")

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, help="Output directory (out_frontend)")
    parser.add_argument("--api-key", help="DashScope/OpenAI API Key")
    parser.add_argument("--base-url", default=None, help="OpenAI-compatible API base URL")
    parser.add_argument("--model", default="deepseek-v3.2", help="Model name")
    parser.add_argument("--max-users", type=int, default=100, help="Max users to process")
    parser.add_argument("--max-workers", type=int, default=4, help="Concurrency")
    parser.add_argument("--rate-limit-delay", type=float, default=None, help="Rate limit delay per call")
    parser.add_argument("--rpm", type=int, default=15000, help="Requests per minute limit")
    parser.add_argument("--tpm", type=int, default=1_200_000, help="Tokens per minute limit (rough estimate)")
    parser.add_argument("--max-output-tokens", type=int, default=None, help="Max output tokens per request")
    parser.add_argument("--max-retries", type=int, default=None, help="Max retries")
    parser.add_argument("--retry-delay", type=float, default=None, help="Base retry delay")
    parser.add_argument(
        "--use-responses",
        action="store_true",
        help="Use OpenAI responses API (recommended for reasoning models)",
    )
    parser.add_argument(
        "--reasoning-effort",
        default=None,
        help="Reasoning effort level for reasoning models (e.g. low/medium/high)",
    )
    parser.add_argument(
        "--reasoning-max-tokens",
        type=int,
        default=None,
        help="Reasoning token budget for reasoning models",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print full prompts without sending API requests",
    )
    parser.add_argument(
        "--messages",
        default=None,
        help="Path to the original messages (ChatLab JSONL export or messages.json)",
    )
    parser.add_argument(
        "--year",
        type=int,
        default=None,
        help="Only use messages sent in this year (default: all messages)",
    )
    parser.add_argument(
        "--max-input-tokens",
        type=int,
        default=150_000,
        help="Prompt input token budget per user (rough estimate)",
    )
    parser.add_argument(
        "--max-topics",
        type=int,
        default=45,
        help="Max topics to include in prompt context",
    )
    parser.add_argument(
        "--max-samples-per-topic",
        type=int,
        default=12,
        help="Max user message samples per topic",
    )
    parser.add_argument(
        "--max-context-windows-per-topic",
        type=int,
        default=2,
        help="Max context windows per topic",
    )
    parser.add_argument(
        "--print-size-breakdown",
        action="store_true",
        help="Print prompt size breakdown per user",
    )

    args = parser.parse_args()

    run_user_summaries(
        args.out,
        api_key=args.api_key,
        base_url=args.base_url,
        model=args.model,
        max_users=args.max_users,
        max_workers=args.max_workers,
        rate_limit_delay=args.rate_limit_delay,
        rpm=args.rpm,
        tpm=args.tpm,
        max_output_tokens=args.max_output_tokens,
        max_retries=args.max_retries,
        retry_delay=args.retry_delay,
        use_responses=args.use_responses if args.use_responses else None,
        reasoning_effort=args.reasoning_effort,
        reasoning_max_tokens=args.reasoning_max_tokens,
        messages_path=args.messages,
        year=args.year,
        max_input_tokens=args.max_input_tokens,
        max_topics=args.max_topics,
        max_samples_per_topic=args.max_samples_per_topic,
        max_context_windows_per_topic=args.max_context_windows_per_topic,
        print_size_breakdown=args.print_size_breakdown,
        dry_run=args.dry_run,
    )

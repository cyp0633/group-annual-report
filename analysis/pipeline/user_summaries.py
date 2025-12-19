import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

from tqdm import tqdm

# Length limits for user summaries
SOFT_CHAR_LIMIT = 320  # target length for the summary body
HARD_CHAR_LIMIT = 360  # overflow threshold that triggers regeneration/trim

# Allow running as a script (uv run ./analysis/pipeline/user_summaries.py ...)
if __package__ is None:  # pragma: no cover - script mode
    sys.path.append(str(Path(__file__).resolve().parent.parent))
    from pipeline.llm_client import LLMClient
else:
    from .llm_client import LLMClient

def build_system_prompt(soft_limit: int, hard_limit: int, is_retry: bool = False) -> str:
    """Construct the system prompt with explicit length guidance."""
    retry_prefix = ""
    if is_retry:
        retry_prefix = (
            f"【请务必执行】上次正文太长。必须把 summary_markdown 控制在 {soft_limit} 字以内，"
            f"超过 {hard_limit} 会被直接丢弃。删掉不重要的细节，句子也要更短。\n\n"
        )

    return (
        retry_prefix
        + f"""你是帮群友写年度总结的，要写得有意思，但别刻意搞笑。

写作要求：
1. 就像平时跟朋友聊天那样，不要想着「我要写个总结」
2. 从年度头衔（award_title）切入，但别把这个当框架硬套
3. 从top_topics里挑几个印象深的聊，别每个都提
4. 正文目标约 {soft_limit} 字，绝对不要超过 {hard_limit} 字；精简句子，删掉不重要的细节
5. 该损就损，但要损得自然，别为了押韵硬凑
6. 数字不用全报，有代表性的提一下就行
7. 网络梗少用，真想用就用大家都懂的
8. 不用每段都想着起承转合，想到哪说哪
9. 不要输出字数信息，也不要写提示语或免责声明

避免的坑：
- 别老是「表面XX实则XX」这种对比句式
- 别每句都想押韵或者对仗
- 别堆砌形容词，一个「狠」字够了别再加「精准」「致命」
- 别刻意找转折，有些事就是平铺直叙也挺好
- 别每个人都往「潜水但其实很厉害」那个方向写
- 如果感觉写不完，就优先保留最有意思的点，宁可少点也别超字数

输出格式（JSON）：
- summary_markdown: 总结正文
- one_liner: 一句话评价（要准，别玩文字游戏）
- keywords: 3-5个关键词

记住：像朋友间开玩笑，而不是写段子给观众看。"""
    )

def load_json(path: Path) -> Any:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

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

def generate_user_summary(
    user_id: str,
    user_data: Dict,
    activity_metrics: Dict,
    award: Optional[Dict],
    top_topics: List[Dict],
    client: LLMClient,
    temperature: float = 0.7,
    soft_limit: int = SOFT_CHAR_LIMIT,
    hard_limit: int = HARD_CHAR_LIMIT,
) -> Optional[Dict[str, Any]]:
    
    nickname = user_data.get("nickname", "Unknown")
    award_title = award.get("title", "无名之辈") if award else "潜水观察员"
    award_comment = award.get("comment", "") if award else ""
    
    # Construct context
    context = {
        "user_profile": {
            "nickname": nickname,
            "award_title": award_title,
            "award_comment": award_comment,
            "total_messages": user_data.get("message_count", 0),
            "active_days": activity_metrics.get("active_days", 0),
            "consistency_score": activity_metrics.get("consistency_factor", 0),
        },
        "top_topics": [
            {
                "title": t["title"],
                "summary": t["summary"],
                "participation_frequency": t["participation_count"],
                "time_period": f"{t['first_seen']} to {t['last_seen']}"
            }
            for t in top_topics
        ]
    }
    
    def call_summary(is_retry: bool = False) -> Optional[Dict[str, Any]]:
        system_prompt = build_system_prompt(soft_limit, hard_limit, is_retry=is_retry)
        user_prompt = json.dumps(context, ensure_ascii=False, indent=2)
        return client.call_json(
            prompt=user_prompt,
            system_prompt=system_prompt,
            temperature=temperature,
        )

    try:
        summary = call_summary()
        # Regenerate if length overflows
        if summary:
            body = summary.get("summary_markdown", "") or ""
            if len(body) > hard_limit:
                print(
                    f"Summary for user {user_id} too long ({len(body)} chars > {hard_limit}), regenerating with stricter limit..."
                )
                retry_summary = call_summary(is_retry=True)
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
    model: str = "Moonshot-Kimi-K2-Instruct",
    max_users: int = 100,
    max_workers: int = 4,
    rate_limit_delay: Optional[float] = None,
    max_retries: Optional[int] = None,
    retry_delay: Optional[float] = None,
):
    out_path = Path(out_dir)
    users_path = out_path / "users.json"
    metrics_path = out_path / "user_activity_metrics.json"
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
    awards_list = load_json(awards_path)
    topic_stats = load_json(topic_stats_path)
    segments = load_json(segments_path)
    
    if not users or not topic_stats or not segments:
        print("Missing required input files.")
        return

    topic_stats_map = {str(t["topic_id"]): t for t in topic_stats}

    # Index awards by user_id
    awards_map = {}
    if awards_list:
        for a in awards_list:
            awards_map[str(a["user_id"])] = a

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
        model=model,
        max_retries=max_retries,
        retry_delay=retry_delay,
        rate_limit_delay=rate_limit_delay,
    )

    results: Dict[str, Dict[str, Any]] = {}

    def worker(uid: str) -> Optional[tuple[str, Dict[str, Any]]]:
        user_data = users[uid]
        user_metrics = metrics.get(uid, {})
        user_award = awards_map.get(uid)

        top_topics = get_user_top_topics(uid, segments, topic_stats_map, top_k=40)
        if not top_topics:
            return None

        summary = generate_user_summary(
            uid,
            user_data,
            user_metrics,
            user_award,
            top_topics,
            client,
        )
        if summary:
            return uid, summary
        return None

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(worker, uid): uid for uid in active_users}
        for fut in tqdm(as_completed(futures), total=len(futures)):
            res = fut.result()
            if res:
                uid, summary = res
                results[uid] = summary
            
    # Save output
    out_file = out_path / "user_annual_summaries.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    
    print(f"Saved {len(results)} summaries to {out_file}")

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, help="Output directory (out_frontend)")
    parser.add_argument("--api-key", help="DashScope/OpenAI API Key")
    parser.add_argument("--model", default="Moonshot-Kimi-K2-Instruct", help="Model name")
    parser.add_argument("--max-users", type=int, default=100, help="Max users to process")
    parser.add_argument("--max-workers", type=int, default=4, help="Concurrency")
    parser.add_argument("--rate-limit-delay", type=float, default=None, help="Rate limit delay per call")
    parser.add_argument("--max-retries", type=int, default=None, help="Max retries")
    parser.add_argument("--retry-delay", type=float, default=None, help="Base retry delay")

    args = parser.parse_args()

    run_user_summaries(
        args.out,
        api_key=args.api_key,
        model=args.model,
        max_users=args.max_users,
        max_workers=args.max_workers,
        rate_limit_delay=args.rate_limit_delay,
        max_retries=args.max_retries,
        retry_delay=args.retry_delay,
    )

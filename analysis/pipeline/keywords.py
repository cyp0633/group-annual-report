#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Extract keywords from topics using jieba.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

try:
    import jieba
except ImportError:
    jieba = None


def load_stopwords(stopwords_path: Optional[str] = None) -> Set[str]:
    """Load stopwords from file or use default set."""
    stopwords: Set[str] = set()

    # Default Chinese stopwords (common ones)
    default_stopwords = {
        "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个",
        "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好",
        "自己", "这", "那", "他", "她", "它", "们", "这", "那", "这", "那", "这", "那",
        "啊", "呢", "吧", "吗", "哦", "嗯", "哈", "呀", "唉", "诶", "欸", "额", "呃",
        "确实", "可以", "是的", "对", "ok", "OK", "kk", "Kk", "kkk", "666", "6",
        "确实", "可以", "是的", "对", "ok", "OK", "kk", "Kk", "kkk", "666", "6",
        "确实", "可以", "是的", "对", "ok", "OK", "kk", "Kk", "kkk", "666", "6",
        "哈哈", "哈哈哈", "哈哈哈哈", "哈哈哈哈哈", "啊啊", "啊啊啊", "啊啊啊啊",
        "表情", "图片", "视频", "语音",
        "什么", "这个", "那个", "就是", "不是", "但是", "然后", "现在", "怎么", "时候",
        "我们", "你们", "他们", "因为", "所以", "其实", "这样", "那样", "一下",
    }

    stopwords.update(default_stopwords)

    if stopwords_path and Path(stopwords_path).exists():
        try:
            with open(stopwords_path, "r", encoding="utf-8") as f:
                for line in f:
                    word = line.strip()
                    if word:
                        stopwords.add(word)
        except Exception:
            pass

    return stopwords


def normalize_text_for_keywords(text: str) -> str:
    """Normalize text for keyword extraction."""
    if not text:
        return ""
    # Remove URLs
    text = re.sub(r"(https?://\S+|www\.\S+)", "", text)
    # Remove @ mentions
    text = re.sub(r"@[\w\-\u4e00-\u9fff]+", "", text)
    # Remove emoji placeholders
    text = re.sub(r"\[[^\]]{1,12}\]", "", text)
    # Remove role markers
    text = re.sub(r"【[^】]{1,10}】", "", text)
    # Normalize whitespace
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def is_valid_keyword(word: str, stopwords: Set[str]) -> bool:
    """Check if a word is a valid keyword."""
    if not word or len(word) < 2:
        return False
    if word in stopwords:
        return False
    # Filter single character (except Chinese)
    if len(word) == 1 and not "\u4e00" <= word <= "\u9fff":
        return False
    # Filter pure numbers
    if word.isdigit():
        return False
    # Filter URL/AT/EMOJI placeholders
    if word in ("<URL>", "<AT>", "<EMOJI>"):
        return False
    return True


def compute_topic_keywords(
    enriched_messages: List[Dict[str, Any]],
    topic_stats: Dict[int, Dict[str, Any]],
    min_messages_for_keywords: int = 100,
    keywords_topk: int = 30,
    stopwords_path: Optional[str] = None,
) -> Dict[int, Dict[str, Any]]:
    """
    Extract keywords for topics with sufficient messages.

    Args:
        enriched_messages: List of enriched messages
        topic_stats: Topic statistics dict
        min_messages_for_keywords: Minimum messages required to extract keywords
        keywords_topk: Number of top keywords to return
        stopwords_path: Path to stopwords file (optional)

    Returns:
        Dict mapping topic_id to {"topic_id": int, "top_terms": [{"term": str, "weight": float}]}
    """
    if jieba is None:
        print("[WARNING] jieba not installed, skipping keyword extraction")
        return {}

    stopwords = load_stopwords(stopwords_path)

    # Build topic -> messages mapping
    topic_messages: Dict[int, List[Dict]] = {}
    for msg in enriched_messages:
        topic_id = msg.get("topic_id")
        if topic_id is not None and topic_id != -1:
            topic_messages.setdefault(topic_id, []).append(msg)

    result = {}
    for topic_id, stats in topic_stats.items():
        if topic_id == -1:
            continue

        message_count = stats.get("messages", 0)
        if message_count < min_messages_for_keywords:
            continue

        msgs = topic_messages.get(topic_id, [])
        if len(msgs) < min_messages_for_keywords:
            continue

        # Collect all text for this topic
        all_text = []
        for msg in msgs:
            content = msg.get("content", "")
            if content:
                normalized = normalize_text_for_keywords(content)
                if normalized:
                    all_text.append(normalized)

        if not all_text:
            continue

        # Join and segment
        combined_text = " ".join(all_text)
        words = jieba.cut(combined_text, cut_all=False)

        # Count valid keywords
        word_counts = Counter()
        for word in words:
            word = word.strip()
            if is_valid_keyword(word, stopwords):
                word_counts[word] += 1

        # Get top terms (using TF as weight)
        total_words = sum(word_counts.values())
        top_terms = []
        for word, count in word_counts.most_common(keywords_topk):
            weight = count / max(total_words, 1)  # TF normalization
            top_terms.append({
                "term": word,
                "weight": round(weight, 6),
            })

        if top_terms:
            result[topic_id] = {
                "topic_id": topic_id,
                "top_terms": top_terms,
            }

    return result

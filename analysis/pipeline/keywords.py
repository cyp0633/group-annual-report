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
    """Load stopwords from file or use default set.
    
    Args:
        stopwords_path: Custom path to stopwords file. If None, auto-loads
                       stopwords.txt from the same directory.
    
    Returns:
        Set of stopwords to filter out
    """
    stopwords: Set[str] = set()

    # Auto-load stopwords.txt from the same directory
    if stopwords_path is None:
        module_dir = Path(__file__).parent
        default_path = module_dir / "stopwords.txt"
        if default_path.exists():
            stopwords_path = str(default_path)
    
    # Load from file if provided
    if stopwords_path and Path(stopwords_path).exists():
        try:
            with open(stopwords_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    # Skip comments and empty lines
                    if line and not line.startswith("#"):
                        stopwords.add(line)
        except Exception as e:
            print(f"[WARNING] Failed to load stopwords from {stopwords_path}: {e}")
    
    # Minimal fallback if file loading fails
    if not stopwords:
        stopwords = {
            "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都",
            "啊", "呢", "吧", "吗", "哦", "嗯", "哈",
            "这个", "那个", "怎么", "还是", "好像", "看看",
        }

    return stopwords


def normalize_text_for_keywords(text: str) -> str:
    """Normalize text for keyword extraction."""
    if not text:
        return ""
    # Unwrap contentful tags (keep content after colon)
    # e.g. <分享: Title> -> Title, <语音: Text> -> Text
    text = re.sub(r"<(?:文件|语音|精华消息|撤回消息|聊天记录|分享|动态)[^:]*: (.*?)>", r"\1", text)
    
    # Remove structural/empty tags
    # e.g. <AT 123>, <图片>, <表情>, <Markdown消息>, <引用消息>
    # Also <语音> (empty), <分享> (empty)
    text = re.sub(r"<(?:AT|图片|表情|系统消息|应用消息|Markdown消息|引用消息|动态消息|语音|分享)[^>]*>", "", text)

    # Remove URLS
    text = re.sub(r"(https?://\S+|www\.\S+)", "", text)
    text = re.sub(
        r"\b[\w.-]+\.(?:com|cn|net|org|io|edu|gov|co|ai|me|cc|tv|app|dev|top)\b",
        "",
        text,
        flags=re.IGNORECASE,
    )
    # Remove @ mentions (legacy format)
    text = re.sub(r"@[\w\-\u4e00-\u9fff]+", "", text)
    # Remove emoji placeholders
    text = re.sub(r"\[[^\]]{1,12}\]", "", text)
    # Remove role markers
    text = re.sub(r"【[^】]{1,10}】", "", text)
    # Normalize whitespace
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def is_valid_keyword(word: str, stopwords: Set[str]) -> bool:
    """Check if a word is a valid keyword with enhanced filtering.
    
    Args:
        word: The word to check
        stopwords: Set of stopwords to filter
    
    Returns:
        True if the word is a valid keyword, False otherwise
    """
    if not word:
        return False
    
    # Check stopwords first (most common case)
    if word in stopwords:
        return False

    lower_word = word.lower()
    if "http://" in lower_word or "https://" in lower_word or "www." in lower_word:
        return False
    if re.match(
        r"^[\w.-]+\.(?:com|cn|net|org|io|edu|gov|co|ai|me|cc|tv|app|dev|top)$",
        lower_word,
    ):
        return False
    if lower_word in {
        "jpg", "jpeg", "png", "gif", "bmp", "webp",
        "mp4", "mov", "avi", "mkv",
        "pdf", "ppt", "pptx", "doc", "docx", "xls", "xlsx",
        "zip", "rar", "7z", "tar", "gz", "txt",
    }:
        return False
    
    # Filter very short words (but keep single meaningful Chinese chars)
    if len(word) < 2:
        # Allow meaningful single Chinese characters (nouns, not particles)
        if len(word) == 1 and "\u4e00" <= word <= "\u9fff":
            # Still filter common single-char particles
            if word in {"的", "了", "在", "是", "我", "有", "和", "就", "不", "都", "很", "也"}:
                return False
            return True
        return False
    
    # Filter pure numbers and number-like patterns
    if word.isdigit():
        return False
    if re.match(r'^[0-9]+$', word):
        return False
    
    # Filter repeated character patterns (哈哈哈, hhh, etc.)
    if len(word) >= 2:
        # Check if all characters are the same
        if len(set(word)) == 1:
            return False
        # Check for AA pattern (看看, 想想)
        if len(word) == 2 and word[0] == word[1]:
            # These are verb reduplication, usually low-info
            return False
    
    # Filter pure punctuation or special chars
    if re.match(r'^[^\w\u4e00-\u9fff]+$', word):
        return False
    
    # Filter placeholder patterns
    if word in ("<URL>", "<AT>", "<EMOJI>", "<MEDIA>"):
        return False
    
    # Filter English single letters
    if len(word) == 1 and word.isalpha() and word.isascii():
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

#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Clean up text and pick valid words for the word clouds.
"""

import re
from pathlib import Path
from typing import Optional, Set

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
    # "What" goes with "what", but "IT" is not "it"
    if word in stopwords or (word.istitle() and word.lower() in stopwords):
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
    
    # Filter numbers with symbols (10%, 3.5) and codes or keys that someone pasted
    if not re.search(r'[^\W\d_]', word) or (word.isascii() and len(word) > 20):
        return False
    if len(word) >= 12 and re.match(r'(?=.*[a-z])(?=.*[A-Z])(?=.*\d)[\x00-\x7f]+$', word):
        return False

    # Filter placeholder patterns
    if word in ("<URL>", "<AT>", "<EMOJI>", "<MEDIA>"):
        return False
    
    # Filter English single letters
    if len(word) == 1 and word.isalpha() and word.isascii():
        return False
    
    return True

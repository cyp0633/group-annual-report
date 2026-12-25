#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Compute word frequency data for rendering word cloud images in the frontend.

This intentionally outputs frequencies (not raster images) so the Bun+Vite
frontend can render consistently without adding Python imaging dependencies.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    import jieba
except ImportError:
    jieba = None

from .keywords import is_valid_keyword, load_stopwords, normalize_text_for_keywords


@dataclass(frozen=True)
class WordCloudItem:
    term: str
    count: int


def _iter_valid_tokens(
    text: str,
    stopwords: set[str],
    min_word_length: int = 2,
) -> Iterable[str]:
    if not text:
        return []
    normalized = normalize_text_for_keywords(text)
    if not normalized:
        return []
    if jieba is None:
        return []

    tokens = (t.strip() for t in jieba.cut(normalized, cut_all=False))
    return (
        t
        for t in tokens
        if is_valid_keyword(t, stopwords) and len(t) >= min_word_length
    )


def _token_weight(token: str, min_word_length: int) -> int:
    length = len(token)
    return max(1, length - min_word_length + 1)


def _weighted_count(
    token: str,
    min_word_length: int,
    english_weight: float,
) -> float:
    base_weight = _token_weight(token, min_word_length)
    if token.isascii() and any(ch.isalpha() for ch in token):
        return max(0.1, base_weight * english_weight)
    return float(base_weight)


def _month_key(timestamp: str) -> Optional[str]:
    # Expected: "YYYY-MM-DD HH:MM:SS"
    if not timestamp or len(timestamp) < 7:
        return None
    year = timestamp[0:4]
    month = timestamp[5:7]
    if not (year.isdigit() and month.isdigit()):
        return None
    return f"{year}-{month}"


def compute_wordcloud_data(
    messages: List[Dict[str, Any]],
    *,
    stopwords_path: Optional[str] = None,
    monthly_topk: int = 800,
    yearly_user_topk: int = 800,
    include_msg_types: Tuple[str, ...] = ("text", "mixed", "image", "markdown"),
    min_word_length: int = 2,
    weight_by_length: bool = True,
    english_weight: float = 0.6,
    min_token_count: int = 2,
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[Dict[str, Any]]]]:
    """
    Compute:
      - monthly group word frequencies: { "YYYY-MM": [{term,count,weight}, ...] }
      - yearly per-user word frequencies: { "<user_id>": [{term,count,weight}, ...] }

    `count` is how often it was said. The order and the size on the page go by `weight`, in which
    a longer word counts more, as it says more.

    A message with a reply, a mention, a face or a picture beside its words is "mixed" or "image";
    the placeholders of those are taken out with the rest of the markup.
    """
    if jieba is None:
        return {}, {}

    stopwords = load_stopwords(stopwords_path)

    monthly: Dict[str, Counter[str]] = {}
    per_user: Dict[str, Counter[str]] = {}
    said: Dict[str, Counter[str]] = {}  # like the two above together, without the weights
    spellings: Dict[str, Counter[str]] = {}  # deepseek and DeepSeek are one word, shown as most people write it

    for msg in messages:
        msg_type = msg.get("msg_type")
        if include_msg_types and msg_type not in include_msg_types:
            continue
        content = msg.get("content")
        if not isinstance(content, str) or not content.strip():
            continue

        tokens = list(_iter_valid_tokens(content, stopwords, min_word_length))
        if not tokens:
            continue

        mk = _month_key(msg.get("timestamp", ""))
        sender = msg.get("sender_qq")
        for token in tokens:
            word = token.lower()
            spellings.setdefault(word, Counter())[token] += 1
            weight = _weighted_count(token, min_word_length, english_weight) if weight_by_length else 1
            if mk:
                monthly.setdefault(mk, Counter())[word] += weight
                said.setdefault(mk, Counter())[word] += 1
            if sender is not None:
                per_user.setdefault(str(sender), Counter())[word] += weight
                said.setdefault(str(sender), Counter())[word] += 1

    def top(key: str, counter: Counter[str], k: int) -> List[Dict[str, Any]]:
        items = [
            {"term": spellings[word].most_common(1)[0][0], "count": said[key][word], "weight": int(round(c))}
            for word, c in counter.most_common()
            if c >= min_token_count
        ]
        return items[:k]

    monthly_out = {mk: top(mk, counter, monthly_topk) for mk, counter in monthly.items()}
    per_user_out = {uid: top(uid, counter, yearly_user_topk) for uid, counter in per_user.items()}

    return monthly_out, per_user_out

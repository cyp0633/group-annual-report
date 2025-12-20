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
    enriched_messages: List[Dict[str, Any]],
    *,
    stopwords_path: Optional[str] = None,
    monthly_topk: int = 800,
    yearly_user_topk: int = 800,
    include_msg_types: Tuple[str, ...] = ("text", "markdown"),
    min_word_length: int = 2,
    weight_by_length: bool = True,
    english_weight: float = 0.6,
    min_token_count: int = 2,
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[Dict[str, Any]]]]:
    """
    Compute:
      - monthly group word frequencies: { "YYYY-MM": [{term,count}, ...] }
      - yearly per-user word frequencies: { "<user_id>": [{term,count}, ...] }
    """
    if jieba is None:
        return {}, {}

    stopwords = load_stopwords(stopwords_path)

    monthly: Dict[str, Counter[str]] = {}
    per_user: Dict[str, Counter[str]] = {}

    for msg in enriched_messages:
        if msg.get("is_noise") is True:
            continue
        msg_type = msg.get("msg_type")
        if include_msg_types and msg_type not in include_msg_types:
            continue
        content = msg.get("content")
        if not isinstance(content, str) or not content.strip():
            continue

        tokens = list(_iter_valid_tokens(content, stopwords, min_word_length))
        if not tokens:
            continue

        ts = msg.get("timestamp", "")
        mk = _month_key(ts)
        if mk:
            counter = monthly.setdefault(mk, Counter())
            for token in tokens:
                if weight_by_length:
                    counter[token] += _weighted_count(token, min_word_length, english_weight)
                else:
                    counter[token] += 1

        sender = msg.get("sender_qq")
        if sender is not None:
            counter = per_user.setdefault(str(sender), Counter())
            for token in tokens:
                if weight_by_length:
                    counter[token] += _weighted_count(token, min_word_length, english_weight)
                else:
                    counter[token] += 1

    monthly_out: Dict[str, List[Dict[str, Any]]] = {}
    for mk, counter in monthly.items():
        items = [
            {"term": t, "count": int(round(c))}
            for t, c in counter.most_common()
            if c >= min_token_count
        ]
        monthly_out[mk] = items[:monthly_topk]

    per_user_out: Dict[str, List[Dict[str, Any]]] = {}
    for uid, counter in per_user.items():
        items = [
            {"term": t, "count": int(round(c))}
            for t, c in counter.most_common()
            if c >= min_token_count
        ]
        per_user_out[uid] = items[:yearly_user_topk]

    return monthly_out, per_user_out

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
) -> Iterable[str]:
    if not text:
        return []
    normalized = normalize_text_for_keywords(text)
    if not normalized:
        return []
    if jieba is None:
        return []

    tokens = (t.strip() for t in jieba.cut(normalized, cut_all=False))
    return (t for t in tokens if is_valid_keyword(t, stopwords))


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

        tokens = list(_iter_valid_tokens(content, stopwords))
        if not tokens:
            continue

        ts = msg.get("timestamp", "")
        mk = _month_key(ts)
        if mk:
            monthly.setdefault(mk, Counter()).update(tokens)

        sender = msg.get("sender_qq")
        if sender is not None:
            per_user.setdefault(str(sender), Counter()).update(tokens)

    monthly_out: Dict[str, List[Dict[str, Any]]] = {}
    for mk, counter in monthly.items():
        monthly_out[mk] = [{"term": t, "count": int(c)} for t, c in counter.most_common(monthly_topk)]

    per_user_out: Dict[str, List[Dict[str, Any]]] = {}
    for uid, counter in per_user.items():
        per_user_out[uid] = [{"term": t, "count": int(c)} for t, c in counter.most_common(yearly_user_topk)]

    return monthly_out, per_user_out


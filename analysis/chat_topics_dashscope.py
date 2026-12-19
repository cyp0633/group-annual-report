#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
chat_topics_dashscope.py

从 QQ 群聊记录（ChatLab JSONL，或 extract.py 导出的 messages.json）做：
1) 合并连发 -> utterances
2) 用 DashScope text-embedding-v4 对 utterances 向量化（落盘 memmap，支持断点复用）
3) 时间硬边界 + 语义软边界 -> 切成 segments
4) 关键改动：对每个 segment 构造“压缩文本”后再次调用 text-embedding-v4 得到 segment 向量
5) UMAP 降维 + HDBSCAN 聚类（或 fallback DBSCAN）
6) 可选：用 qwen3-rerank 做 topic 合并去碎片
7) 导出 segments_with_topics.json / topic_stats.json /（可选）merged_topic_map.json

依赖：
  pip install numpy scikit-learn requests
可选（强烈建议）：
  pip install umap-learn hdbscan
"""

from __future__ import annotations
import os
import re
import sys
import json
import time
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import requests
from openai import OpenAI

if not __package__:  # run as a script: python analysis/chat_topics_dashscope.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis.pipeline.io import load_messages


# ----------------------------
# DashScope endpoints
# ----------------------------
DASHSCOPE_EMBED_URL = "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding"
DASHSCOPE_RERANK_URL = (
    "https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank"
)


# ----------------------------
# Text normalization
# ----------------------------
_re_ws = re.compile(r"\s+")
_re_url = re.compile(r"(https?://\S+|www\.\S+)")
_re_at = re.compile(r"@[\w\-\u4e00-\u9fff]+")
_re_emoji_like = re.compile(r"\[[^\]]{1,12}\]")  # e.g. [图片] [表情]
_re_long_punct = re.compile(r"([!?。！？,.，…])\1{2,}")
_re_low_info = re.compile(
    r"^(?:"
    r"[!?？。…]+|"
    r"(?:哈){2,}|"
    r"(?:草){1,3}|"
    r"(?:嗯|哦|啊|唉|诶|欸|额|呃){1,4}|"
    r"(?:好|行|可以|确实|是的|对|ok|OK|kk|Kk|kkk|666|6){1,2}"
    r")$"
)
_re_role_tag = re.compile(r"【[^】]{1,10}】")  # 【发言】【引用】【回复对象】等
# 新增：匹配 purely operational tags (e.g. <图片>, <语音>, <语音 12s>, <表情>, <提示: ...>)
# 注意：<分享: ...> 和 <文件: ...> 通常包含语义，不视为 noise
_re_ops_tags = re.compile(
    r"^(?:"
    r"<图片>|"
    r"<表情(?:: [^>]*)?>|"  # 匹配 <表情> 或 <表情: 捂脸>
    r"<语音(?: \d+s)?>|"  # 匹配 <语音> 或 <语音 12s>
    r"<提示: .*?>"        # 匹配 <提示: ...>
    r")$"
)


def normalize_text(s: str) -> str:
    if not s:
        return ""
    s = str(s).strip()
    s = _re_url.sub(" <URL> ", s)
    s = _re_at.sub(" <AT> ", s)
    s = _re_emoji_like.sub(" <EMOJI> ", s)
    s = _re_ws.sub(" ", s)
    s = _re_long_punct.sub(r"\1\1", s)
    return s.strip()


def parse_ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts)  # "YYYY-mm-dd HH:MM:SS"


def l2_normalize(x: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    n = np.linalg.norm(x, axis=1, keepdims=True)
    return x / np.maximum(n, eps)


def safe_text(t: str) -> str:
    t = (t or "").strip()
    return t if t else "（空）"


def strip_role_markers(t: str) -> str:
    """
    去掉 utterance 文本里的结构标记（【发言】/【引用】/【回复对象】等），
    让“低信息识别/信息量评分”聚焦真实内容。
    """
    t = (t or "").strip()
    if not t:
        return ""
    t = _re_role_tag.sub("", t)
    # 保留占位符本身（<URL>/<AT>/<EMOJI>/<图片>/<语音...>），交给 normalize_text 进一步处理
    t = _re_ws.sub(" ", t).strip()
    return t


def is_low_info_text(t: str) -> bool:
    """
    粗粒度过滤“水词/复读”：避免 segment embedding 被大量“确实/哈哈/？”这种淹没。
    只在构造 segment 压缩文本时用，不影响原始消息内容。
    """
    t = strip_role_markers(t)
    t = normalize_text(t).strip()
    if not t:
        return True
    
    # 新增：检查是否为纯 operational tag
    if _re_ops_tags.match(t):
        return True
        
    # 低信息短句
    if len(t) <= 6 and _re_low_info.match(t):
        return True
    # 纯标点 / 纯URL占位也视为低信息
    if all(ch in "!?？。…,.，" for ch in t):
        return True
    if t in ("<URL>", "<AT>", "<EMOJI>"):
        return True
    return False


def segment_is_low_info(seg_text: str, min_chars: int = 10) -> bool:
    """
    segment 级低信息判断：用于把“草/6/确实/…”这类段落直接打回噪声(-1)，
    避免它们形成巨大“垃圾topic”（即使在 embedding 空间它们也会很内聚）。
    """
    t = strip_role_markers(seg_text)
    t = normalize_text(t)
    if not t:
        return True
    
    # 新增：检查是否为纯 operational tag (segment级)
    if _re_ops_tags.match(t):
        return True

    if len(t) < int(min_chars):
        return True
    # 过滤“几乎全是占位符”的情况
    if t.replace("<URL>", "").replace("<AT>", "").replace("<EMOJI>", "").strip() == "":
        return True
    # 很短且匹配低信息模式
    if len(t) <= 12 and _re_low_info.match(t):
        return True
    return False


# ----------------------------
# Data structures
# ----------------------------
@dataclass
class Utterance:
    start_ts: datetime
    end_ts: datetime
    sender_qq: int
    sender_nickname: str
    seqs: List[int]
    text: str
    msg_count: int


@dataclass
class Segment:
    start_ts: datetime
    end_ts: datetime
    utter_idx: List[int]
    msg_count: int
    participants: List[int]
    text_preview: str
    topic_id: int = -1


# ----------------------------
# IO
# ----------------------------
def build_seq_lookup(messages: List[Dict[str, Any]]) -> Dict[int, str]:
    seq_to_text: Dict[int, str] = {}
    for m in messages:
        seq = m.get("seq")
        if seq is None:
            continue
        t = normalize_text(m.get("content", ""))
        if t:
            seq_to_text[int(seq)] = t
    return seq_to_text


def message_to_text(m: Dict[str, Any], seq_to_text: Dict[int, str]) -> str:
    content = normalize_text(m.get("content", ""))
    quote_text = normalize_text(m.get("quote_text", ""))  # may be missing
    if not quote_text:
        qseq = m.get("quote_seq")
        if qseq is not None:
            quote_text = seq_to_text.get(int(qseq), "")

    reply_text = ""
    rseq = m.get("reply_seq")
    if rseq is not None:
        reply_text = seq_to_text.get(int(rseq), "")

    parts = []
    if quote_text:
        parts.append(f"【引用】{quote_text}")
    if reply_text and reply_text != quote_text:
        parts.append(f"【回复对象】{reply_text}")
    if content:
        parts.append(f"【发言】{content}")
    return "\n".join(parts).strip()


# ----------------------------
# Utterance building (merge bursts)
# ----------------------------
def build_utterances(
    messages: List[Dict[str, Any]],
    seq_to_text: Dict[int, str],
    merge_seconds: int = 45,
    max_utter_chars: int = 1200,
) -> List[Utterance]:
    messages_sorted = sorted(
        messages, key=lambda m: (m.get("timestamp", ""), int(m.get("seq", 0) or 0))
    )

    utts: List[Utterance] = []
    cur: Optional[Utterance] = None

    for m in messages_sorted:
        ts_raw = m.get("timestamp")
        if not ts_raw:
            continue
        try:
            ts = parse_ts(ts_raw)
        except Exception:
            continue

        sender = int(m.get("sender_qq", -1))
        nick = str(m.get("sender_nickname", "") or "")
        seq = int(m.get("seq", -1) or -1)

        text = message_to_text(m, seq_to_text)
        if not text:
            continue

        if cur is None:
            cur = Utterance(ts, ts, sender, nick, [seq], text, 1)
            continue

        gap = (ts - cur.end_ts).total_seconds()
        same_sender = sender == cur.sender_qq

        if same_sender and gap <= merge_seconds and len(cur.text) < max_utter_chars:
            cur.end_ts = ts
            cur.seqs.append(seq)
            cur.msg_count += 1
            cur.text = (cur.text + "\n" + text).strip()
        else:
            utts.append(cur)
            cur = Utterance(ts, ts, sender, nick, [seq], text, 1)

    if cur is not None:
        utts.append(cur)

    return utts


# ----------------------------
# Rate limiter for API calls
# ----------------------------
class RateLimiter:
    """
    Rate limiter that respects RPM (requests per minute) and TPM (tokens per minute) limits.
    Uses a sliding window approach to track usage.
    """
    def __init__(self, rpm: int = 1800, tpm: int = 1200000, window_seconds: int = 60):
        self.rpm = rpm
        self.tpm = tpm
        self.window_seconds = window_seconds
        self.request_times = deque()  # timestamps of requests
        self.token_times = deque()  # (timestamp, tokens) pairs
        self.lock = Lock()
    
    def _clean_old_entries(self):
        """Remove entries outside the time window."""
        now = time.time()
        cutoff = now - self.window_seconds
        
        # Clean request times
        while self.request_times and self.request_times[0] < cutoff:
            self.request_times.popleft()
        
        # Clean token times
        while self.token_times and self.token_times[0][0] < cutoff:
            self.token_times.popleft()
    
    def _estimate_tokens(self, texts: List[str]) -> int:
        """
        Estimate token count from texts.
        Conservative estimate: ~1 token per 3-4 characters for Chinese/English mixed text.
        """
        total_chars = sum(len(t) for t in texts)
        # Use conservative estimate: 1 token per 3 chars
        return max(1, total_chars // 3)
    
    def wait_if_needed(self, texts: List[str], extra_tokens: int = 0) -> int:
        """
        Wait if necessary to respect rate limits.
        Should be called before making an API request.
        """
        estimated_tokens = self._estimate_tokens(texts) + max(0, int(extra_tokens))
        while True:
            wait_time = 0.0
            with self.lock:
                self._clean_old_entries()
                now = time.time()

                # RPM: wait until the oldest request expires from the window
                if len(self.request_times) >= self.rpm and self.request_times:
                    oldest_request = float(self.request_times[0])
                    wait_time = max(wait_time, self.window_seconds - (now - oldest_request))

                # TPM: wait until enough tokens expire from the window
                current_tokens = sum(tokens for _, tokens in self.token_times)
                overflow = (current_tokens + estimated_tokens) - self.tpm
                if overflow > 0 and self.token_times:
                    tokens_removed = 0
                    tpm_wait = 0.0
                    for ts, tokens in self.token_times:
                        tokens_removed += tokens
                        if tokens_removed >= overflow:
                            tpm_wait = self.window_seconds - (now - float(ts))
                            break
                    wait_time = max(wait_time, tpm_wait)

                if wait_time <= 0:
                    self.request_times.append(now)
                    self.token_times.append((now, estimated_tokens))
                    return estimated_tokens

            time.sleep(max(0.01, float(wait_time)))


# ----------------------------
# DashScope HTTP helpers
# ----------------------------
class DashScopeClient:
    def __init__(
        self, 
        api_key: str, 
        timeout: int = 120, 
        max_retries: int = 8,
        rate_limiter: Optional[RateLimiter] = None,
        verbose: bool = False
    ):
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.rate_limiter = rate_limiter
        self.verbose = verbose

    def _post_json(self, url: str, payload: dict) -> dict:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        last_err = None
        for attempt in range(self.max_retries):
            try:
                resp = requests.post(
                    url, headers=headers, json=payload, timeout=self.timeout
                )
                if resp.status_code == 200:
                    return resp.json()
                
                # Handling errors
                err_msg = f"HTTP {resp.status_code}: {resp.text[:1000]}"
                if self.verbose:
                    print(f"[DashScope] Attempt {attempt+1}/{self.max_retries} failed: {err_msg}")

                if resp.status_code in (429, 500, 502, 503, 504):
                    # For retryable errors, we capture the error but continue only if we have retries left
                    last_err = RuntimeError(err_msg) # Capture this as the potential final error
                    wait = min(60.0, (2**attempt) + float(np.random.rand()) * 2) # Exponential backoff
                    time.sleep(wait)
                    continue
                
                # Non-retryable error
                raise RuntimeError(err_msg)
            
            except Exception as e:
                last_err = e
                if self.verbose:
                    print(f"[DashScope] Attempt {attempt+1}/{self.max_retries} exception: {e}")
                wait = min(60.0, (2**attempt) + float(np.random.rand()) * 2)
                time.sleep(wait)
        
        if last_err is None:
            last_err = RuntimeError("Unknown error (no exception or HTTP error captured)")
        raise RuntimeError(f"DashScope request failed after {self.max_retries} retries. Last error: {last_err}")

    def embed(
        self,
        texts: List[str],
        model: str = "text-embedding-v4",
        dimension: Optional[int] = 768,
    ) -> np.ndarray:
        """
        DashScope services embedding 接口：input.texts
        注意：该接口对"列表输入"通常要求单次 <= 10 条（建议 batch <= 10）
        """
        if not texts:
            raise ValueError("embed(): texts is empty")

        texts = [safe_text(t) for t in texts]

        # Apply rate limiting if configured
        if self.rate_limiter:
            self.rate_limiter.wait_if_needed(texts)

        payload = {
            "model": model,
            "input": {"texts": texts},
            "parameters": {"output_type": "dense"},
        }
        if dimension is not None:
            payload["parameters"]["dimension"] = int(dimension)

        data = self._post_json(DASHSCOPE_EMBED_URL, payload)

        embs = data.get("output", {}).get("embeddings", [])
        if not embs:
            raise RuntimeError(f"Unexpected embedding response: {str(data)[:800]}")

        # 兼容字段：embedding 或 vector
        embs_sorted = sorted(embs, key=lambda x: int(x.get("text_index", 0)))
        rows = []
        for e in embs_sorted:
            vec = e.get("embedding", None)
            if vec is None:
                vec = e.get("vector", None)
            if vec is None:
                raise RuntimeError(f"Missing embedding/vector field in: {e.keys()}")
            rows.append(vec)

        vecs = np.array(rows, dtype=np.float32)
        vecs = l2_normalize(vecs)
        return vecs

    def rerank(
        self,
        query: str,
        documents: List[str],
        model: str = "qwen3-rerank",
        top_n: Optional[int] = None,
        return_documents: bool = False,
        instruct: Optional[str] = "根据查询筛选相关文档",
    ) -> List[Tuple[int, float]]:
        params: Dict[str, Any] = {"return_documents": bool(return_documents)}
        if top_n is not None:
            params["top_n"] = int(top_n)
        if instruct:
            params["instruct"] = instruct

        payload = {
            "model": model,
            "input": {
                "query": safe_text(query),
                "documents": [safe_text(d) for d in documents],
            },
            "parameters": params,
        }
        data = self._post_json(DASHSCOPE_RERANK_URL, payload)
        outp = data.get("output", {}) or {}

        out: List[Tuple[int, float]] = []

        # 兼容格式 A：output.sorted_documents = [{index/..., score, text?...}, ...]
        sd = outp.get("sorted_documents", None)
        if isinstance(sd, list) and sd:
            for item in sd:
                score = float(item.get("score", item.get("relevance_score", 0.0)))
                idx = item.get(
                    "index", item.get("doc_index", item.get("document_index", None))
                )
                if idx is None:
                    txt = item.get("text", None)
                    if txt is not None:
                        try:
                            idx = documents.index(txt)
                        except ValueError:
                            idx = None
                if idx is not None:
                    out.append((int(idx), score))

        # 兼容格式 B：output.results = [{index, relevance_score}, ...]
        if not out:
            results = outp.get("results", None)
            if isinstance(results, list) and results:
                for item in results:
                    idx = item.get("index", None)
                    score = item.get("relevance_score", item.get("score", None))
                    if idx is None or score is None:
                        continue
                    out.append((int(idx), float(score)))

        if not out:
            raise RuntimeError(f"Unexpected rerank response: {str(data)[:800]}")

        out.sort(key=lambda x: x[1], reverse=True)
        return out


# ----------------------------
# Embedding to memmap (utterances)
# ----------------------------
def embed_utterances_to_memmap(
    client: DashScopeClient,
    utts: List[Utterance],
    out_path: str,
    model: str = "text-embedding-v4",
    dimension: int = 768,
    batch_size: int = 10,
    max_chars_per_text: int = 1200,
    dtype: str = "float16",
    max_workers: int = 30,
    stop_on_error: bool = True,
    verbose: bool = False,
) -> np.memmap:
    """
    Writes (N, dimension) to out_path as memmap. If file exists and size matches, reuse.
    Uses concurrent processing to maximize throughput while respecting rate limits.
    """
    batch_size = min(int(batch_size), 10)  # 强制 <= 10，避免服务端拒绝
    n = len(utts)
    dt = np.float16 if dtype == "float16" else np.float32

    expected_bytes = n * dimension * np.dtype(dt).itemsize
    
    # Try to reuse existing file
    mode = "w+"
    if os.path.exists(out_path):
        if os.path.getsize(out_path) == expected_bytes:
            print(f"[embed-utt] Found existing memmap {out_path}, attempting to resume...")
            mode = "r+"
        else:
            print(f"[embed-utt] Existing file size mismatch. Overwriting {out_path}.")

    vecs = np.memmap(out_path, mode=mode, dtype=dt, shape=(n, dimension))
    
    # Check progress
    start_time = time.time()
    
    # We scan for the first "empty" vector to resume from
    # Heuristic: check norm of vectors. If norm < 1e-6, it's likely empty (since embeddings are normalized)
    # Checking everything might be slow if large, but faster than re-embedding.
    # We check in chunks to be efficient.
    first_empty_index = 0
    if mode == "r+":
        # Check in chunks of 1000
        chunk_check = 1000
        found_end = False
        for i in range(0, n, chunk_check):
            chunk = vecs[i : i + chunk_check]
            # Simple check: check if the first element of each vector is non-zero (heuristic)
            # or check norm. 
            # embeddings are unit length, so sum(abs(v)) should be > 0.
            sums = np.sum(np.abs(chunk), axis=1)
            zeros = np.where(sums < 1e-6)[0]
            if len(zeros) > 0:
                first_empty_index = i + zeros[0]
                found_end = True
                break
        if not found_end:
            first_empty_index = n
        
        if first_empty_index > 0:
            print(f"[embed-utt] Resuming from item {first_empty_index}/{n} (skipped {first_empty_index} items)")
    
    def vlog(msg: str) -> None:
        if verbose:
            print(msg)

    def vlog(msg: str) -> None:
        if verbose:
            print(msg)

    # Prepare batch indices
    # Only process batches that contain any empty items
    batch_indices = []
    
    # Align start to batch boundaries
    resume_start = (first_empty_index // batch_size) * batch_size
    
    for start in range(resume_start, n, batch_size):
        end = min(n, start + batch_size)
        batch_indices.append((start, end))
    
    total_batches = len(batch_indices)
    if total_batches == 0:
        print("[embed-utt] All items already embedded.")
        return vecs

    print(f"[embed-utt] Processing {total_batches} batches (from item {resume_start} to {n})...")

    completed = 0
    lock = Lock()
    batch_id_map = {start: i + 1 for i, (start, _) in enumerate(batch_indices)}
    stop_event = False
    
    def process_batch(start_end):
        start, end = start_end
        if stop_event:
            return start, end
        batch_id = batch_id_map.get(start, -1)
        vlog(f"[embed-utt][batch {batch_id}/{total_batches}] start {start}-{end}")
        texts = [
            safe_text(utts[i].text[:max_chars_per_text]) for i in range(start, end)
        ]
        
        # Retry loop is inside client.embed
        emb = client.embed(
            texts=texts, model=model, dimension=dimension
        )  # float32 normalized
        
        with lock:
            vecs[start:end, :] = emb.astype(dt, copy=False)
            # Flush periodically to save progress
            nonlocal completed
            completed += 1
            if completed % 20 == 0:
                vecs.flush()
                print(f"[embed-utt] {completed}/{total_batches} batches done...")
            elif completed == total_batches:
                vecs.flush()
                print(f"[embed-utt] {completed}/{total_batches} batches done (Finished).")
        return start, end
    
    # Process batches concurrently
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        batch_iter = iter(batch_indices)
        futures: Dict[Any, Tuple[int, int]] = {}

        def submit_next() -> None:
            try:
                bi = next(batch_iter)
            except StopIteration:
                return
            fut = executor.submit(process_batch, bi)
            futures[fut] = bi

        for _ in range(min(max_workers, total_batches)):
            submit_next()

        while futures:
            done = next(as_completed(futures))
            start, end = futures.pop(done)
            try:
                done.result()
            except Exception as e:
                print(f"[embed-utt] Error processing batch {start}-{end}: {e}")
                if stop_on_error:
                    stop_event = True
                    for pending in futures:
                        pending.cancel()
                    print("[embed-utt] Early stop triggered; canceled pending batches.")
                    raise
            if stop_event:
                break
            submit_next()

    return vecs


# ----------------------------
# Segmentation: time hard boundary + semantic soft boundary
# ----------------------------
def cosine_sim_normed(a: np.ndarray, b: np.ndarray) -> float:
    # a, b L2-normalized
    return float(np.dot(a, b))


def build_segments(
    utts: List[Utterance],
    utt_vecs_mm: np.memmap,
    hard_gap_seconds: int = 8 * 60,
    sim_threshold: float = 0.45,
    min_utts_per_segment: int = 4,
    min_seconds_before_split: int = 0,
    max_preview_chars: int = 220,
) -> List[Segment]:
    """
    Pass A: 激进切分。
    利用 min_seconds_before_split=0 和 并发检测，尽可能把不同话题切开。
    后续会有 Pass B (merge_adjacent_segments) 把切碎的同一话题拼回来。
    """
    n = len(utts)
    assert n == utt_vecs_mm.shape[0]

    segs: List[Segment] = []

    cur_idx: List[int] = []
    cur_msg_count = 0
    cur_participants: set[int] = set()
    cur_start = utts[0].start_ts
    cur_end = utts[0].end_ts

    centroid = utt_vecs_mm[0].astype(np.float32)
    centroid = centroid / max(np.linalg.norm(centroid), 1e-12)

    def flush():
        nonlocal cur_idx, cur_msg_count, cur_participants, cur_start, cur_end
        if not cur_idx:
            return
        preview = " ".join(utts[i].text.replace("\n", " ") for i in cur_idx[:3])
        preview = preview[:max_preview_chars] + (
            "…" if len(preview) > max_preview_chars else ""
        )
        segs.append(
            Segment(
                start_ts=cur_start,
                end_ts=cur_end,
                utter_idx=list(cur_idx),
                msg_count=int(cur_msg_count),
                participants=sorted(cur_participants),
                text_preview=preview,
                topic_id=-1,
            )
        )

    for i in range(n):
        u = utts[i]
        v = utt_vecs_mm[i].astype(np.float32)

        if not cur_idx:
            cur_idx = [i]
            cur_msg_count = u.msg_count
            cur_participants = {u.sender_qq}
            cur_start = u.start_ts
            cur_end = u.end_ts
            centroid = v / max(np.linalg.norm(v), 1e-12)
            continue

        gap = (u.start_ts - cur_end).total_seconds()
        seg_len = len(cur_idx)
        seg_age = (cur_end - cur_start).total_seconds()

        hard_split = gap >= hard_gap_seconds

        sim = cosine_sim_normed(v, centroid)
        soft_split = (
            (seg_len >= min_utts_per_segment)
            and (seg_age >= min_seconds_before_split)
            and (sim < sim_threshold)
            and (gap >= 5)
        )

        # [新增步骤2] 并发检测：如果最近6条里说话人 >= 3，且相似度低 -> 降低切分门槛
        # 这里简化处理：如果是“高并发混合区”，我们允许更容易切分
        if (not hard_split) and (not soft_split) and (seg_len >= 4):
            # 检查最近窗口的并发度
            window_size = 6
            start_chk = max(0, len(cur_idx) - window_size)
            recent_idx = cur_idx[start_chk:]
            recent_senders = set(utts[k].sender_qq for k in recent_idx)
            if len(recent_senders) >= 3:
                # 并发高，稍微放宽切分条件
                # 例如：如果 sim < (threshold + 0.10) 且 seg_len >= 4 即可切
                # 这里的逻辑是：本来 0.45 才切，现在 0.55 就切，因为人多嘴杂容易串台
                relaxed_threshold = sim_threshold + 0.10
                if sim < relaxed_threshold and gap >= 2:
                    soft_split = True

        if hard_split or soft_split:
            flush()
            cur_idx = [i]
            cur_msg_count = u.msg_count
            cur_participants = {u.sender_qq}
            cur_start = u.start_ts
            cur_end = u.end_ts
            centroid = v / max(np.linalg.norm(v), 1e-12)
        else:
            cur_idx.append(i)
            cur_msg_count += u.msg_count
            cur_participants.add(u.sender_qq)
            cur_end = u.end_ts

            k = len(cur_idx)
            centroid = (centroid * (k - 1) + v) / k
            centroid = centroid / max(np.linalg.norm(centroid), 1e-12)

    flush()
    return segs


def merge_adjacent_segments(
    segs: List[Segment],
    seg_vecs: np.ndarray,  # 注意：这时还没生成 segment embedding，需传入 utterance embedding 或 临时计算 centroid
    utts: List[Utterance],
    utt_vecs_mm: np.memmap,
    sim_threshold: float = 0.80,
    max_gap_seconds: float = 60.0,
    max_utts: int = 150,
) -> List[Segment]:
    """
    Pass B: 相邻段回并（防碎片）。
    """
    if not segs:
        return []

    # 预计算每个 segment 的 centroid (基于 utt_vecs)
    # 这样做比重新跑一遍 dashscope embedding 便宜且快，且足以用于相邻合并
    seg_centroids = []
    for s in segs:
        # s.utter_idx
        vs = utt_vecs_mm[s.utter_idx]
        if len(vs) == 0:
            c = np.zeros(utt_vecs_mm.shape[1], dtype=np.float32)
        else:
            c = np.mean(vs, axis=0)
            c = c / max(np.linalg.norm(c), 1e-12)
        seg_centroids.append(c)

    merged: List[Segment] = []
    if not segs:
        return []

    cur = segs[0]
    cur_centroid = seg_centroids[0]

    for i in range(1, len(segs)):
        nxt = segs[i]
        nxt_centroid = seg_centroids[i]

        gap = (nxt.start_ts - cur.end_ts).total_seconds()
        
        # 1. 时间检查
        time_ok = gap <= max_gap_seconds

        # 2. 相似度检查
        sim = float(np.dot(cur_centroid, nxt_centroid))
        sim_ok = sim >= sim_threshold

        # 3. 说话人重叠检查 (Jaccard >= 0.3 或子集关系)
        u1 = set(cur.participants)
        u2 = set(nxt.participants)
        inter = len(u1 & u2)
        union = len(u1 | u2)
        jaccard = inter / union if union > 0 else 0
        participants_ok = (jaccard >= 0.3) or (u2.issubset(u1)) or (u1.issubset(u2))

        # 4. 尺寸检查：防止创建巨型段落
        would_be_size = len(cur.utter_idx) + len(nxt.utter_idx)
        size_ok = would_be_size <= max_utts

        if time_ok and sim_ok and participants_ok and size_ok:
            # Merge nxt into cur
            cur.end_ts = nxt.end_ts
            cur.utter_idx.extend(nxt.utter_idx)
            cur.msg_count += nxt.msg_count
            cur.participants = sorted(list(u1 | u2))
            
            # Update text preview (optional, simple append or re-gen)
            # Re-calculate centroid for accumulating sequential merges
            k1 = len(cur.utter_idx) - len(nxt.utter_idx)
            k2 = len(nxt.utter_idx)
            # Weighted average
            new_c = (cur_centroid * k1 + nxt_centroid * k2) / (k1 + k2)
            cur_centroid = new_c / max(np.linalg.norm(new_c), 1e-12)
            
            # Update preview if needed? 暂不更新 preview，最后 unify 即可，或者简单拼接
            # cur.text_preview = ... (keep old preview for now)
        else:
            merged.append(cur)
            cur = nxt
            cur_centroid = nxt_centroid

    merged.append(cur)
    return merged


# ----------------------------
# Segment compression + segment embeddings (关键改动)
# ----------------------------
def info_score(t: str) -> float:
    """
    简单信息量评分：长 + 字符不重复 -> 更高
    （不引入复杂 NLP，稳定、便宜）
    """
    # 评分时先去掉结构标记，避免“【发言】6”这种被误判为非短文本
    t = strip_role_markers((t or "").replace("\n", " ").strip())
    if not t:
        return 0.0
    if is_low_info_text(t):
        return 0.0
    uniq = len(set(t))
    return float(len(t) * (uniq / max(1, len(t))))


def build_segment_text(
    utts: List[Utterance],
    idxs: List[int],
    max_chars: int = 1200,
    keep_topk: int = 10,
    keep_first_last: bool = True,
) -> str:
    """
    构造 segment 的“压缩文本”，用于 segment-level embedding。
    目标：保留主题信息，尽量剔除“确实/哈哈/？”等低信息以及刷屏复读，提升聚类可分性。
    """
    if not idxs:
        return "（空）"

    items: List[Tuple[int, str, float]] = []
    for ui in idxs:
        # 用“去标记”的文本做压缩与embedding输入（更贴近真实语义）
        t_raw = (utts[ui].text or "").replace("\n", " ").strip()
        t = strip_role_markers(t_raw)
        if not t:
            continue
        sc = info_score(t)
        if sc <= 0:
            continue
        items.append((ui, t, sc))

    if not items:
        # 兜底：至少输出一点内容
        t0 = strip_role_markers((utts[idxs[0]].text or "").replace("\n", " ").strip())
        return safe_text(t0)[:max_chars]

    # 去重：同一段里完全相同的句子只保留一次
    seen = set()
    dedup: List[Tuple[int, str, float]] = []
    for ui, t, sc in items:
        key = t
        if key in seen:
            continue
        seen.add(key)
        dedup.append((ui, t, sc))

    # 选取高信息句子，但保持时间顺序
    dedup_sorted_by_score = sorted(dedup, key=lambda x: x[2], reverse=True)
    chosen = dedup_sorted_by_score[: max(2, int(keep_topk))]

    if keep_first_last:
        # 首尾兜底：避免只抽到中间碎片而丢掉上下文
        first_ui = idxs[0]
        last_ui = idxs[-1]
        first_t = strip_role_markers(
            (utts[first_ui].text or "").replace("\n", " ").strip()
        )
        last_t = strip_role_markers(
            (utts[last_ui].text or "").replace("\n", " ").strip()
        )
        if first_t and not is_low_info_text(first_t):
            chosen.append((first_ui, first_t, info_score(first_t)))
        if last_t and last_ui != first_ui and not is_low_info_text(last_t):
            chosen.append((last_ui, last_t, info_score(last_t)))

    # 去重一次 + 按 utter 顺序排序
    uniq_map: Dict[int, Tuple[int, str, float]] = {}
    for ui, t, sc in chosen:
        if ui not in uniq_map:
            uniq_map[ui] = (ui, t, sc)
    chosen2 = sorted(uniq_map.values(), key=lambda x: x[0])

    out = "\n".join(t for _, t, _ in chosen2).strip()
    out = safe_text(out)
    return out[:max_chars]


def augment_seg_vecs_with_time(
    seg_vecs: np.ndarray,
    segs: List[Segment],
    time_weight: float = 0.10,
) -> np.ndarray:
    """
    将时间作为“弱特征”拼接到 embedding 尾部，避免跨月语义相近但实际不同事件被强行聚到一起。
    相比硬切 time window，更不容易把同一主题在边界处拆碎。
    """
    if time_weight <= 0 or len(segs) == 0:
        return seg_vecs
    t0 = min(s.start_ts for s in segs)
    t1 = max(s.start_ts for s in segs)
    span = max((t1 - t0).total_seconds(), 1.0)
    ts = np.array(
        [(s.start_ts - t0).total_seconds() / span for s in segs], dtype=np.float32
    )  # [0,1]
    X = np.concatenate(
        [seg_vecs.astype(np.float32, copy=False), (ts[:, None] * float(time_weight))],
        axis=1,
    )
    return l2_normalize(X)


def topic_coherence_report(
    seg_vecs: np.ndarray,
    labels: np.ndarray,
    segs: List[Segment],
    top_k: int = 12,
) -> None:
    """
    诊断：输出“内聚度最低”的 topic，方便调参/发现混杂簇。
    内聚度用“成员到 centroid 的平均 cosine”近似（越低越混）。
    """
    topic_ids = sorted([t for t in set(labels.tolist()) if t != -1])
    if not topic_ids:
        return

    rows = []
    for tid in topic_ids:
        idx = np.where(labels == tid)[0]
        if len(idx) < 2:
            continue
        c = seg_vecs[idx].mean(axis=0)
        c = c / max(np.linalg.norm(c), 1e-12)
        sims = seg_vecs[idx] @ c
        rows.append((tid, float(sims.mean()), int(len(idx))))

    if not rows:
        return

    rows.sort(key=lambda x: x[1])
    print("\n[coherence] lowest-topics (mean_cos_to_centroid):")
    for tid, mean_sim, nseg in rows[:top_k]:
        # 取一个预览，方便定位
        ex = ""
        idx = np.where(labels == tid)[0]
        if len(idx) > 0:
            ex = segs[int(idx[0])].text_preview
        print(
            f"  topic={tid:>3}  nseg={nseg:>3}  mean_sim={mean_sim:.3f}  ex={ex[:60]}"
        )


def topic_low_info_report(
    seg_texts: List[str],
    labels: np.ndarray,
    top_k: int = 12,
    min_chars: int = 10,
) -> None:
    """
    诊断：输出“低信息段占比最高”的 topic，专门抓 6/草/确实/… 这类垃圾topic。
    """
    topic_ids = sorted([t for t in set(labels.tolist()) if t != -1])
    if not topic_ids:
        return
    rows = []
    for tid in topic_ids:
        idx = np.where(labels == tid)[0]
        if len(idx) == 0:
            continue
        low = 0
        for i in idx:
            if segment_is_low_info(seg_texts[i], min_chars=min_chars):
                low += 1
        frac = low / float(len(idx))
        rows.append((tid, frac, low, int(len(idx))))
    rows.sort(key=lambda x: (-x[1], -x[3]))
    print("\n[low-info] highest-topics (low_frac/low_cnt/total):")
    for tid, frac, low, total in rows[:top_k]:
        print(f"  topic={tid:>3}  low_frac={frac:.2f}  low={low:>3}/{total:<3}")


def embed_segments(
    client: DashScopeClient,
    segs: List[Segment],
    utts: List[Utterance],
    out_cache_path: str,
    model: str = "text-embedding-v4",
    dimension: int = 768,
    batch_size: int = 10,
    max_chars: int = 1200,
    force_recompute: bool = False,
    max_workers: int = 30,
    stop_on_error: bool = True,
    verbose: bool = False,
) -> np.ndarray:
    """
    计算每个 segment 的 embedding，并缓存到 .npy，避免重复花钱/花时间。
    Uses concurrent processing to maximize throughput while respecting rate limits.
    """
    batch_size = min(int(batch_size), 10)

    if (not force_recompute) and os.path.exists(out_cache_path):
        try:
            arr = np.load(out_cache_path)
            if arr.shape == (len(segs), dimension):
                return arr.astype(np.float32, copy=False)
        except Exception:
            pass

    seg_texts = [
        build_segment_text(utts, s.utter_idx, max_chars=max_chars) for s in segs
    ]

    def vlog(msg: str) -> None:
        if verbose:
            print(msg)

    # Prepare batch indices
    batch_indices = []
    for start in range(0, len(seg_texts), batch_size):
        end = min(len(seg_texts), start + batch_size)
        batch_indices.append((start, end))
    
    total_batches = len(batch_indices)
    vecs_dict = {}  # Store results by batch index
    completed = 0
    lock = Lock()
    batch_id_map = {start: i + 1 for i, (start, _) in enumerate(batch_indices)}
    stop_event = False
    
    def process_batch(start_end):
        start, end = start_end
        if stop_event:
            return start, end
        batch_id = batch_id_map.get(start, -1)
        vlog(f"[embed-seg][batch {batch_id}/{total_batches}] start {start}-{end}")
        chunk = seg_texts[start:end]
        emb = client.embed(chunk, model=model, dimension=dimension)
        with lock:
            vecs_dict[start] = emb
            nonlocal completed
            completed += 1
            if completed % 20 == 0 or completed == total_batches:
                print(f"[embed-seg] {completed}/{total_batches} batches ({end if completed == total_batches else '...'}/{len(seg_texts)} items)")
        return start, end
    
    # Process batches concurrently
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        batch_iter = iter(batch_indices)
        futures: Dict[Any, Tuple[int, int]] = {}

        def submit_next() -> None:
            try:
                bi = next(batch_iter)
            except StopIteration:
                return
            fut = executor.submit(process_batch, bi)
            futures[fut] = bi

        for _ in range(min(max_workers, total_batches)):
            submit_next()

        while futures:
            done = next(as_completed(futures))
            start, end = futures.pop(done)
            try:
                done.result()
            except Exception as e:
                print(f"[embed-seg] Error processing batch {start}-{end}: {e}")
                if stop_on_error:
                    stop_event = True
                    for pending in futures:
                        pending.cancel()
                    print("[embed-seg] Early stop triggered; canceled pending batches.")
                    raise
            if stop_event:
                break
            submit_next()
    
    # Reconstruct vectors in order
    vecs: List[np.ndarray] = []
    for start, _ in batch_indices:
        vecs.append(vecs_dict[start])

    out = np.vstack(vecs).astype(np.float32)
    out = l2_normalize(out)
    np.save(out_cache_path, out)
    return out


# ----------------------------
# Clustering: UMAP -> HDBSCAN (fallback DBSCAN)
# ----------------------------
def cluster_segments(
    seg_vecs: np.ndarray,
    min_cluster_size: int = 15,
    dbscan_eps: float = 0.18,
    dbscan_min_samples: int = 8,
    umap_neighbors: int = 10,
    umap_components: int = 15,
    umap_min_dist: float = 0.0,
    min_samples: int = 2,
    cluster_selection_method: str = "leaf",
    use_umap: bool = True,
) -> np.ndarray:
    """
    保持兼容旧参数（dbscan_eps/dbscan_min_samples），但优先 UMAP+HDBSCAN。
    """
    try:
        import umap  # type: ignore
        import hdbscan  # type: ignore

        X = seg_vecs
        if bool(use_umap):
            # 小样本时，components 不能过大
            n = int(X.shape[0])
            comps = min(int(umap_components), max(2, n - 1))
            neigh = min(int(umap_neighbors), max(2, n - 1))
            reducer = umap.UMAP(
                n_neighbors=neigh,
                n_components=comps,
                min_dist=float(umap_min_dist),
                metric="cosine",
                random_state=42,
            )
            X = reducer.fit_transform(X)

        # 直接在（可能降维后的）空间聚类
        clusterer = hdbscan.HDBSCAN(
            min_cluster_size=int(min_cluster_size),
            min_samples=int(min_samples),
            metric="euclidean",
            cluster_selection_method=cluster_selection_method,
        )
        labels = clusterer.fit_predict(X)
        return labels.astype(int)

    except Exception:
        from sklearn.cluster import DBSCAN

        clustering = DBSCAN(
            eps=float(dbscan_eps),
            min_samples=int(dbscan_min_samples),
            metric="cosine",
            n_jobs=-1,
        )
        labels = clustering.fit_predict(seg_vecs)
        return labels.astype(int)


# ----------------------------
# Time-windowed clustering (事件级聚类)
# ----------------------------
def cluster_segments_with_time_window(
    seg_vecs: np.ndarray,
    segs: List[Segment],
    window_days: int = 7,
    **cluster_kwargs,
) -> np.ndarray:
    """
    按时间窗口分段聚类，避免跨月的"语义主题场"。

    Args:
        seg_vecs: segment embeddings
        segs: segment list
        window_days: 时间窗口大小（天）
        **cluster_kwargs: 传递给 cluster_segments 的参数

    Returns:
        labels: 全局唯一的 topic_id 数组
    """
    if len(segs) == 0:
        return np.array([], dtype=int)

    # 按时间排序
    sorted_idx = sorted(range(len(segs)), key=lambda i: segs[i].start_ts)

    # 计算时间窗口
    time_windows = []
    current_window = []
    window_start = segs[sorted_idx[0]].start_ts

    for idx in sorted_idx:
        seg_time = segs[idx].start_ts
        if (seg_time - window_start).days >= window_days:
            if current_window:
                time_windows.append(current_window)
            current_window = [idx]
            window_start = seg_time
        else:
            current_window.append(idx)

    if current_window:
        time_windows.append(current_window)

    print(
        f"[time-window] split into {len(time_windows)} windows (window_days={window_days})"
    )

    # 对每个窗口分别聚类
    labels = np.full(len(segs), -1, dtype=int)
    next_topic_id = 0

    for w_idx, window_indices in enumerate(time_windows):
        if len(window_indices) < 2:
            continue

        window_vecs = seg_vecs[window_indices]
        window_labels = cluster_segments(window_vecs, **cluster_kwargs)

        # 重新编号：将局部 topic_id 映射到全局唯一 id
        unique_topics = sorted(set(window_labels.tolist()))
        topic_map = {}
        for local_tid in unique_topics:
            if local_tid == -1:
                topic_map[-1] = -1
            else:
                topic_map[local_tid] = next_topic_id
                next_topic_id += 1

        # 应用映射
        for i, local_label in enumerate(window_labels):
            labels[window_indices[i]] = topic_map[local_label]

        start_ts = min(segs[idx].start_ts for idx in window_indices)
        end_ts = max(segs[idx].end_ts for idx in window_indices)
        print(
            f"  Window {w_idx + 1}: {len(window_indices)} segs, "
            f"{len([t for t in unique_topics if t != -1])} topics, "
            f"{start_ts.date()} -> {end_ts.date()}"
        )

    return labels


# ----------------------------
# Optional: exclude very short segments from clustering, then assign them
# ----------------------------
def assign_short_segments(
    seg_vecs: np.ndarray,
    labels: np.ndarray,
    segs: List[Segment],
    min_utts_for_cluster: int = 3,
    assign_threshold: float = 0.55,
    assign_margin: float = 0.05,
) -> np.ndarray:
    """
    短段（utterance_count < min_utts_for_cluster）不参与聚类；
    聚完后用“最近 topic centroid”的 cosine 来贴标签，低于阈值则保持 -1。
    """
    labels = labels.copy()
    long_mask = np.array(
        [len(s.utter_idx) >= min_utts_for_cluster for s in segs], dtype=bool
    )

    # 如果没有短段或没有有效 topic，直接返回
    uniq = sorted([t for t in set(labels[long_mask].tolist()) if t != -1])
    if (not np.any(~long_mask)) or (not uniq):
        return labels

    # 计算 topic centroid（在 seg_vecs 空间）
    topic_centroids = []
    topic_ids = []
    for tid in uniq:
        idx = np.where((labels == tid) & long_mask)[0]
        if len(idx) == 0:
            continue
        c = seg_vecs[idx].mean(axis=0)
        c = c / max(np.linalg.norm(c), 1e-12)
        topic_centroids.append(c)
        topic_ids.append(tid)

    if not topic_centroids:
        return labels

    C = np.vstack(topic_centroids).astype(np.float32)  # (T,D)

    short_idx = np.where(~long_mask)[0]
    for i in short_idx:
        v = seg_vecs[i]
        sims = C @ v
        j = int(np.argmax(sims))
        if float(sims[j]) >= assign_threshold:
            # 增加 margin 检查
            if len(sims) > 1:
                # 找第二大
                # sims includes all topics, we need top2
                # sims is (K,), verify shape
                partitioned = np.partition(sims, -2)
                top2_score = partitioned[-2]
                if (float(sims[j]) - float(top2_score)) < 0.05:
                    # 边际差太小，不够自信，视为噪声
                    labels[i] = -1
                    continue
            labels[i] = int(topic_ids[j])
        else:
            labels[i] = -1

    return labels


def refine_mixed_topics(
    seg_vecs: np.ndarray,
    labels: np.ndarray,
    segs: List[Segment],
    time_weight: float = 0.10,
    min_topic_segs: int = 20,
    min_cluster_size: int = 6,
    min_samples: int = 2,
    use_umap: bool = False,
    coherence_threshold: float = 0.70,
    gap_hours_threshold: float = 72.0,
) -> np.ndarray:
    """
    对“可能混杂”的topic做二次聚类拆分（不会合并，只会拆）。
    触发条件：topic段数够多 且 平均cos到centroid低于阈值。
    注意：这一步不需要重新embedding，不额外花API钱。
    """
    out = labels.copy()
    topic_ids = sorted([t for t in set(out.tolist()) if t != -1])
    if not topic_ids:
        return out

    # 新topic id从当前最大+1开始
    next_tid = int(max(topic_ids)) + 1

    for tid in topic_ids:
        idx = np.where(out == tid)[0]
        if len(idx) < int(min_topic_segs):
            continue

        # 时间跨度/断档检测（对“主题宽但分散”的topic更敏感）
        idx_sorted = sorted(idx.tolist(), key=lambda i: segs[i].start_ts)
        max_gap_h = 0.0
        for a, b in zip(idx_sorted, idx_sorted[1:]):
            gap_h = (segs[b].start_ts - segs[a].end_ts).total_seconds() / 3600.0
            if gap_h > max_gap_h:
                max_gap_h = gap_h

        c = seg_vecs[idx].mean(axis=0)
        c = c / max(np.linalg.norm(c), 1e-12)
        sims = seg_vecs[idx] @ c
        mean_sim = float(sims.mean())
        # 触发条件：低内聚 或 存在较大时间断档
        if (mean_sim >= float(coherence_threshold)) and (
            max_gap_h < float(gap_hours_threshold)
        ):
            continue

        sub_segs = [segs[i] for i in idx.tolist()]
        X = seg_vecs[idx]
        X = augment_seg_vecs_with_time(X, sub_segs, time_weight=float(time_weight))

        # 在topic内部用更小的min_cluster_size尝试拆分
        sub_labels = cluster_segments(
            X,
            min_cluster_size=int(min_cluster_size),
            min_samples=int(min_samples),
            use_umap=bool(use_umap),
        )

        uniq = sorted([t for t in set(sub_labels.tolist()) if t != -1])
        if len(uniq) <= 1:
            continue

        # 映射局部label到全局topic id
        counts = {lt: int(np.sum(sub_labels == lt)) for lt in uniq}
        keep_lt = max(uniq, key=lambda lt: counts.get(lt, 0))

        local_to_global = {keep_lt: tid}  # 最大簇保留原tid
        for lt in uniq:
            if lt == keep_lt:
                continue
            local_to_global[lt] = next_tid
            next_tid += 1

        # 应用拆分
        for pos, lt in enumerate(sub_labels.tolist()):
            if lt == -1:
                continue
            out[idx[pos]] = local_to_global[int(lt)]

        print(
            f"[refine] topic {tid} mean_sim={mean_sim:.3f} max_gap_h={max_gap_h:.1f} -> split into {len(uniq)} subtopics"
        )

    return out


def recluster_large_noise(
    seg_vecs: np.ndarray,
    labels: np.ndarray,
    segs: List[Segment],
    min_messages: int = 50,
    min_cluster_size: int = 3,
    dbscan_eps: float = 0.15,
    use_umap: bool = True,
) -> np.ndarray:
    """
    Second-pass clustering to rescue large noise segments.
    
    Targets segments with ≥min_messages that failed to cluster in the first pass,
    and attempts to cluster them separately with more aggressive parameters.
    
    This addresses the issue where long multi-threaded conversations (e.g., evening
    chats with topic drift) fail to cluster despite being substantial conversations.
    """
    out = labels.copy()
    
    # Find noise segments with enough messages
    noise_indices = [i for i, seg in enumerate(segs) if labels[i] == -1 and seg.msg_count >= min_messages]
    
    if len(noise_indices) < 3:
        return out  # Not enough to cluster
    
    total_msgs = sum(segs[i].msg_count for i in noise_indices)
    print(f"[recluster-noise] Found {len(noise_indices)} large noise segments (≥{min_messages} msgs, {total_msgs} messages total)")
    
    # Extract vectors
    noise_vecs = seg_vecs[noise_indices].astype(np.float32)
    
    # Cluster with more aggressive parameters
    new_labels = cluster_segments(
        noise_vecs,
        min_cluster_size=min_cluster_size,
        dbscan_eps=dbscan_eps,
        min_samples=1,
        use_umap=use_umap  and len(noise_vecs) >= 8,
        umap_neighbors=min(8, len(noise_vecs) - 1),
        umap_components=min(5, len(noise_vecs) - 1),
    )
    
    # Count new topics
    new_topic_labels = sorted(set(new_labels.tolist()) - {-1})
    n_rescued = int(np.sum(new_labels != -1))
    rescued_msgs = sum(segs[noise_indices[i]].msg_count for i in range(len(noise_indices)) if new_labels[i] != -1)
    
    if len(new_topic_labels) == 0:
        print("[recluster-noise] No new topics found")
        return out
    
    # Assign new topic IDs
    max_existing_topic = max(labels.tolist())
    next_tid = max_existing_topic + 1
    
    label_map = {}
    for local_label in new_topic_labels:
        label_map[local_label] = next_tid
        next_tid += 1
    
    # Update labels
    for i, local_label in enumerate(new_labels):
        if local_label != -1:
            out[noise_indices[i]] = label_map[local_label]
    
    print(f"[recluster-noise] Rescued {n_rescued}/{len(noise_indices)} segments ({rescued_msgs}/{total_msgs} messages) into {len(new_topic_labels)} new topics")
    
    return out


def refine_large_heterogeneous_topics(
    seg_vecs: np.ndarray,
    labels: np.ndarray,
    segs: List[Segment],
    time_weight: float = 0.10,
    min_segments_for_check: int = 12,
    max_segment_size_threshold: int = 100,
    size_variance_threshold: float = 2.5,
    min_cluster_size: int = 3,
    min_samples: int = 2,
) -> np.ndarray:
    """
    检测并拆分具有以下特征的"异质性大型topic"：
    1. 段落数量较多（>=min_segments_for_check）
    2. 包含超大段落（某个段落消息数 > max_segment_size_threshold）
    3. 段落大小方差很大（标准差/均值 > size_variance_threshold）
    
    这种topic通常是：一个具体事件的大段落 + 多个无关的小段落混在一起。
    """
    out = labels.copy()
    topic_ids = sorted([t for t in set(out.tolist()) if t != -1])
    if not topic_ids:
        return out
    
    next_tid = int(max(topic_ids)) + 1
    
    for tid in topic_ids:
        idx = np.where(out == tid)[0]
        if len(idx) < min_segments_for_check:
            continue
        
        # 计算段落大小统计
        seg_sizes = [segs[i].msg_count for i in idx]
        max_size = max(seg_sizes)
        mean_size = np.mean(seg_sizes)
        std_size = np.std(seg_sizes)
        cv = std_size / mean_size if mean_size > 0 else 0  # coefficient of variation
        
        # 触发条件：有超大段落 且 大小方差很大
        if max_size < max_segment_size_threshold or cv < size_variance_threshold:
            continue
        
        print(f"[refine-hetero] topic {tid} has {len(idx)} segs, max_size={max_size}, CV={cv:.2f} -> attempting split")
        
        # 使用更激进的参数重新聚类
        sub_segs = [segs[i] for i in idx.tolist()]
        X = seg_vecs[idx]
        X = augment_seg_vecs_with_time(X, sub_segs, time_weight=time_weight)
        
        sub_labels = cluster_segments(
            X,
            min_cluster_size=min_cluster_size,
            min_samples=min_samples,
            use_umap=True,  # 使用UMAP以便更好地发现结构
        )
        
        uniq = sorted([t for t in set(sub_labels.tolist()) if t != -1])
        if len(uniq) <= 1:
            print(f"[refine-hetero] topic {tid} could not be split further")
            continue
        
        # 映射局部label到全局topic id
        counts = {lt: int(np.sum(sub_labels == lt)) for lt in uniq}
        keep_lt = max(uniq, key=lambda lt: counts.get(lt, 0))
        
        local_to_global = {keep_lt: tid}
        for lt in uniq:
            if lt == keep_lt:
                continue
            local_to_global[lt] = next_tid
            next_tid += 1
        
        # 应用拆分
        for pos, lt in enumerate(sub_labels.tolist()):
            if lt == -1:
                continue
            out[idx[pos]] = local_to_global[int(lt)]
        
        print(f"[refine-hetero] topic {tid} -> split into {len(uniq)} subtopics")
    
    return out


def assign_noise_with_context(
    seg_vecs: np.ndarray,
    labels: np.ndarray,
    segs: List[Segment],
    min_utts_for_cluster: int = 3,
    base_threshold: float = 0.30,
    temporal_bonus: float = 0.05,
    participant_bonus: float = 0.05,
    temporal_window_hours: float = 1.0,
    min_participant_overlap: float = 0.5,
) -> np.ndarray:
    """
    第二轮噪声分配：使用上下文信息（时间接近度、参与者重叠）降低阈值。
    
    对于仍在-1的短段落，如果满足以下条件之一，可以用更低阈值分配：
    1. 时间上非常接近某个topic的某些段落（<1小时）
    2. 参与者高度重叠（>50%相同参与者）
    """
    out = labels.copy()
    noise_idx = np.where(out == -1)[0]
    
    if len(noise_idx) == 0:
        return out
    
    # 只处理短段落（utterance数量少的）
    noise_idx = [i for i in noise_idx if len(segs[i].utter_idx) < min_utts_for_cluster]
    
    if len(noise_idx) == 0:
        return out
    
    # 为每个topic计算centroid
    topic_ids = sorted([t for t in set(out.tolist()) if t != -1])
    if not topic_ids:
        return out
    
    centroids = {}
    topic_segments = {}
    for tid in topic_ids:
        idx = np.where(out == tid)[0]
        centroids[tid] = seg_vecs[idx].mean(axis=0)
        centroids[tid] = centroids[tid] / max(np.linalg.norm(centroids[tid]), 1e-12)
        topic_segments[tid] = [segs[i] for i in idx]
    
    assigned_count = 0
    
    for i in noise_idx:
        seg = segs[i]
        vec = seg_vecs[i]
        vec_norm = vec / max(np.linalg.norm(vec), 1e-12)
        
        # 计算与各topic的相似度
        sims = {}
        for tid in topic_ids:
            base_sim = float(np.dot(vec_norm, centroids[tid]))
            
            # 检查时间接近度
            temporal_match = False
            for topic_seg in topic_segments[tid]:
                time_diff_hours = abs((seg.start_ts - topic_seg.start_ts).total_seconds()) / 3600.0
                if time_diff_hours < temporal_window_hours:
                    temporal_match = True
                    break
            
            # 检查参与者重叠
            seg_participants = set(seg.participants)
            topic_participants = set()
            for topic_seg in topic_segments[tid]:
                topic_participants.update(topic_seg.participants)
            
            overlap = len(seg_participants & topic_participants) / len(seg_participants) if seg_participants else 0
            participant_match = overlap >= min_participant_overlap
            
            # 根据上下文调整阈值
            adjusted_threshold = base_threshold
            if temporal_match:
                adjusted_threshold -= temporal_bonus
            if participant_match:
                adjusted_threshold -= participant_bonus
            
            if base_sim >= adjusted_threshold:
                sims[tid] = base_sim
        
        if not sims:
            continue
        
        # 分配给最相似的topic
        best_tid = max(sims, key=sims.get)
        out[i] = best_tid
        assigned_count += 1
    
    if assigned_count > 0:
        print(f"[assign-context] assigned {assigned_count} more noise segments using contextual information")
    
    return out


# ----------------------------
# Topic merging with rerank (optional)
# ----------------------------
class UnionFind:
    def __init__(self, n: int):
        self.p = list(range(n))
        self.r = [0] * n

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.r[ra] < self.r[rb]:
            self.p[ra] = rb
        elif self.r[ra] > self.r[rb]:
            self.p[rb] = ra
        else:
            self.p[rb] = ra
            self.r[ra] += 1


def build_topic_signatures(
    segs: List[Segment],
    labels: np.ndarray,
    seg_vecs: Optional[np.ndarray] = None,
    seg_texts: Optional[List[str]] = None,
    max_segs_per_topic: int = 6,
    max_chars: int = 1800,
    per_seg_chars: int = 420,
    min_seg_chars: int = 10,
) -> Dict[int, str]:
    """
    Build per-topic "signature text" for reranker.

    Old behavior: take first N segments' text_preview (often short + noisy + time-biased).
    New behavior (preferred when seg_texts+seg_vecs are provided):
      - pick representative segments: earliest/middle/latest by time
      - plus 1-3 most central segments (highest cosine to topic centroid)
      - use segment compressed texts (seg_texts) rather than previews
    """
    topic_to_segs: Dict[int, List[int]] = {}
    for i, tid in enumerate(labels.tolist()):
        if tid == -1:
            continue
        topic_to_segs.setdefault(tid, []).append(i)

    sigs: Dict[int, str] = {}

    def _clean_sig_text(t: str) -> str:
        t = strip_role_markers((t or "").replace("\n", " ").strip())
        t = normalize_text(t)
        return t.strip()

    def _pick_time_reps(idxs: List[int]) -> List[int]:
        if not idxs:
            return []
        idxs_sorted = sorted(idxs, key=lambda i: segs[i].start_ts)
        if len(idxs_sorted) == 1:
            return [idxs_sorted[0]]
        if len(idxs_sorted) == 2:
            return [idxs_sorted[0], idxs_sorted[1]]
        mid = idxs_sorted[len(idxs_sorted) // 2]
        return [idxs_sorted[0], mid, idxs_sorted[-1]]

    def _pick_central_reps(idxs: List[int], k: int) -> List[int]:
        if seg_vecs is None or k <= 0 or not idxs:
            return []
        X = seg_vecs[idxs].astype(np.float32, copy=False)
        # centroid in original embedding space
        c = X.mean(axis=0)
        c = c / max(np.linalg.norm(c), 1e-12)
        sims = X @ c
        order = np.argsort(-sims)  # desc
        picked = []
        for pos in order[: min(k, len(order))]:
            picked.append(idxs[int(pos)])
        return picked

    for tid, idxs in topic_to_segs.items():
        # Decide how many to sample
        max_n = max(2, int(max_segs_per_topic))

        chosen: List[int] = []
        # 1) time representatives
        chosen.extend(_pick_time_reps(idxs))

        # 2) central representatives (fill remaining slots)
        remaining = max_n - len(set(chosen))
        if remaining > 0:
            # Prefer 2-3 central reps when topic is large
            k_central = min(3, remaining) if len(idxs) >= 8 else min(2, remaining)
            chosen.extend(_pick_central_reps(idxs, k_central))

        # de-dup, then keep chronological order for readability
        chosen_uniq = sorted(set(chosen), key=lambda i: segs[i].start_ts)
        chosen_uniq = chosen_uniq[:max_n]

        parts: List[str] = []
        for si in chosen_uniq:
            raw = ""
            if seg_texts is not None and 0 <= si < len(seg_texts):
                raw = seg_texts[si]
            else:
                raw = segs[si].text_preview

            t = _clean_sig_text(raw)
            if not t:
                continue
            # skip obviously low-info segments (prevents rerank being fed garbage)
            if segment_is_low_info(t, min_chars=min_seg_chars):
                continue

            # light truncation per segment to keep signature compact
            if len(t) > int(per_seg_chars):
                t = t[: int(per_seg_chars)] + "…"

            # add a short date tag to reduce cross-month "topic field" accidental merges
            dt = segs[si].start_ts.date().isoformat()
            parts.append(f"[{dt}] {t}")

        txt = "\n\n---\n\n".join(parts).strip()
        sigs[tid] = safe_text(txt[:max_chars])
    return sigs


def merge_topics_with_rerank(
    client: DashScopeClient,
    seg_vecs: np.ndarray,
    labels: np.ndarray,
    segs: List[Segment],
    seg_texts: Optional[List[str]] = None,
    rerank_model: str = "qwen3-rerank",
    candidate_cos: float = 0.78,
    topk_candidates: int = 30,
    merge_score_threshold: float = 0.90,
    coherence_loss_threshold: float = 0.02,
    max_gap_days: float = 7.0,
) -> Tuple[np.ndarray, Dict[int, int]]:
    topics = sorted([t for t in set(labels.tolist()) if t != -1])
    if not topics:
        return labels.copy(), {}

    topic_index = {t: i for i, t in enumerate(topics)}
    k = len(topics)

    # centroid
    topic_centroids = np.zeros((k, seg_vecs.shape[1]), dtype=np.float32)
    topic_counts = np.zeros((k,), dtype=np.int32)
    for i, tid in enumerate(labels.tolist()):
        if tid == -1:
            continue
        j = topic_index[tid]
        topic_centroids[j] += seg_vecs[i]
        topic_counts[j] += 1
    for j in range(k):
        if topic_counts[j] > 0:
            topic_centroids[j] /= float(topic_counts[j])
            topic_centroids[j] /= max(np.linalg.norm(topic_centroids[j]), 1e-12)

    # Pre-calculate internal coherence (mean cos distance to centroid) for each topic
    # radius[j] = mean( 1 - dot(v, c_j) ) or just use mean similarity
    # We use "dispersion" = mean distance = 1 - mean_similarity
    topic_dispersion = np.zeros(k, dtype=np.float32)
    for i, tid in enumerate(labels.tolist()):
        if tid == -1: continue  # noqa: E701
        j = topic_index[tid]
        sim = float(np.dot(seg_vecs[i], topic_centroids[j]))
        topic_dispersion[j] += (1.0 - sim)
    
    for j in range(k):
        if topic_counts[j] > 0:
            topic_dispersion[j] /= topic_counts[j]

    sigs = build_topic_signatures(
        segs=segs,
        labels=labels,
        seg_vecs=seg_vecs,
        seg_texts=seg_texts,
    )

    uf = UnionFind(k)

    for j in range(k):
        tid = topics[j]
        qvec = topic_centroids[j]
        sims = topic_centroids @ qvec
        cand = [
            (i, float(sims[i])) for i in range(k) if i != j and sims[i] >= candidate_cos
        ]
        cand.sort(key=lambda x: x[1], reverse=True)
        cand = cand[:topk_candidates]
        if not cand:
            continue

        query = sigs.get(tid, "")
        docs = [sigs.get(topics[i], "") for i, _ in cand]
        docs_idx_map = [i for i, _ in cand]
        if not query or all(not d for d in docs):
            continue

        rr = client.rerank(
            query=query,
            documents=docs,
            model=rerank_model,
            top_n=len(docs),
            return_documents=False,
            instruct="判断两个群聊话题是否应合并为同一主题（语境：群聊年度话题总结）",
        )
        for di, score in rr:
            if score >= merge_score_threshold:
                other_j = docs_idx_map[di]
                
                # [Hard Constraint] 合合并后离散度不显著变差
                # 模拟合并后的 centroid
                n_a = topic_counts[j]
                n_b = topic_counts[other_j]
                c_a = topic_centroids[j]
                c_b = topic_centroids[other_j]
                
                # new_centroid unnormalized
                c_new_raw = (c_a * n_a + c_b * n_b)
                c_new = c_new_raw / max(np.linalg.norm(c_new_raw), 1e-12)
                
                # 估算新 dispersion (简化计算，只用 centroid 之间的近似，或者严谨计算？)
                # 严谨计算需要遍历所有向量，太慢。这里可以用近似公式：
                # TotalDist_new approx TotalDist_A + TotalDist_B + cost_of_merging_means
                # 还是直接用“时间约束”+“严格阈值”来挡比较好？
                # 用户建议: "只有当合并后离散度不上升（或上升 < 0.02）才允许 merge"
                # Let's verify accurately.
                
                # Get indices
                idx_a = [ii for ii, t in enumerate(labels) if t == topics[j]]
                idx_b = [ii for ii, t in enumerate(labels) if t == topics[other_j]]
                vecs_ab = seg_vecs[idx_a + idx_b]
                
                sims_new = vecs_ab @ c_new
                disp_new = 1.0 - np.mean(sims_new)
                
                disp_a = topic_dispersion[j]
                disp_b = topic_dispersion[other_j]
                
                worst_pre = max(disp_a, disp_b)
                if disp_new > (worst_pre + coherence_loss_threshold):
                    # 拒绝合并：变松散了
                    continue
                    
                # [Hard Constraint] 时间分布不重叠且间隔过大
                # 比如相隔 > 7天，除非语义极强否则不合。
                # 这里简单检查：如果 start_time 差距很大，视为不同事件？
                # 或者检查时间范围的 overlap?
                # 用户建议: "两个 topic 的时间分布几乎不重叠（比如相隔 >7 天）时"
                # 我们 check min/max ts
                # We need segment timestamps.
                # segs is available.
                ts_a = [segs[ii].start_ts for ii in idx_a]
                ts_b = [segs[ii].start_ts for ii in idx_b]
                min_a, max_a = min(ts_a), max(ts_a)
                min_b, max_b = min(ts_b), max(ts_b)
                
                # gap calculation
                gap_days = 0.0
                if max_a < min_b:
                    gap_days = (min_b - max_a).total_seconds() / 86400.0
                elif max_b < min_a:
                    gap_days = (min_a - max_b).total_seconds() / 86400.0
                
                if gap_days > max_gap_days:
                    # 除非 score 极高 (e.g. > 0.98)，否则拒绝
                    if score < 0.98:
                        continue

                uf.union(j, other_j)

    root_to_new: Dict[int, int] = {}
    old_to_new: Dict[int, int] = {}
    next_id = 0
    for tid in topics:
        j = topic_index[tid]
        r = uf.find(j)
        if r not in root_to_new:
            root_to_new[r] = next_id
            next_id += 1
        old_to_new[tid] = root_to_new[r]

    new_labels = labels.copy()
    for i, tid in enumerate(labels.tolist()):
        if tid == -1:
            continue
        new_labels[i] = old_to_new[tid]

    return new_labels, old_to_new


# ----------------------------
# Topic labeling helpers
# ----------------------------
def extract_topic_memes(seg_texts: List[str], top_k: int = 5) -> List[str]:
    """
    从 segment 压缩文本中提取梗候选（#标签#、emoji、短梗词）。
    """
    from collections import Counter

    combined_text = ' '.join(seg_texts)

    # 提取#标签#
    hashtags = re.findall(r'#([^#\s]+)#', combined_text)

    # 提取emoji（简单版）
    emoji_pattern = r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF]'
    emojis = re.findall(emoji_pattern, combined_text)

    # 提取可能的短梗词（2-4字高频词，但排除停用词）
    short_words = re.findall(r'[\w\u4e00-\u9fff]{2,4}', combined_text)
    filtered_words = [w for w in short_words if w not in {
        '的', '了', '和', '是', '就', '都', '而', '及', '与', '着', '或', '一个', '没有', '我们', '你们', '他们',
        '这个', '那个', '这些', '那些', '这里', '那里', '什么', '怎么', '为什么', '怎么样',
        '可以', '可能', '应该', '需要', '觉得', '感觉', '知道', '了解', '发现', '看到', '听说',
        '时间', '今天', '昨天', '明天', '现在', '当时', '一直', '已经', '还是', '不过', '就是', '然后', '之后',
        '上午', '下午', '晚上', '早上', '中午', '夜里', '凌晨', '点', '分', '秒'
    }]

    word_freq = Counter(filtered_words)
    frequent_words = [word for word, freq in word_freq.most_common(20) if freq >= 3 and len(word) >= 2]

    # 合并所有梗候选
    all_memes = hashtags + emojis + frequent_words[:top_k]
    return list(set(all_memes))[:top_k]  # 去重


def is_noise_token(token: str) -> bool:
    """
    检查token是否为结构化噪声。
    """
    token_lower = token.lower().strip()

    # 固定字段名/占位符
    noise_fields = {
        'at', 'emoji', 'url', 'uin', 'qq', 'col', 'nm', 'type', 'txt', 'nor', 'jp',
        'pic', 'voice', 'file', 'share', 'link', 'video', 'audio', 'attach',
        'msg', 'seq', 'time', 'timestamp', 'sender', 'content', 'quote', 'reply',
        'group', 'member', 'admin', 'owner', 'role', 'level', 'score', 'rank'
    }

    if token_lower in noise_fields:
        return True

    # 纯数字或数字占比很高的token
    if re.match(r'^\d+$', token):  # 纯数字
        return True

    digit_ratio = sum(1 for c in token if c.isdigit()) / len(token) if token else 0
    if digit_ratio > 0.5:  # 数字占比超过50%
        return True

    # 很短的纯英文（通常是字段缩写）
    if re.match(r'^[a-z]{1,2}$', token_lower):
        return True

    # 看起来像ID/hash的长串
    if len(token) > 10 and (re.match(r'^\d+$', token) or re.match(r'^[a-f0-9]+$', token_lower)):
        return True

    return False


def extract_topic_keywords_from_evidence(evidence_sentences: List[str], top_k: int = 8) -> List[str]:
    """
    从证据句子中提取实体优先的关键词候选。
    强调实体/数值/专名，而不是简单词频。
    """
    import re

    # 停用词列表
    stopwords = {
        '的', '了', '和', '是', '就', '都', '而', '及', '与', '着', '或', '一个', '没有', '我们', '你们', '他们',
        '这个', '那个', '这些', '那些', '这里', '那里', '什么', '怎么', '为什么', '怎么样', '怎么样',
        '好', '很', '太', '最', '更', '也', '还', '又', '但', '不过', '虽然', '因为', '所以', '如果', '那么',
        '可以', '可能', '应该', '需要', '觉得', '感觉', '觉得', '看到', '听说', '知道', '了解', '发现', '发现',
        '讨论', '聊天', '说', '讲', '问', '答', '回复', '发', '发消息', '消息', '群', '群里', '大家', '有人',
        '时间', '今天', '昨天', '明天', '现在', '当时', '一直', '已经', '还是', '不过', '就是', '然后', '之后',
        '上午', '下午', '晚上', '早上', '中午', '夜里', '凌晨', '点', '分', '秒',
        '图片', '表情', '语音', '文件', '分享', '链接', '视频', '音频', '附件'
    }

    # 从证据句子中提取候选词
    candidates_with_scores = []

    for sentence in evidence_sentences:
        # 提取2-8字符的词
        words = re.findall(r'[\w\u4e00-\u9fff]{2,8}', sentence)

        for word in words:
            if word in stopwords or len(word.strip()) < 2 or is_noise_token(word):
                continue

            # 计算实体得分
            entity_score = 0

            # 包含数字且带单位/量级的加分
            if re.search(r'\d', word):
                if re.search(r'(w|万|亿|kg|斤|月|日|年|点|分|秒|块|元|人民币|美元)', word):
                    entity_score += 2  # 数值+单位
                else:
                    entity_score += 1  # 普通数值

            # 专有名词形态加分
            if re.match(r'^[\u4e00-\u9fff]{2,4}$', word):  # 连续汉字2-4个
                entity_score += 1
            elif re.match(r'^[A-Z][a-zA-Z]{2,}$', word):  # 首字母大写的英文词
                entity_score += 1.5

            # 英文实体词加分（但排除短英文）
            if re.match(r'^[A-Za-z]{3,}$', word) and not re.match(r'^[a-z]{1,2}$', word):
                entity_score += 1

            if entity_score > 0:
                candidates_with_scores.append((word, entity_score))

    # 按实体得分排序，取前top_k
    if candidates_with_scores:
        # 合并相同词的得分
        word_scores = {}
        for word, score in candidates_with_scores:
            word_scores[word] = word_scores.get(word, 0) + score

        # 按总得分排序
        sorted_candidates = sorted(word_scores.items(), key=lambda x: x[1], reverse=True)
        return [word for word, score in sorted_candidates[:top_k]]

    return []


def extract_topic_keywords(seg_texts: List[str], evidence_sentences: Optional[List[str]] = None, top_k: int = 10) -> List[str]:
    """
    提取主题关键词候选。从证据句子优先提取实体要素。
    """
    if evidence_sentences:
        return extract_topic_keywords_from_evidence(evidence_sentences, top_k)

    # fallback：从压缩文本提取（带噪声过滤）
    from collections import Counter
    import re

    stopwords = {
        '的', '了', '和', '是', '就', '都', '而', '及', '与', '着', '或', '一个', '没有', '我们', '你们', '他们',
        '这个', '那个', '这些', '那些', '这里', '那里', '什么', '怎么', '为什么', '怎么样', '怎么样',
        '好', '很', '太', '最', '更', '也', '还', '又', '但', '不过', '虽然', '因为', '所以', '如果', '那么',
        '可以', '可能', '应该', '需要', '觉得', '感觉', '觉得', '看到', '听说', '知道', '了解', '发现', '发现',
        '讨论', '聊天', '说', '讲', '问', '答', '回复', '发', '发消息', '消息', '群', '群里', '大家', '有人',
        '时间', '今天', '昨天', '明天', '现在', '当时', '一直', '已经', '还是', '不过', '就是', '然后', '之后',
        '上午', '下午', '晚上', '早上', '中午', '夜里', '凌晨', '点', '分', '秒',
        '图片', '表情', '语音', '文件', '分享', '链接', '视频', '音频', '附件'
    }

    combined_text = ' '.join(seg_texts)
    words = re.findall(r'[\w\u4e00-\u9fff]{2,8}', combined_text)
    filtered_words = [w for w in words if w not in stopwords and len(w.strip()) >= 2 and not is_noise_token(w)]
    word_freq = Counter(filtered_words)
    candidates = [word for word, freq in word_freq.most_common(top_k * 2) if freq >= 2][:top_k]

    return candidates


def select_topic_segments(
    seg_indices: List[int],
    seg_vecs: np.ndarray,
    segs: List[Segment],
    max_samples: int = 8
) -> List[int]:
    """
    改进的采样策略：
    1. 时间锚点：最早/中间/最晚 (3段)
    2. 中心代表：与centroid最相似的2-3段
    3. 多样代表：与已选最不相似但仍在topic内的1-2段
    """
    if len(seg_indices) <= max_samples:
        return seg_indices

    # 确保按时间排序（保险起见）
    seg_indices_sorted = sorted(seg_indices, key=lambda i: segs[i].start_ts)

    # 计算topic centroid
    topic_vecs = seg_vecs[seg_indices_sorted]
    centroid = np.mean(topic_vecs, axis=0)
    centroid = centroid / (np.linalg.norm(centroid) + 1e-12)

    selected = []

    # 1. 时间锚点（假设seg_indices按时间排序）
    n = len(seg_indices)
    selected.extend([
        seg_indices[0],      # earliest
        seg_indices[n // 2], # middle
        seg_indices[-1]      # latest
    ])

    # 2. 中心代表：与centroid最相似的
    similarities = topic_vecs @ centroid
    # 排除已选择的
    available_indices = [i for i in range(n) if seg_indices[i] not in selected]
    if available_indices:
        # 按相似度排序，取前2-3个
        sorted_by_sim = sorted(available_indices, key=lambda i: similarities[i], reverse=True)
        selected.extend([seg_indices[i] for i in sorted_by_sim[:3]])

    # 3. 多样代表：与已选最不相似
    if len(selected) < max_samples:
        remaining_slots = max_samples - len(selected)
        available_indices = [i for i in range(n) if seg_indices[i] not in selected]

        if available_indices:
            # 计算每个候选与已选集合的平均相似度，取最小的（最不相似）
            selected_vecs = seg_vecs[selected]
            avg_sims = []
            for i in available_indices:
                vec = seg_vecs[seg_indices[i]]
                sims_to_selected = selected_vecs @ vec
                avg_sim = float(np.mean(sims_to_selected))
                avg_sims.append((i, avg_sim))

            # 按平均相似度升序排序（最不相似在前）
            avg_sims.sort(key=lambda x: x[1])
            selected.extend([seg_indices[i] for i, _ in avg_sims[:remaining_slots]])

    # 去重并返回
    return list(dict.fromkeys(selected))[:max_samples]


def extract_evidence_sentences(
    seg: Segment,
    utts: List[Utterance],
    max_sentences: int = 2
) -> List[str]:
    """
    从segment中提取信息量最高、事件性最强的1-2句作为证据。
    加权：实体/专名/数字 + 动作词/冲突词
    """
    sentences = []

    # 从segment的所有utterance中提取句子
    for ui in seg.utter_idx:
        utt = utts[ui]
        # 清理文本
        text = strip_role_markers(utt.text.replace('\n', ' ').strip())
        if not text or is_low_info_text(text):
            continue

        # 按句子分割（简单按标点分割）
        parts = re.split(r'([。！？.!?])', text)
        for i in range(0, len(parts) - 1, 2):
            sentence = (parts[i] + parts[i + 1]).strip()
            if len(sentence) >= 5 and not is_low_info_text(sentence):
                sentences.append(sentence)

    if not sentences:
        return ["(无明确内容)"]

    # 实体/专名/数字关键词（加分项）
    entity_patterns = [
        r'\d+',  # 数字
        r'[A-Za-z]{2,}',  # 英文单词
        r'[\u4e00-\u9fff]{2,}[\u4e00-\u9fff]*',  # 中文词语
    ]

    # 动作词/冲突词（加分项）
    action_words = [
        '封禁', '裁员', '事故', '被骗', '收购', '背调', '爆炸', '翻车', '立场',
        '讨论', '吐槽', '比较', '求助', '确认', '计划', '复盘', '辟谣', '争论', '推荐',
        '询问', '回答', '分享', '转发', '更新', '进展', '发生', '发现', '发布', '宣布',
        '开始', '结束', '完成', '失败', '成功', '决定', '选择', '拒绝', '同意', '反对'
    ]

    def enhanced_score(sentence: str) -> float:
        base_score = info_score(sentence)

        # 实体密度加分（每出现一个实体加0.1）
        entity_bonus = 0
        for pattern in entity_patterns:
            matches = re.findall(pattern, sentence)
            entity_bonus += len(matches) * 0.1

        # 动作词加分（每出现一个动作词加0.2）
        action_bonus = 0
        for word in action_words:
            if word in sentence:
                action_bonus += 0.2

        return base_score + entity_bonus + action_bonus

    # 按增强评分排序
    scored_sentences = [(s, enhanced_score(s)) for s in sentences]
    scored_sentences.sort(key=lambda x: x[1], reverse=True)

    # 返回top sentences
    return [s for s, score in scored_sentences[:max_sentences] if score > 0]


# ----------------------------
# Topic labeling with LLM
# ----------------------------
def check_topic_label_quality(
    title: str,
    summary: str,
    keywords: List[str],
    topic_size_days: float = 0,
    coherence_score: float = 1.0
) -> Tuple[bool, str]:
    """
    检查生成的title和summary的质量。
    关键词约束改为软约束（warning而非fail）。
    返回 (is_good, reason)
    """
    warnings = []

    # 软约束：检查title是否包含关键词（仅warning，不fail）
    if keywords:
        title_lower = title.lower()
        has_keyword = any(kw.lower() in title_lower for kw in keywords)
        if not has_keyword:
            warnings.append(f"title未包含关键词候选（仅供参考）：{keywords}")

    # 检查是否只包含结构词而缺少实体（过泛标题）
    generic_patterns = [
        '日常闲聊', '闲聊', '日常', '碎片', '碎片化',
        '生活分享', '杂谈', '聊天', '话题讨论', '一些问题',
        '问题讨论', '随便聊聊', '闲扯', '闲聊几句'
    ]

    # 如果title只包含结构词+泛词，没有具体实体，则判不合格
    title_clean = title.replace('讨论', '').replace('关于', '').replace('围绕', '').replace('的', '').strip()
    if title_clean in generic_patterns or len(title_clean) < 3:
        return False, f"title过泛缺少具体实体：{title}"

    # 检查summary是否包含动作词
    action_words = ['讨论', '吐槽', '比较', '求助', '确认', '计划', '复盘', '辟谣', '争论', '推荐', '询问', '回答', '分享', '转发', '更新', '进展']
    has_action = any(word in summary for word in action_words)

    if not has_action:
        return False, "summary缺少动作词"

    # 检查title长度
    if len(title) > 20:
        return False, f"title过长：{len(title)}字符 > 20"

    # 检查summary长度
    if len(summary) > 70:
        return False, f"summary过长：{len(summary)}字符 > 70"

    # 软约束：长时间跨度的话题建议使用过渡模板（仅warning）
    if topic_size_days > 14 and coherence_score < 0.8:
        transition_patterns = ['从', '到', '转向', '围绕', '关于']
        has_transition = any(pattern in title for pattern in transition_patterns)
        if not has_transition:
            warnings.append(f"长时间跨度话题({topic_size_days:.1f}天)可考虑使用过渡模板")

    if warnings:
        return True, f"质量良好，但有建议：{'；'.join(warnings)}"

    return True, "质量良好"


def generate_topic_labels(
    segs: List[Segment],
    labels: np.ndarray,
    utts: List[Utterance],
    seg_vecs: np.ndarray,
    seg_texts: List[str],
    api_key: str,
    llm_model: str = "Moonshot-Kimi-K2-Instruct",
    llm_rpm: int = 60,
    llm_tpm: int = 100_000,
    llm_max_workers: int = 8,
    llm_max_tokens: int = 256,
    max_topics: int = 114514,
    max_samples_per_topic: int = 8,
    enable_quality_check: bool = True,
    max_retries: int = 1,
    infinite_rate_limit_retry: bool = True,
) -> Dict[int, Dict[str, str]]:
    """
    使用 LLM 为每个 topic 生成标题和摘要（并发调用 + RPM/TPM 限流）。

    Returns:
        Dict[topic_id, {"title": str, "summary": str}]
    """
    print(
        f"\n[topic-labeling] generating labels with LLM... workers={llm_max_workers} rpm={llm_rpm} tpm={llm_tpm}"
    )

    # 按 topic 分组
    topic_to_segs: Dict[int, List[int]] = {}
    for i, tid in enumerate(labels.tolist()):
        if tid == -1:
            continue
        topic_to_segs.setdefault(tid, []).append(i)

    # 重要：按“topic规模”选前N，而不是按 topic_id 排序
    # 否则容易出现大topic(如50/51)因为id靠后而没被标注
    def topic_size(tid: int) -> Tuple[int, int]:
        idxs = topic_to_segs.get(tid, [])
        msg_sum = sum(int(segs[i].msg_count) for i in idxs)
        return (msg_sum, len(idxs))

    topics_all = list(topic_to_segs.keys())
    topics_all.sort(key=lambda tid: topic_size(tid), reverse=True)
    topics = topics_all[:max_topics]

    client = OpenAI(
        api_key=api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )

    llm_rate_limiter = RateLimiter(rpm=int(llm_rpm), tpm=int(llm_tpm), window_seconds=60)
    topic_labels: Dict[int, Dict[str, str]] = {}
    print_lock = Lock()

    def is_rate_limit_error(err: Exception) -> bool:
        name = err.__class__.__name__.lower()
        msg = str(err).lower()
        if "ratelimit" in name or "rate limit" in msg or "429" in msg:
            return True
        return False

    def label_one_topic(tid: int) -> Tuple[int, Dict[str, str]]:
        # 改进的采样策略：时间锚点 + 中心代表 + 多样代表
        all_seg_indices = topic_to_segs[tid]
        seg_indices = select_topic_segments(
            all_seg_indices, seg_vecs, segs, max_samples_per_topic
        )

        # 提取关键词候选和梗候选
        topic_seg_texts = [seg_texts[si] for si in seg_indices if si < len(seg_texts)]

        # 从证据句子中提取关键词（实体优先）
        all_evidence_sentences = []
        for si in seg_indices:
            seg = segs[si]
            evidence = extract_evidence_sentences(seg, utts, max_sentences=2)
            all_evidence_sentences.extend(evidence)

        keywords = extract_topic_keywords(
            topic_seg_texts, evidence_sentences=all_evidence_sentences, top_k=8
        )
        memes = extract_topic_memes(topic_seg_texts, top_k=3)

        # 构造示例文本：压缩文本 + 证据句（控制段落数量而非字符截断）
        examples = []
        max_segments_for_input = min(10, len(seg_indices))  # 最多10段，避免输入过长
        selected_seg_indices = seg_indices[:max_segments_for_input]

        for si in selected_seg_indices:
            seg = segs[si]

            compressed = (
                seg_texts[si]
                if si < len(seg_texts)
                else build_segment_text(utts, seg.utter_idx, max_chars=400)
            )
            compressed = compressed[:400] + ("..." if len(compressed) > 400 else "")

            evidence_sentences = extract_evidence_sentences(seg, utts, max_sentences=2)
            evidence = " | ".join(evidence_sentences)

            example = f"""压缩内容：{compressed}

关键证据：{evidence}"""
            examples.append(example)

        combined_text = "\n\n---\n\n".join(examples)

        keyword_hint = f"关键词候选：{' / '.join(keywords)}" if keywords else ""
        meme_hint = f"梗候选：{' / '.join(memes)}" if memes else ""

        system_prompt = """你是一个群聊话题分析专家。

硬约束：
- title必须≤17字，包含具体实体/事件，不可使用"日常闲聊/碎片化讨论/生活分享/杂谈"等空泛词汇
- summary必须≤60字，包含至少一个动作词（如讨论/吐槽/比较/求助/确认/计划/复盘/辟谣/争论/推荐）
- 先选择1-2个最像主体事件的段落作为主要依据，再写title/summary
- summary末尾可选择用括号点一个梗，如（#xxx#）或（"xxx"），但不能抢主线
- 输出必须是严格JSON格式

软提示：
- 关键词候选仅供参考，可帮助识别主题实体；明显噪声/ID/字段名请忽略
- 如话题跨度较长且主题有漂移，可考虑"从A到B"或"围绕A与B"等过渡模板

允许的标题模板：
- 单事件："[实体]相关讨论"
- 对比类："A与B对比"
- 过程类："A进展更新"
- 争议类："围绕A的争论"
"""

        user_prompt = f"""以下是同一个话题下的群聊对话样本（已脱敏）：

{combined_text}

{keyword_hint}
{meme_hint}

请生成title和summary。"""

        topic_seg_indices = topic_to_segs[tid]
        if topic_seg_indices:
            start_times = [segs[i].start_ts for i in topic_seg_indices]
            end_times = [segs[i].end_ts for i in topic_seg_indices]
            topic_span_days = (
                (max(end_times) - min(start_times)).total_seconds() / 86400
            )

            topic_vecs = seg_vecs[topic_seg_indices]
            if len(topic_vecs) > 1:
                centroid = np.mean(topic_vecs, axis=0)
                centroid = centroid / (np.linalg.norm(centroid) + 1e-12)
                similarities = topic_vecs @ centroid
                coherence = float(np.mean(similarities))
            else:
                coherence = 1.0
        else:
            topic_span_days = 0.0
            coherence = 1.0

        last_err: Optional[Exception] = None
        attempt = 0
        rate_limit_hits = 0
        while True:
            try:
                temp = 0.3 if attempt == 0 else max(0.1, 0.3 - attempt * 0.1)
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ]

                llm_rate_limiter.wait_if_needed(
                    texts=[system_prompt, user_prompt],
                    extra_tokens=int(llm_max_tokens),
                )
                completion = client.chat.completions.create(
                    model=llm_model,
                    messages=messages,
                    extra_body={"enable_thinking": False},
                    temperature=temp,
                    max_tokens=int(llm_max_tokens),
                )

                response_text = completion.choices[0].message.content.strip()
                if "```json" in response_text:
                    response_text = (
                        response_text.split("```json")[1].split("```")[0].strip()
                    )
                elif "```" in response_text:
                    response_text = response_text.split("```")[1].split("```")[0].strip()

                result = json.loads(response_text)
                title = str(result.get("title", f"Topic {tid}")).strip()
                summary = str(result.get("summary", "")).strip()

                if enable_quality_check:
                    is_good, reason = check_topic_label_quality(
                        title, summary, keywords, topic_span_days, coherence
                    )
                    if not is_good and attempt < int(max_retries):
                        attempt += 1
                        with print_lock:
                            print(
                                f"  Topic {tid}: [重试 {attempt}/{max_retries}] {reason}"
                            )
                        continue
                    if not is_good:
                        with print_lock:
                            print(f"  Topic {tid}: [质量不佳] {reason}，仍使用结果")

                with print_lock:
                    print(f"  Topic {tid}: {title}")
                return tid, {"title": title, "summary": summary}

            except json.JSONDecodeError as e:
                last_err = e
                if attempt < int(max_retries):
                    attempt += 1
                    with print_lock:
                        print(f"  Topic {tid}: [JSON解析失败，重试 {attempt}/{max_retries}]")
                    continue
            except Exception as e:
                if infinite_rate_limit_retry and is_rate_limit_error(e):
                    rate_limit_hits += 1
                    wait = min(120.0, (2 ** min(rate_limit_hits, 6)) + float(np.random.rand()) * 2)
                    with print_lock:
                        print(f"  Topic {tid}: [rate-limit] sleep {wait:.1f}s then retry")
                    time.sleep(wait)
                    continue
                last_err = e
                if attempt < int(max_retries):
                    attempt += 1
                    with print_lock:
                        print(
                            f"  Topic {tid}: [重试 {attempt}/{max_retries}] API错误: {e}"
                        )
                    continue
            break

        with print_lock:
            print(f"  Topic {tid}: [ERROR] {last_err}")
        return tid, {"title": f"Topic {tid}", "summary": ""}

    max_workers = max(1, int(llm_max_workers))
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = [ex.submit(label_one_topic, tid) for tid in topics]
        for fut in as_completed(futures):
            tid, payload = fut.result()
            topic_labels[int(tid)] = payload

    return topic_labels


# ----------------------------
# Export
# ----------------------------
def export_results(
    out_dir: str,
    group_id: int,
    utts: List[Utterance],
    segs: List[Segment],
    labels: np.ndarray,
    merged_map: Optional[Dict[int, int]] = None,
    topic_labels: Optional[Dict[int, Dict[str, str]]] = None,
):
    os.makedirs(out_dir, exist_ok=True)

    for i, s in enumerate(segs):
        s.topic_id = int(labels[i])

    seg_out = []
    for s in segs:
        seg_out.append(
            {
                "group_id": group_id,
                "topic_id": s.topic_id,
                "start_ts": s.start_ts.isoformat(sep=" "),
                "end_ts": s.end_ts.isoformat(sep=" "),
                "utterance_count": len(s.utter_idx),
                "message_count": s.msg_count,
                "participants_count": len(s.participants),
                "participants": s.participants,
                "text_preview": s.text_preview,
                "utter_seq_min": int(min(utts[i].seqs[0] for i in s.utter_idx)),
                "utter_seq_max": int(max(utts[i].seqs[-1] for i in s.utter_idx)),
            }
        )

    with open(
        os.path.join(out_dir, "segments_with_topics.json"), "w", encoding="utf-8"
    ) as f:
        json.dump(seg_out, f, ensure_ascii=False, indent=2)

    topic_stats: Dict[int, Dict[str, Any]] = {}
    for s in segs:
        tid = s.topic_id
        if tid not in topic_stats:
            topic_stats[tid] = {
                "topic_id": tid,
                "segments": 0,
                "messages": 0,
                "participants": set(),
                "start_ts": s.start_ts,
                "end_ts": s.end_ts,
            }
        st = topic_stats[tid]
        st["segments"] += 1
        st["messages"] += s.msg_count
        st["participants"].update(s.participants)
        st["start_ts"] = min(st["start_ts"], s.start_ts)
        st["end_ts"] = max(st["end_ts"], s.end_ts)

    stats_out = []
    for tid, st in topic_stats.items():
        entry = {
            "topic_id": tid,
            "segments": st["segments"],
            "messages": st["messages"],
            "participants_count": len(st["participants"]),
            "start_ts": st["start_ts"].isoformat(sep=" "),
            "end_ts": st["end_ts"].isoformat(sep=" "),
        }

        # 添加 topic 标签
        if topic_labels and tid in topic_labels:
            entry["title"] = topic_labels[tid]["title"]
            entry["summary"] = topic_labels[tid]["summary"]

        stats_out.append(entry)

    stats_out.sort(key=lambda x: (x["topic_id"] == -1, -x["messages"]))
    with open(os.path.join(out_dir, "topic_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats_out, f, ensure_ascii=False, indent=2)

    if merged_map is not None:
        with open(
            os.path.join(out_dir, "merged_topic_map.json"), "w", encoding="utf-8"
        ) as f:
            json.dump(merged_map, f, ensure_ascii=False, indent=2)


# ----------------------------
# Main
# ----------------------------
def main(argv: Optional[List[str]] = None):
    """
    Entry point (CLI-compatible). Accepts optional argv for programmatic use.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="path to a ChatLab JSONL export or messages.json")
    ap.add_argument("--year", type=int, default=None, help="only use messages sent in this year")
    ap.add_argument("--out", default="out_topics", help="output directory")

    # DashScope
    ap.add_argument(
        "--api-key",
        default=os.environ.get("DASHSCOPE_API_KEY", ""),
        help="DashScope API key (or env DASHSCOPE_API_KEY)",
    )
    ap.add_argument("--embed-model", default="text-embedding-v4")
    ap.add_argument("--dimension", type=int, default=768)
    ap.add_argument("--embed-batch", type=int, default=10)
    ap.add_argument("--embed-dtype", choices=["float16", "float32"], default="float16")
    ap.add_argument("--embed-max-chars", type=int, default=1200)

    # utterance merge
    ap.add_argument("--merge-seconds", type=int, default=45)

    # segmentation
    # segmentation
    ap.add_argument("--hard-gap-seconds", type=int, default=8 * 60)
    ap.add_argument("--sim-threshold", type=float, default=0.45)
    ap.add_argument("--min-utts-per-seg", type=int, default=4)
    ap.add_argument("--min-seconds-before_split", type=int, default=0)
    ap.add_argument("--pass-b-merge-gap", type=float, default=60.0, help="Pass B合并最大时间间隔（降至60秒防止过度合并）")
    ap.add_argument("--pass-b-merge-sim", type=float, default=0.80, help="Pass B合并最小相似度（提高到0.80防止飘移）")
    ap.add_argument("--pass-b-max-utts", type=int, default=150, help="Pass B合并后段落最大utterance数量限制")

    # segment embedding cache
    ap.add_argument("--seg-embed-max-chars", type=int, default=1200)
    ap.add_argument(
        "--recompute-seg-emb",
        action="store_true",
        help="force recompute segment embeddings even if cache exists",
    )
    ap.add_argument(
        "--seg-low-info-min-chars",
        type=int,
        default=10,
        help="segment低信息判定的最小字符数阈值",
    )

    # clustering
    ap.add_argument("--min-cluster-size", type=int, default=3, help="允许更小的话题簇（降至3以捕获更多细粒度主题）")
    ap.add_argument("--dbscan-eps", type=float, default=0.18)
    ap.add_argument("--dbscan-min-samples", type=int, default=8)
    ap.add_argument("--umap-neighbors", type=int, default=20)
    ap.add_argument("--umap-components", type=int, default=15)
    ap.add_argument("--umap-min-dist", type=float, default=0.1)
    ap.add_argument("--hdbscan-min-samples", type=int, default=2)
    ap.add_argument("--cluster-selection", choices=["eom", "leaf"], default="leaf")
    ap.add_argument(
        "--no-umap",
        action="store_true",
        help="禁用UMAP降维，直接用HDBSCAN聚类（更保真但可能更慢）",
    )

    # clustering mode：用时间作“硬约束”或“弱特征”
    ap.add_argument(
        "--cluster-mode",
        choices=["time_augmented", "time_window", "global"],
        default="time_augmented",
        help="time_augmented: 时间弱特征(推荐)；time_window: 时间窗口硬切；global: 纯语义",
    )
    ap.add_argument(
        "--no-time-window",
        action="store_true",
        help="(兼容旧参数) 等价于 --cluster-mode global",
    )
    ap.add_argument(
        "--window-days", type=int, default=7, help="time_window 模式下的窗口大小（天）"
    )
    ap.add_argument(
        "--time-weight",
        type=float,
        default=0.10,
        help="time_augmented 模式下时间弱特征强度（0关闭）",
    )

    # short segment handling
    ap.add_argument("--min-seg-utts-for-cluster", type=int, default=3)
    ap.add_argument(
        "--assign-short-threshold",
        type=float,
        default=0.35,
        help="更积极分配噪声到最近topic（降低到0.35大幅减少噪声）",
    )
    ap.add_argument(
        "--assign-short-margin",
        type=float,
        default=0.08,
        help="分配噪声时的边际差阈值(top1-top2)（提高margin确保置信度）",
    )

    # refine mixed topics (二次拆分混杂topic)
    ap.add_argument("--no-refine", action="store_true", help="禁用混杂topic二次拆分")
    ap.add_argument(
        "--refine-min-topic-segs",
        type=int,
        default=20,
        help="topic段数>=该值才尝试二次拆分",
    )
    ap.add_argument(
        "--refine-coherence",
        type=float,
        default=0.72,
        help="topic平均cos到centroid低于该值才尝试二次拆分（提高到0.72更积极拆分混杂topic）",
    )
    ap.add_argument(
        "--refine-min-cluster-size",
        type=int,
        default=3,
        help="二次拆分时的min_cluster_size（降至3允许更小的子主题）",
    )
    ap.add_argument(
        "--refine-min-samples", type=int, default=2, help="二次拆分时的min_samples"
    )
    
    # heterogeneous topic refinement (size-variance based)
    ap.add_argument(
        "--hetero-min-segments",
        type=int,
        default=5,  # Lower to catch smaller heterogeneous topics like Topic 55
        help="异质性检测的最小段落数阈值",
    )
    ap.add_argument(
        "--hetero-max-seg-size",
        type=int,
        default=80,  # Lower to catch moderately large segments
        help="触发异质性检测的最大段落消息数阈值",
    )
    ap.add_argument(
        "--hetero-size-variance",
        type=float,
        default=2.0,  # Lower to catch more heterogeneous topics
        help="异质性检测的大小方差阈值（变异系数）",
    )
    
    # Noise re-clustering (second pass)
    ap.add_argument(
        "--recluster-noise",
        action="store_true",
        help="启用二次聚类以挽救大型噪声段落（推荐）",
    )
    ap.add_argument(
        "--recluster-min-messages",
        type=int,
        default=50,
        help="二次聚类的最小消息数阈值（默认50）",
    )
    ap.add_argument(
        "--recluster-min-cluster-size",
        type=int,
        default=3,
        help="二次聚类的最小簇大小（默认3）",
    )
    
    # contextual noise assignment
    ap.add_argument(
        "--context-assign-threshold",
        type=float,
        default=0.25,
        help="上下文噪声分配的基础相似度阈值（降低到0.25更激进分配）",
    )
    ap.add_argument(
        "--context-temporal-bonus",
        type=float,
        default=0.08,
        help="时间接近时的阈值降低量（提高到0.08增强时间权重）",
    )
    ap.add_argument(
        "--context-participant-bonus",
        type=float,
        default=0.08,
        help="参与者重叠时的阈值降低量（提高到0.08增强参与者权重）",
    )
    ap.add_argument(
        "--context-temporal-window",
        type=float,
        default=1.0,
        help="时间接近窗口（小时）",
    )
    ap.add_argument(
        "--context-min-participant-overlap",
        type=float,
        default=0.5,
        help="参与者重叠的最小比例",
    )
    
    ap.add_argument(
        "--refine-time-weight",
        type=float,
        default=0.10,
        help="二次拆分时的时间弱特征权重",
    )
    ap.add_argument(
        "--refine-gap-hours",
        type=float,
        default=72.0,
        help="topic最大段间隔(小时)超过该值也会触发二次拆分",
    )

    # rerank merge - 默认启用以减少话题碎片
    ap.add_argument(
        "--no-merge", action="store_true", help="禁用rerank合并（保留所有原始topic）"
    )
    ap.add_argument("--rerank-model", default="qwen3-rerank")
    ap.add_argument(
        "--candidate-cos", type=float, default=0.78, help="候选topic的余弦相似度阈值"
    )
    ap.add_argument("--topk-candidates", type=int, default=30)
    ap.add_argument("--merge-score", type=float, default=0.90, help="rerank合并阈值")
    ap.add_argument(
        "--merge-coherence-loss",
        type=float,
        default=0.02,
        help="rerank合并允许的离散度恶化阈值",
    )
    ap.add_argument(
        "--merge-max-gap-days",
        type=float,
        default=7.0,
        help="rerank合并允许的最大时间间隔(天)",
    )

    # topic labeling - 默认启用
    ap.add_argument(
        "--no-labels", action="store_true", help="禁用自动标签生成（节省API调用）"
    )
    ap.add_argument(
        "--max-label-topics", type=int, default=114514, help="最多为多少个topic生成标签"
    )
    ap.add_argument("--label-model", default="Moonshot-Kimi-K2-Instruct", help="LLM模型名")
    ap.add_argument("--label-workers", type=int, default=8, help="并发生成标签的worker数")
    ap.add_argument("--label-rpm", type=int, default=60, help="LLM每分钟请求数上限(RPM)")
    ap.add_argument("--label-tpm", type=int, default=100_000, help="LLM每分钟token上限(TPM)")
    ap.add_argument("--label-max-tokens", type=int, default=256, help="LLM每次输出max_tokens(用于控TPM)")
    ap.add_argument("--label-retries", type=int, default=1, help="LLM失败/质量重试次数")
    ap.add_argument("--no-label-quality-check", action="store_true", help="禁用title/summary质量检查")
    ap.add_argument(
        "--no-label-infinite-rate-limit-retry",
        action="store_true",
        help="Disable infinite retries on LLM rate-limit errors (default: keep retrying)",
    )

    # Debugging / Limits
    ap.add_argument("--limit", type=int, help="Limit number of utterances to process (for testing)")
    ap.add_argument("--verbose", action="store_true", help="Enable verbose logging")
    ap.add_argument(
        "--no-early-stop",
        action="store_true",
        help="Do not stop on the first embedding error (continue remaining batches)",
    )

    args = ap.parse_args(argv)

    if not args.api_key:
        raise SystemExit(
            "Missing DashScope API key. Set --api-key or env DASHSCOPE_API_KEY."
        )

    os.makedirs(args.out, exist_ok=True)

    group_id, messages = load_messages(args.input, year=args.year)
    print(f"[1] loaded group_id={group_id}, messages={len(messages)}")

    seq_to_text = build_seq_lookup(messages)
    print(f"[2] seq lookup size={len(seq_to_text)}")

    utts = build_utterances(messages, seq_to_text, merge_seconds=args.merge_seconds)
    utts = build_utterances(messages, seq_to_text, merge_seconds=args.merge_seconds)
    if args.limit and args.limit > 0:
        print(f"[3] Limiting utterances to {args.limit} (of {len(utts)})")
        utts = utts[:args.limit]
    else:
        print(f"[3] utterances={len(utts)}")

    # Create rate limiter: RPM=1800, TPM=1.2M
    rate_limiter = RateLimiter(rpm=1800, tpm=1200000, window_seconds=60)
    client = DashScopeClient(api_key=args.api_key, rate_limiter=rate_limiter, verbose=args.verbose)
    stop_on_error = not args.no_early_stop

    # 1) utterances embedding -> memmap
    mm_path = os.path.join(
        args.out, f"utter_vecs_{args.dimension}_{args.embed_dtype}.bin"
    )
    utt_vecs_mm = embed_utterances_to_memmap(
        client,
        utts,
        mm_path,
        model=args.embed_model,
        dimension=args.dimension,
        batch_size=args.embed_batch,
        max_chars_per_text=args.embed_max_chars,
        dtype=args.embed_dtype,
        stop_on_error=stop_on_error,
        verbose=args.verbose,
    )
    print(f"[4] utterance vectors memmap: {mm_path} shape={utt_vecs_mm.shape}")

    # 2) Segmentation (Pass A + Pass B)
    print("[5] Segmenting (Pass A: aggressive split)...")
    segs_a = build_segments(
        utts,
        utt_vecs_mm,
        hard_gap_seconds=args.hard_gap_seconds,
        sim_threshold=args.sim_threshold,
        min_utts_per_segment=args.min_utts_per_seg,
        min_seconds_before_split=args.min_seconds_before_split,
        max_preview_chars=220,
    )
    print(f"    Pass A got {len(segs_a)} segments. Running Pass B (merge adjacent)...")

    segs = merge_adjacent_segments(
        segs_a,
        None, # seg_vecs not ready
        utts,
        utt_vecs_mm,
        sim_threshold=args.pass_b_merge_sim,
        max_gap_seconds=args.pass_b_merge_gap,
        max_utts=args.pass_b_max_utts,
    )
    print(f"    Pass B result: {len(segs)} segments.")

    # 3) segment embeddings (关键：用压缩段文本再 embed)
    seg_cache = os.path.join(args.out, f"segment_vecs_{args.dimension}.npy")
    # 同步生成压缩文本（用于诊断/低信息过滤）；embed_segments 内部也会生成一次，但这里保留便于后续逻辑
    seg_texts = [
        build_segment_text(utts, s.utter_idx, max_chars=args.seg_embed_max_chars)
        for s in segs
    ]
    seg_vecs = embed_segments(
        client=client,
        segs=segs,
        utts=utts,
        out_cache_path=seg_cache,
        model=args.embed_model,
        dimension=args.dimension,
        batch_size=min(args.embed_batch, 10),
        max_chars=args.seg_embed_max_chars,
        force_recompute=args.recompute_seg_emb,
        stop_on_error=stop_on_error,
        verbose=args.verbose,
    )
    print(f"[6] segment vectors: {seg_vecs.shape} cache={seg_cache}")

    # 4) clustering: optionally exclude short segments from clustering
    long_mask = np.array(
        [len(s.utter_idx) >= args.min_seg_utts_for_cluster for s in segs], dtype=bool
    )
    low_info_mask = np.array(
        [
            segment_is_low_info(seg_texts[i], min_chars=args.seg_low_info_min_chars)
            for i in range(len(segs))
        ],
        dtype=bool,
    )
    # 低信息段直接视为噪声：不参与聚类，也不在后续被强行分配topic
    cluster_mask = long_mask & (~low_info_mask)

    seg_vecs_long = seg_vecs[cluster_mask]

    labels = np.full((len(segs),), -1, dtype=int)
    if len(seg_vecs_long) > 0:
        cluster_kwargs = {
            "min_cluster_size": args.min_cluster_size,
            "dbscan_eps": args.dbscan_eps,
            "dbscan_min_samples": args.dbscan_min_samples,
            "umap_neighbors": args.umap_neighbors,
            "umap_components": args.umap_components,
            "umap_min_dist": args.umap_min_dist,
            "min_samples": args.hdbscan_min_samples,
            "cluster_selection_method": args.cluster_selection,
            "use_umap": (not args.no_umap),
        }

        # 兼容旧参数
        cluster_mode = "global" if args.no_time_window else args.cluster_mode

        long_indices = np.where(cluster_mask)[0]
        segs_long = [segs[i] for i in long_indices]

        if cluster_mode == "time_window":
            labels_long = cluster_segments_with_time_window(
                seg_vecs_long,
                segs_long,
                window_days=args.window_days,
                **cluster_kwargs,
            )
        elif cluster_mode == "time_augmented":
            X_long = augment_seg_vecs_with_time(
                seg_vecs_long, segs_long, time_weight=args.time_weight
            )
            labels_long = cluster_segments(X_long, **cluster_kwargs)
        else:
            labels_long = cluster_segments(seg_vecs_long, **cluster_kwargs)

        labels[cluster_mask] = labels_long

    # 5) assign short segments
    labels = assign_short_segments(
        seg_vecs=seg_vecs,
        labels=labels,
        segs=segs,
        min_utts_for_cluster=args.min_seg_utts_for_cluster,
        assign_threshold=args.assign_short_threshold,
        assign_margin=args.assign_short_margin,
    )
    
    # 5.5) second-pass noise assignment with contextual information
    labels = assign_noise_with_context(
        seg_vecs=seg_vecs,
        labels=labels,
        segs=segs,
        min_utts_for_cluster=args.min_seg_utts_for_cluster,
        base_threshold=args.context_assign_threshold,
        temporal_bonus=args.context_temporal_bonus,
        participant_bonus=args.context_participant_bonus,
        temporal_window_hours=args.context_temporal_window,
        min_participant_overlap=args.context_min_participant_overlap,
    )
    
    # 保持低信息段为噪声
    labels[low_info_mask] = -1

    uniq = sorted(set(labels.tolist()))
    print(
        f"[7] topics (including -1): {len(uniq)}  labels={uniq[:10]}{'...' if len(uniq) > 10 else ''}"
    )
    # 诊断：输出内聚度最低的 topic，便于调参/发现混杂簇
    try:
        topic_coherence_report(seg_vecs, labels, segs, top_k=12)
    except Exception:
        pass
    # 诊断：输出低信息段占比最高的 topic
    try:
        topic_low_info_report(
            seg_texts=seg_texts,
            labels=labels,
            top_k=12,
            min_chars=args.seg_low_info_min_chars,
        )
    except Exception:
        pass

    merged_map = None
    if not args.no_merge:
        labels2, old_to_new = merge_topics_with_rerank(
            client=client,
            seg_vecs=seg_vecs,
            labels=labels,
            segs=segs,
            seg_texts=seg_texts,
            rerank_model=args.rerank_model,
            candidate_cos=args.candidate_cos,
            topk_candidates=args.topk_candidates,
            merge_score_threshold=args.merge_score,
            coherence_loss_threshold=args.merge_coherence_loss,
            max_gap_days=args.merge_max_gap_days,
        )
        merged_map = old_to_new
        labels = labels2
        print(
            f"[8] topics after merge (excluding -1): {len(set([t for t in labels.tolist() if t != -1]))}"
        )

    # 8.5) refine mixed topics（在merge之后拆分，避免被merge提前吞掉）
    if not args.no_refine:
        labels = refine_mixed_topics(
            seg_vecs=seg_vecs,
            labels=labels,
            segs=segs,
            time_weight=args.refine_time_weight,
            min_topic_segs=args.refine_min_topic_segs,
            min_cluster_size=args.refine_min_cluster_size,
            min_samples=args.refine_min_samples,
            use_umap=False,
            coherence_threshold=args.refine_coherence,
            gap_hours_threshold=args.refine_gap_hours,
        )
        print(
            f"[8.5] topics after refine (excluding -1): {len(set([t for t in labels.tolist() if t != -1]))}"
        )
        
        # 8.6) refine large heterogeneous topics (size-variance based)
        labels = refine_large_heterogeneous_topics(
            seg_vecs=seg_vecs,
            labels=labels,
            segs=segs,
            time_weight=args.refine_time_weight,
            min_segments_for_check=args.hetero_min_segments,
            max_segment_size_threshold=args.hetero_max_seg_size,
            size_variance_threshold=args.hetero_size_variance,
            min_cluster_size=args.refine_min_cluster_size,
            min_samples=args.refine_min_samples,
        )
        print(
            f"[8.6] topics after hetero-refine (excluding -1): {len(set([t for t in labels.tolist() if t != -1]))}"
        )
        
        # 8.7) second-pass clustering for large noise segments
        if args.recluster_noise:
            labels = recluster_large_noise(
                seg_vecs=seg_vecs,
                labels=labels,
                segs=segs,
                min_messages=args.recluster_min_messages,
                min_cluster_size=args.recluster_min_cluster_size,
                use_umap=not args.no_umap,
            )
            print(
                f"[8.7] topics after noise-recluster (excluding -1): {len(set([t for t in labels.tolist() if t != -1]))}"
            )

    # 9) topic labeling (默认启用)
    topic_labels = None
    if not args.no_labels:
        infinite_rate_limit_retry = not args.no_label_infinite_rate_limit_retry
        topic_labels = generate_topic_labels(
            segs=segs,
            labels=labels,
            utts=utts,
            seg_vecs=seg_vecs,
            seg_texts=seg_texts,
            api_key=args.api_key,
            max_topics=args.max_label_topics,
            llm_model=args.label_model,
            llm_rpm=args.label_rpm,
            llm_tpm=args.label_tpm,
            llm_max_workers=args.label_workers,
            llm_max_tokens=args.label_max_tokens,
            enable_quality_check=(not args.no_label_quality_check),
            max_retries=args.label_retries,
            infinite_rate_limit_retry=infinite_rate_limit_retry,
        )
        print(f"[9] generated labels for {len(topic_labels)} topics")

    export_results(
        args.out,
        group_id,
        utts,
        segs,
        labels,
        merged_map=merged_map,
        topic_labels=topic_labels,
    )
    print(
        f"[done] exported:\n  {args.out}/segments_with_topics.json\n  {args.out}/topic_stats.json"
    )
    if merged_map is not None:
        print(f"  {args.out}/merged_topic_map.json")


def run_chat_topics(
    input_path: str,
    out_dir: str,
    api_key: Optional[str] = None,
    extra_args: Optional[List[str]] = None,
    year: Optional[int] = None,
) -> None:
    """
    Programmatic runner that mirrors the CLI behavior.

    Args:
        input_path: path to a ChatLab JSONL export or messages.json
        out_dir: directory to write outputs
        api_key: optional DashScope API key (falls back to env)
        extra_args: additional CLI-style arguments to forward
        year: only use messages sent in this year
    """
    argv: List[str] = [
        "--input",
        input_path,
        "--out",
        out_dir,
    ]
    if api_key:
        argv += ["--api-key", api_key]
    if year is not None:
        argv += ["--year", str(year)]
    if extra_args:
        argv += list(extra_args)
    main(argv)


if __name__ == "__main__":
    main()

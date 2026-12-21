#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Split a whole year of chat into conversations, one chunk of 150-300 messages at a time.

    uv run -m analysis.topic_llm.split --input raw_test.jsonl --year 2026 --dry-run
    uv run -m analysis.topic_llm.split --input raw_test.jsonl --year 2026 --model qwen3.8-flash

The chunks, the prompt and the request are the ones scored in analysis/topic_eval, and the
models and API keys come from its models.toml and keys.toml. This sends the chat text of
the whole year to the provider of the model.

Every answer is saved at once, so an interrupted run continues where it stopped. A failed
chunk is sent once more in the same run and again in the next one. A chunk the provider's
moderation rejected is not sent again; --fallback names a second model for it and for
anything else the first model could not do.

Output, in analysis/out_topic_llm/ unless --out says otherwise:
    chunks.json     the chunks as sent
    speakers.json   aliases -> QQ number and nickname; stays local
    runs/<model>/<chunk>.json
    threads.json    every conversation in time order: title, summary, time span, speakers,
                    the seqs of its messages, and their ids in the chunk
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from analysis.pipeline.io import ensure_dir, write_json
from analysis.topic_eval.dataset import build_chunk, load_chat
from analysis.topic_eval.run import (
    DEFAULT_CONFIG, load_keys, load_models, load_result, missing_keys, result_path, run_model,
)
from analysis.topic_eval.threads import parse_split, prompt_hash

DEFAULT_OUT = "analysis/out_topic_llm"
# Failures that may not happen again; a rejection by moderation would.
RETRY = ("error", "truncated", "bad_output")
ATTEMPTS = 2


def saved(out_dir: str, name: str, chunk: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The saved answer of a model for exactly this chunk, if there is one."""
    result = load_result(result_path(out_dir, name, chunk["id"]))
    return result if result and result["prompt_hash"] == prompt_hash(chunk["messages"]) else None


def is_ok(out_dir: str, name: str, chunk: Dict[str, Any]) -> bool:
    result = saved(out_dir, name, chunk)
    return result is not None and result["status"] == "ok"


def send(models: Dict[str, Dict[str, Any]], names: List[str], keys: Dict[str, str],
         chunks: List[Dict[str, Any]], out_dir: str, workers: Optional[int]) -> None:
    """Each model gets the chunks that the ones before it could not do."""
    done: Set[str] = set()
    for name in names:
        model = {**models[name], **({"workers": workers} if workers else {})}
        todo = [c for c in chunks if c["id"] not in done]
        for attempt in range(ATTEMPTS):
            if attempt and not any((r := saved(out_dir, name, c)) and r["status"] in RETRY for c in todo):
                break
            # A local server needs no key, but the client insists on one.
            run_model(model, keys.get(model["provider"], "none"), todo, out_dir, retry=RETRY)
        done |= {c["id"] for c in todo if is_ok(out_dir, name, c)}


def collect(chunks: List[Dict[str, Any]], names: List[str], out_dir: str) -> Tuple[
        List[Dict[str, Any]], Counter, List[str], int]:
    """(threads, chunks per model, chunks without an answer, messages in no thread)."""
    threads: List[Dict[str, Any]] = []
    used: Counter = Counter()
    missing: List[str] = []
    alone = 0
    for chunk in chunks:
        messages = chunk["messages"]
        name = next((n for n in names if is_ok(out_dir, n, chunk)), None)
        if name is None:
            missing.append(chunk["id"])
            alone += len(messages)
            continue
        used[name] += 1
        split = parse_split(saved(out_dir, name, chunk)["answer"], len(messages))
        alone += sum(1 for label in split.labels if label is None or label < 0)
        for index, info in enumerate(split.threads):
            members = [m for m, label in zip(messages, split.labels) if label == index]
            if not members:
                continue
            # The export reuses a seq now and then (3 times in 2026); chunk and id are exact.
            threads.append({
                "id": f"{chunk['id']}-{index + 1}",
                "chunk": chunk["id"],
                "model": name,
                "title": info["title"],
                "summary": info["summary"],
                "start": members[0]["time"],
                "end": members[-1]["time"],
                "speakers": dict(Counter(m["speaker"] for m in members).most_common()),
                "messages": [m["seq"] for m in members],
                "ids": [m["id"] for m in members],
            })
    threads.sort(key=lambda t: (t["start"], t["id"]))
    return threads, used, missing, alone


def print_usage(models: Dict[str, Dict[str, Any]], names: List[str], chunks: List[Dict[str, Any]],
                out_dir: str) -> None:
    """Tokens and cost of the saved answers. Calls whose answer was replaced are not counted."""
    for name in names:
        results = [r for c in chunks if (r := saved(out_dir, name, c)) and r.get("output_tokens") is not None]
        if not results:
            continue
        model = models[name]
        tokens_in = sum(r["input_tokens"] for r in results)
        tokens_out = sum(r["output_tokens"] for r in results)
        cost = (tokens_in * model.get("price_input", 0) + tokens_out * model.get("price_output", 0)) / 1e6
        print(f"[{name}] {len(results)} answers, {tokens_in:,} input + {tokens_out:,} output tokens"
              + (f", about {model.get('currency', '')}{cost:.2f}" if "price_output" in model else ""))


def main() -> None:
    ap = argparse.ArgumentParser(description="Split a year of chat into conversations with an LLM")
    ap.add_argument("--input", required=True, help="Path to a ChatLab JSONL export or messages.json")
    ap.add_argument("--year", type=int, default=None, help="Only use messages sent in this year")
    ap.add_argument("--model", help="Name from models.toml")
    ap.add_argument("--fallback", help="Second model for the chunks the first one could not do")
    ap.add_argument("--workers", type=int, default=None, help="Parallel requests (default: from models.toml, else 4)")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Model configuration file")
    ap.add_argument("--out", default=DEFAULT_OUT, help="Output directory")
    ap.add_argument("--max-messages", type=int, default=300, help="Maximum messages per chunk")
    ap.add_argument("--limit", type=int, default=None, help="Only use the first N chunks (for a quick test)")
    ap.add_argument("--dry-run", action="store_true", help="Build the chunks and exit without sending")
    args = ap.parse_args()

    models = load_models(args.config)
    names = [n for n in (args.model, args.fallback) if n]
    unknown = [n for n in names if n not in models]
    if unknown:
        raise SystemExit(f"Not in {args.config}: {', '.join(unknown)}")
    if not args.dry_run and not args.model:
        raise SystemExit("Choose a model with --model; `uv run -m analysis.topic_eval.run` lists them")
    keys_path = args.config.with_name("keys.toml")
    keys = load_keys(keys_path)
    missing = missing_keys([models[n] for n in names], keys)
    if missing and not args.dry_run:
        lines = "\n".join(f'  {provider} = "..."' for provider in sorted(missing))
        raise SystemExit(f"Add the missing API keys to {keys_path}:\n{lines}")

    chat = load_chat(args.input, args.year)
    chunks = [build_chunk(chat, start, end) for start, end in chat.ranges(args.max_messages)]
    ensure_dir(args.out)
    write_json(str(Path(args.out) / "chunks.json"), {"year": args.year, "max_messages": args.max_messages,
                                                     "chunks": chunks})
    write_json(str(Path(args.out) / "speakers.json"), chat.speaker_table())
    chunks = chunks[: args.limit]
    n_messages = sum(len(c["messages"]) for c in chunks)
    print(f"{len(chunks)} chunks, {n_messages} messages -> {args.out}/chunks.json")
    if args.dry_run:
        print("[dry-run] nothing was sent")
        return

    send(models, names, keys, chunks, args.out, args.workers)
    threads, used, missing_chunks, alone = collect(chunks, names, args.out)
    write_json(str(Path(args.out) / "threads.json"), threads)

    print_usage(models, names, chunks, args.out)
    sources = ", ".join(f"{count} chunks by {name}" for name, count in used.items()) or "no chunk"
    print(f"[done] {len(threads)} conversations from {sources}; "
          f"{alone / n_messages:.1%} of the messages are in none -> {args.out}/threads.json")
    if missing_chunks:
        print(f"[warn] {len(missing_chunks)} chunks have no usable answer; run again to retry, "
              f"or add --fallback: {', '.join(missing_chunks)}")


if __name__ == "__main__":
    main()

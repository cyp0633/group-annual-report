#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Send the evaluation chunks to the models configured in models.toml.

    uv run -m analysis.topic_eval.run                              # list the models
    uv run -m analysis.topic_eval.run --dry-run                    # show what would be sent
    uv run -m analysis.topic_eval.run --models deepseek-flash ...  # run

This sends chat text to the provider of each selected model. API keys are read from
keys.toml next to the model configuration. Every answer is saved at once, so an interrupted run continues where it stopped, and only failed calls are repeated.
"""

from __future__ import annotations

import argparse
import json
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlsplit

from openai import APIError, OpenAI, Timeout

from analysis.pipeline.io import ensure_dir, write_json
from analysis.topic_eval.dataset import DEFAULT_OUT, load_dataset
from analysis.topic_eval.schema import Schema
from analysis.topic_eval.threads import answer_schema, build_prompt, parse_split, prompt_hash, system_prompt

DEFAULT_CONFIG = Path(__file__).with_name("models.toml")

# Enough for the answer and for the reasoning that counts towards the limit.
DEFAULT_MAX_TOKENS = 65536

# How providers word a request that their content moderation rejected.
MODERATION_MARKERS = (
    "data_inspection_failed", "datainspectionfailed", "inappropriate content",  # Qwen
    "content exists risk",  # DeepSeek
    "不安全或敏感内容",  # Zhipu
    "content_filter",
)
MODERATION_FINISH_REASONS = ("content_filter", "sensitive")


def load_models(path: Path) -> Dict[str, Dict[str, Any]]:
    """Models by name, each with the settings of its provider merged in, prices in yuan."""
    with open(path, "rb") as f:
        config = tomllib.load(f)
    models = {}
    for model in config["models"]:
        if model["name"] in models:
            raise SystemExit(f"{path}: two models are named {model['name']}")
        if model["provider"] not in config["providers"]:
            raise SystemExit(f"{path}: {model['name']} uses the unknown provider {model['provider']}")
        model = {**config["providers"][model["provider"]], **model}
        rate = config.get("cny_per_usd")
        if rate and model.get("currency") == "$":
            for key in ("price_input", "price_cached", "price_output"):
                if key in model:
                    model[key] *= rate
            model["currency"] = "¥"
        models[model["name"]] = model
    return models


def load_keys(path: Path) -> Dict[str, str]:
    """API keys by provider, without the ones that are still empty."""
    if not path.exists():
        return {}
    with open(path, "rb") as f:
        return {provider: key for provider, key in tomllib.load(f).items() if key}


def missing_keys(models: List[Dict[str, Any]], keys: Dict[str, str]) -> Set[str]:
    return {m["provider"] for m in models if not m.get("no_key") and m["provider"] not in keys}


def result_path(out_dir: str, model_name: str, chunk_id: str) -> Path:
    return Path(out_dir) / "runs" / model_name / f"{chunk_id}.json"


def load_result(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def request_params(model: Dict[str, Any]) -> Dict[str, Any]:
    """
    What identifies a request besides the messages. Saved answers are found again by it, so
    `delivery` adds the rest: a schema or a cache key does not change what is asked.
    """
    params: Dict[str, Any] = {"model": model["model"], **model.get("params", {})}
    if "max_completion_tokens" not in params:
        params.setdefault("max_tokens", DEFAULT_MAX_TOKENS)
    if model.get("json_mode", True):
        params.setdefault("response_format", {"type": "json_object"})
    return params


def delivery(model: Dict[str, Any], schema: Optional[Schema] = None, cache_key: Optional[str] = None) -> Dict[str, Any]:
    """
    Parameters that hold the answer to its schema and make a cached prefix likely, for the
    models and providers that support them.
    """
    out: Dict[str, Any] = {}
    if schema and model.get("json_schema"):
        out["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}
        if model.get("schema_body"):
            body = dict(model.get("params", {}).get("extra_body", {}))
            for name, value in model["schema_body"].items():
                body[name] = {**body[name], **value} if isinstance(body.get(name), dict) else value
            out["extra_body"] = body
    if cache_key and model.get("cache_key"):
        out["prompt_cache_key"] = cache_key
    return out


def token_counts(usage: Any) -> Dict[str, Optional[int]]:
    """Tokens of a call. The output includes the thinking, the input the part read from the cache."""
    if usage is None:
        return {"input_tokens": None, "output_tokens": None}
    counts = {"input_tokens": usage.prompt_tokens, "output_tokens": usage.completion_tokens}
    details = {"cached_tokens": (usage.prompt_tokens_details, "cached_tokens"),
               "thinking_tokens": (usage.completion_tokens_details, "reasoning_tokens")}
    return counts | {name: getattr(part, key, None) for name, (part, key) in details.items() if part is not None}


def usage_cost(results: List[Dict[str, Any]], model: Dict[str, Any]) -> Tuple[int, int, int, float]:
    """(input, of which cached, output tokens, cost) of saved answers."""
    tokens_in, cached, tokens_out = (sum(r.get(k) or 0 for r in results) for k in ("input_tokens", "cached_tokens", "output_tokens"))
    full = model.get("price_input", 0)
    cost = ((tokens_in - cached) * full + cached * model.get("price_cached", full) + tokens_out * model.get("price_output", 0)) / 1e6
    return tokens_in, cached, tokens_out, cost


LIMITS = ("max_tokens", "max_completion_tokens")


def same_request(old: Dict[str, Any], params: Dict[str, Any]) -> bool:
    """
    Whether a saved result answers this request. An answer that was complete under a lower
    token limit stays valid when only the limit was raised.
    """
    if old["params"] == params:
        return True
    rest = lambda p: {k: v for k, v in p.items() if k not in LIMITS}
    return (old["status"] == "ok" and rest(old["params"]) == rest(params)
            and all(old["params"].get(k, 0) <= params.get(k, 0) for k in LIMITS))


def call_model(client: OpenAI, model: Dict[str, Any], chunk: Dict[str, Any]) -> Dict[str, Any]:
    """Ask for one chunk. Returns the result to save; failures are reported in `status`."""
    params = request_params(model)
    result: Dict[str, Any] = {"prompt_hash": prompt_hash(chunk), "params": params}
    started = time.monotonic()
    parts: List[str] = []
    finish_reason = usage = None
    try:
        # Streaming keeps the connection alive while a model is thinking.
        stream = client.chat.completions.create(
            messages=[
                {"role": "system", "content": system_prompt(chunk)},
                {"role": "user", "content": build_prompt(chunk)},
            ],
            stream=True,
            stream_options={"include_usage": True},
            **{**params, **delivery(model, answer_schema(chunk))},
        )
        for event in stream:
            usage = event.usage or usage
            for choice in event.choices:
                parts.append(choice.delta.content or "")
                finish_reason = choice.finish_reason or finish_reason
    except Exception as e:
        # A rejection in the middle of a stream is an APIError without a status code.
        rejected = isinstance(e, APIError) and any(s in str(e).lower() for s in MODERATION_MARKERS)
        return {**result, "status": "blocked" if rejected else "error", "detail": f"{type(e).__name__}: {e}"}

    text = "".join(parts)
    result.update(
        seconds=round(time.monotonic() - started, 1),
        **token_counts(usage),
        answer=text,
    )
    if finish_reason in MODERATION_FINISH_REASONS:
        return {**result, "status": "blocked", "detail": f"finish_reason={finish_reason}"}
    if finish_reason == "network_error":  # Zhipu reports a failed generation this way
        return {**result, "status": "error", "detail": "finish_reason=network_error"}
    if finish_reason == "length":
        return {**result, "status": "truncated", "detail": "max_tokens reached"}
    try:
        parse_split(text, len(chunk["messages"]), len(chunk.get("context", [])))
    except ValueError as e:
        return {**result, "status": "bad_output", "detail": str(e)}
    return {**result, "status": "ok"}


def run_model(
    model: Dict[str, Any],
    api_key: str,
    chunks: List[Dict[str, Any]],
    out_dir: str,
    retry: Tuple[str, ...] = ("error",),
) -> None:
    """Send the chunks that have no saved result, or one whose status is in `retry`."""
    name = model["name"]
    params = request_params(model)
    todo = []
    for chunk in chunks:
        old = load_result(result_path(out_dir, name, chunk["id"]))
        reusable = (
            old is not None
            and old["status"] not in retry
            and old["prompt_hash"] == prompt_hash(chunk)
            and same_request(old, params)
        )
        if not reusable:
            todo.append(chunk)
    print(f"[{name}] {len(chunks) - len(todo)} chunks already done, {len(todo)} to send to {model['base_url']}")
    if not todo:
        return

    # Thinking takes long, connecting does not: without a limit of its own, a broken IPv6
    # route delays every new connection by minutes before IPv4 is tried.
    timeout = Timeout(1800, connect=5)
    client = OpenAI(api_key=api_key, base_url=model["base_url"], max_retries=5, timeout=timeout)
    ensure_dir(str(result_path(out_dir, name, "").parent))
    with ThreadPoolExecutor(max_workers=model.get("workers", 4)) as pool:
        futures = {pool.submit(call_model, client, model, c): c for c in todo}
        for done, future in enumerate(as_completed(futures), 1):
            chunk, result = futures[future], future.result()
            write_json(str(result_path(out_dir, name, chunk["id"])), result)
            detail = f" ({result['detail'][:200]})" if "detail" in result else ""
            print(f"[{name}] {done}/{len(todo)} {chunk['id']}: {result['status']}{detail}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the topic evaluation on the configured models")
    ap.add_argument("--models", nargs="+", default=[], help="Names from the config file")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Model configuration file")
    ap.add_argument("--out", default=DEFAULT_OUT, help="Directory with dataset.json; results go to runs/")
    ap.add_argument("--limit", type=int, default=None, help="Only use the first N chunks (for a quick test)")
    ap.add_argument("--workers", type=int, default=None, help="Parallel requests (default: from models.toml, else 4)")
    ap.add_argument("--dry-run", action="store_true", help="Print the first request and exit without sending")
    args = ap.parse_args()

    models = load_models(args.config)
    keys_path = args.config.with_name("keys.toml")
    keys = load_keys(keys_path)
    chunks = load_dataset(args.out)["chunks"][: args.limit]

    if args.dry_run:
        print(system_prompt(chunks[0]), build_prompt(chunks[0]), sep="\n\n" + "-" * 60 + "\n\n")
        print(f"\n[dry-run] nothing was sent; a run sends {len(chunks)} chunks like this one to each model")
        return
    if not args.models:
        print(f"Models in {args.config} (select with --models):")
        for m in models.values():
            state = f"no key for {m['provider']}" if missing_keys([m], keys) else "ready"
            print(f"  {m['name']:<24} {urlsplit(m['base_url']).netloc:<36} {state}")
        return

    unknown = [n for n in args.models if n not in models]
    if unknown:
        raise SystemExit(f"Not in {args.config}: {', '.join(unknown)}")
    selected = [models[n] for n in args.models]
    missing = missing_keys(selected, keys)
    if missing:
        lines = "\n".join(f'  {provider} = "..."' for provider in sorted(missing))
        raise SystemExit(f"Add the missing API keys to {keys_path}:\n{lines}")

    for model in selected:
        if args.workers:
            model = {**model, "workers": args.workers}
        # A local server needs no key, but the client insists on one.
        run_model(model, keys.get(model["provider"], "none"), chunks, args.out)
    print("[done] Compare the results with `uv run -m analysis.topic_eval.score`")


if __name__ == "__main__":
    main()

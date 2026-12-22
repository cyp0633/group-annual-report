#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Score the saved answers against the hand-made labels and write report.html.

    uv run -m analysis.topic_eval.score

The score is the difference of two rates over the labelled message pairs:
  joined  how often two messages about the same thing are put into the same conversation
  mixed   how often that happens to two messages about different things

A perfect split gets 100. Putting everything into one conversation gets 0, and so does
leaving every message on its own.

The models see which message a reply quotes, so the reply score (a reply in the same
conversation as the message it quotes, compared with unrelated messages that are equally
far apart) only shows how closely a model follows them. It does not measure the split.
"""

from __future__ import annotations

import argparse
import html
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from analysis.pipeline.io import parse_ts, write_json
from analysis.topic_eval.dataset import DEFAULT_OUT, load_dataset
from analysis.topic_eval.label import Labels, load_labels
from analysis.topic_eval.run import DEFAULT_CONFIG, load_models, load_result, result_path
from analysis.topic_eval.threads import Split, parse_split, prompt_hash

# Reply pairs with fewer unrelated pairs at the same distance have no usable chance level.
MIN_CHANCE_PAIRS = 20
# With fewer labelled pairs of either kind there is no ranking yet.
MIN_LABELLED_PAIRS = 20
BOOTSTRAP_SAMPLES = 2000

BASELINE_ONE = "(全部算一个对话)"
BASELINE_SILENCE = "(静默 8 分钟就切开)"


@dataclass
class Entry:
    """Everything measured for one model or baseline, one list item per chunk."""

    name: str
    # Both metrics are kept as four sums, see score_from_counts().
    labelled: List[np.ndarray] = field(default_factory=list)
    replies: List[np.ndarray] = field(default_factory=list)
    splits: List[Optional[Split]] = field(default_factory=list)
    statuses: List[str] = field(default_factory=list)
    results: List[Optional[Dict[str, Any]]] = field(default_factory=list)


def score_from_counts(counts: np.ndarray) -> np.ndarray:
    """(related pairs, joined ones, unrelated pairs, joined ones) -> difference of the two rates."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return counts[..., 1] / counts[..., 0] - counts[..., 3] / counts[..., 2]


def as_groups(labels: List[Optional[int]]) -> np.ndarray:
    """One group number per message. Missing and ungrouped messages are alone in theirs."""
    return np.array([label if label is not None and label >= 0 else -1 - i for i, label in enumerate(labels)])


def labelled_counts(groups: np.ndarray, chunk: Dict[str, Any], labels: Labels) -> np.ndarray:
    index_of = {str(m["seq"]): i for i, m in enumerate(chunk["messages"])}
    counts = np.zeros(4)
    for message, answers in labels.items():
        if message not in index_of:
            continue
        for other, answer in answers.items():
            if other not in index_of or answer == "unsure":
                continue
            column = 0 if answer == "same" else 2
            counts[column] += 1
            counts[column + 1] += groups[index_of[message]] == groups[index_of[other]]
    return counts


def reply_chains(n: int, replies: List[List[int]]) -> List[int]:
    """Connected components of the reply graph, as one id per message."""
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for child, quoted in replies:
        parent[find(child - 1)] = find(quoted - 1)
    return [find(i) for i in range(n)]


def reply_counts(groups: np.ndarray, replies: List[List[int]]) -> np.ndarray:
    """Replies are the related pairs; each is compared with all unrelated pairs at its distance."""
    chain = np.array(reply_chains(len(groups), replies))
    counts = np.zeros(4)
    for child, quoted in replies:
        distance = child - quoted
        unrelated = chain[distance:] != chain[:-distance]
        if unrelated.sum() < MIN_CHANCE_PAIRS:
            continue
        chance = (groups[distance:] == groups[:-distance])[unrelated].mean()
        counts += [1, groups[child - 1] == groups[quoted - 1], 1, chance]
    return counts


def silence_labels(messages: List[Dict[str, Any]], gap_seconds: int = 480) -> List[Optional[int]]:
    """Last year's hard boundary: a new segment after 8 minutes of silence."""
    labels: List[Optional[int]] = [0]
    for previous, current in zip(messages, messages[1:]):
        gap = (parse_ts(current["time"]) - parse_ts(previous["time"])).total_seconds()
        labels.append(labels[-1] + (gap >= gap_seconds))
    return labels


def load_entry(name: str, chunks: List[Dict[str, Any]], labels: Labels, out_dir: str) -> Optional[Entry]:
    """Results of one model, or None if it has none for this dataset."""
    entry = Entry(name)
    for chunk in chunks:
        n = len(chunk["messages"])
        result = load_result(result_path(out_dir, name, chunk["id"]))
        if result is not None and result["prompt_hash"] != prompt_hash(chunk):
            result = None  # from an older dataset or prompt
        split = parse_split(result["answer"], n, len(chunk.get("context", []))) if result and result["status"] == "ok" else None
        entry.results.append(result)
        entry.statuses.append(result["status"] if result else "not_run")
        entry.splits.append(split)
        # A failed chunk is scored as if no message had been grouped.
        groups = as_groups(split.labels if split else [None] * n)
        entry.labelled.append(labelled_counts(groups, chunk, labels))
        entry.replies.append(reply_counts(groups, chunk["replies"]))
    return entry if any(entry.results) else None


def keep_common_chunks(chunks: List[Dict[str, Any]], entries: List[Entry]) -> List[Dict[str, Any]]:
    """Chunks that every model was asked about; scores on different chunks are not comparable."""
    common = [c for i, c in enumerate(chunks) if all(x.statuses[i] != "not_run" for x in entries)]
    if not common:
        raise SystemExit("No chunk was run by all of these models; choose some of them with --models")
    if len(common) < len(chunks):
        print(f"[warn] Only {len(common)} of {len(chunks)} chunks were run by every model; scoring those:")
        for entry in entries:
            print(f"       {entry.name}: {len(chunks) - entry.statuses.count('not_run')} chunks")
    return common


def baseline_entries(chunks: List[Dict[str, Any]], labels: Labels) -> List[Entry]:
    entries = []
    for name, split in (
        (BASELINE_SILENCE, silence_labels),
        (BASELINE_ONE, lambda messages: [0] * len(messages)),
    ):
        entry = Entry(name)
        for chunk in chunks:
            groups = as_groups(split(chunk["messages"]))
            entry.labelled.append(labelled_counts(groups, chunk, labels))
            entry.replies.append(reply_counts(groups, chunk["replies"]))
        entries.append(entry)
    return entries


def summarize(entry: Entry, draws: np.ndarray, model: Dict[str, Any],
              dataset: Dict[str, Any]) -> Tuple[Dict[str, Any], np.ndarray]:
    """The table row, and the score in each resampled set of chunks."""
    counts = np.array(entry.labelled)
    total = counts.sum(axis=0)
    # The same draws for every model make the differences between models comparable.
    resampled = score_from_counts(counts[draws].sum(axis=1))
    low, high = np.nanpercentile(resampled, [2.5, 97.5])
    row: Dict[str, Any] = {
        "name": entry.name,
        "score": score_from_counts(total),
        "score_low": low,
        "score_high": high,
        "joined": total[1] / total[0],
        "mixed": total[3] / total[2],
        "reply_score": score_from_counts(np.sum(entry.replies, axis=0)),
    }
    if not entry.results:  # baseline
        return row, resampled

    splits = [s for s in entry.splits if s]
    n_parsed = sum(len(s.labels) for s in splits)
    row["failed"] = {s: entry.statuses.count(s) for s in sorted(set(entry.statuses)) if s != "ok"}
    if splits:
        sizes = [s.labels.count(i) for s in splits for i in range(len(s.threads))]
        row["missing"] = sum(s.labels.count(None) for s in splits) / n_parsed
        row["ungrouped"] = sum(s.labels.count(-1) for s in splits) / n_parsed
        row["duplicate_ids"] = sum(s.duplicate_ids for s in splits)
        row["invalid_ids"] = sum(s.invalid_ids for s in splits)
        row["threads_per_100"] = 100 * len(sizes) / n_parsed
        row["median_thread_size"] = statistics.median(sizes) if sizes else 0

    billed = [
        (r, len(c["messages"]))
        for r, c in zip(entry.results, dataset["chunks"])
        if r and r.get("output_tokens") is not None
    ]
    if billed:
        n_messages = sum(n for _, n in billed)
        row["input_tokens"] = sum(r["input_tokens"] for r, _ in billed)
        row["output_tokens"] = sum(r["output_tokens"] for r, _ in billed)
        row["median_seconds"] = statistics.median(r["seconds"] for r, _ in billed)
        if "price_input" in model and "price_output" in model:
            cost = (row["input_tokens"] * model["price_input"] + row["output_tokens"] * model["price_output"]) / 1e6
            row["cost"] = cost
            row["cost_full"] = cost * dataset["total_messages"] / n_messages
            row["currency"] = model.get("currency", "")
    return row, resampled


def describe_failures(row: Dict[str, Any]) -> str:
    return ", ".join(f"{status}×{count}" for status, count in row.get("failed", {}).items()) or "-"


def table_cells(row: Dict[str, Any]) -> List[str]:
    def number(key: str, spec: str) -> str:
        return format(row[key], spec) if key in row else "-"

    cost = f"{row['currency']}{row['cost_full']:.2f}" if "cost_full" in row else "-"
    return [
        row["name"],
        f"{100 * row['score']:.1f}",
        f"{100 * row['score_low']:.1f} ~ {100 * row['score_high']:.1f}",
        f"{row['joined']:.0%}",
        f"{row['mixed']:.0%}",
        "是" if row.get("tied") else "",
        f"{100 * row['reply_score']:.1f}",
        number("missing", ".1%"),
        number("threads_per_100", ".1f"),
        number("median_seconds", ".0f"),
        cost,
        describe_failures(row) if "failed" in row else "-",
    ]


TABLE_HEADERS = [
    ("模型", ""),
    ("得分", "同事同组减异事同组，满分 100。全部归为一个对话，或每条各算一个，都是 0 分"),
    ("95% 区间", "按段重抽样得到"),
    ("同事同组", "在聊同一件事的两条消息被分到同一个对话的比例，越高越好"),
    ("异事同组", "在聊不同事情的两条消息被分到同一个对话的比例，越低越好"),
    ("与第一名持平", "和得分最高的模型相比，差距在误差范围内"),
    ("回复得分", "模型看得到回复关系，这一项只说明它有多遵从回复，不代表拆分质量"),
    ("漏标", "回答里没有出现的消息"),
    ("对话数/百条", "越大切得越碎"),
    ("耗时(秒)", "每段的中位数"),
    ("全部数据费用", "按样本用量推算，未计缓存折扣"),
    ("失败的段", "失败的段按一条都没归类计分"),
]

STYLE = """
:root { color-scheme: light; }
body { font: 14px/1.5 system-ui, sans-serif; margin: 24px; color: #222; background: #fff; }
table { border-collapse: collapse; }
th, td { border: 1px solid #ddd; padding: 3px 8px; text-align: left; vertical-align: top; }
thead th { position: sticky; top: 0; background: #f4f4f4; }
.scores td:not(:first-child) { text-align: right; white-space: nowrap; }
.chat td { font-size: 13px; }
.chat .text { width: 420px; overflow-wrap: anywhere; }
.chat .thread { width: 200px; }
.time td { background: #fafafa; color: #777; }
details { margin: 12px 0; }
summary { cursor: pointer; font-weight: 600; }
"""


def render_chunk(chunk: Dict[str, Any], index: int, entries: List[Entry]) -> str:
    """One chunk with the messages as rows and the conversations of each model as columns."""
    e = html.escape
    quoted = {child: target for child, target in chunk["replies"]}
    head = "".join(f"<th>{e(x.name)}</th>" for x in entries)
    rows = [f"<thead><tr><th>编号</th><th>回复</th><th>发言人</th><th>内容</th>{head}</tr></thead>"]
    seen = [set() for _ in entries]
    minute = None
    for m in chunk["messages"]:
        if m["time"][:15] != minute:  # every ten minutes
            minute = m["time"][:15]
            rows.append(f'<tr class="time"><td colspan="{4 + len(entries)}">{m["time"][:16]}</td></tr>')
        cells = []
        for entry, shown in zip(entries, seen):
            split = entry.splits[index]
            label = split.labels[m["id"] - 1] if split else None
            if split is None:
                cells.append(f"<td>{e(entry.statuses[index])}</td>")
            elif label is None:
                cells.append("<td>漏标</td>")
            elif label < 0:
                cells.append("<td>未归类</td>")
            else:
                # The golden angle keeps neighbouring thread numbers apart in colour.
                color = f"hsl({label * 137.5 % 360:.0f} 70% 88%)"
                thread = split.threads[label]
                title = "" if label in shown else f" {e(thread['title'])}"
                shown.add(label)
                cells.append(
                    f'<td class="thread" style="background:{color}" title="{e(thread["summary"])}">'
                    f"{label + 1}{title}</td>"
                )
        reply = f"↩{quoted[m['id']]}" if m["id"] in quoted else ""
        rows.append(
            f"<tr><td>{m['id']}</td><td>{reply}</td><td>{e(m['speaker'])}</td>"
            f'<td class="text">{e(m["text"])}</td>{"".join(cells)}</tr>'
        )
    title = f"{chunk['messages'][0]['time'][:16]}，{len(chunk['messages'])} 条，{len(chunk['replies'])} 对回复"
    return f'<details><summary>{title}</summary><table class="chat">{"".join(rows)}</table></details>'


def render_report(dataset: Dict[str, Any], rows: List[Dict[str, Any]], entries: List[Entry], basis: str) -> str:
    head = "".join(f'<th title="{html.escape(tip)}">{name}</th>' for name, tip in TABLE_HEADERS)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in table_cells(row)) + "</tr>" for row in rows
    )
    chunks = "".join(render_chunk(c, i, entries) for i, c in enumerate(dataset["chunks"]))
    return (
        f'<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><title>话题拆分评测</title><style>{STYLE}</style>'
        f"<h1>话题拆分评测</h1><p>{basis}</p><p>鼠标停在表头上可以看指标说明。括号里的是不用模型的对照。</p>"
        f'<table class="scores"><thead><tr>{head}</tr></thead>{body}</table>'
        f"<h2>逐段对比</h2><p>同一列里颜色和编号相同的消息属于同一个对话，鼠标停在上面可以看摘要。"
        f"“回复”一列是模型也看得到的回复关系。</p>{chunks}</html>"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Score the topic evaluation and write report.html")
    ap.add_argument("--out", default=DEFAULT_OUT, help="Directory with dataset.json and runs/")
    ap.add_argument("--models", nargs="+", default=None, help="Only compare these models (default: all in runs/)")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Model configuration file (for prices)")
    args = ap.parse_args()

    dataset = load_dataset(args.out)
    labels = load_labels(args.out)
    configs = load_models(args.config)
    names = args.models or sorted(p.name for p in (Path(args.out) / "runs").glob("*") if p.is_dir())
    entries = [entry for name in names if (entry := load_entry(name, dataset["chunks"], labels, args.out))]
    chunks = keep_common_chunks(dataset["chunks"], entries)
    dataset["chunks"] = chunks
    entries = [entry for x in entries if (entry := load_entry(x.name, chunks, labels, args.out))]
    baselines = baseline_entries(chunks, labels)

    n_same, _, n_different, _ = np.sum(baselines[0].labelled, axis=0)
    if min(n_same, n_different) < MIN_LABELLED_PAIRS:
        raise SystemExit(
            f"Too few labels ({n_same:.0f} same, {n_different:.0f} different; at least {MIN_LABELLED_PAIRS} "
            "of each are needed). Label pairs with `uv run -m analysis.topic_eval.label`"
        )
    basis = f"按人工标注打分：{n_same:.0f} 对同一件事，{n_different:.0f} 对不同的事。"

    draws = np.random.default_rng(0).integers(len(chunks), size=(BOOTSTRAP_SAMPLES, len(chunks)))
    scored = [(entry, *summarize(entry, draws, configs.get(entry.name, {}), dataset)) for entry in entries]
    scored.sort(key=lambda x: -x[1]["score"])
    for _, row, resampled in scored[1:]:
        row["tied"] = bool(np.nanpercentile(scored[0][2] - resampled, 2.5) <= 0)

    rows = [row for _, row, _ in scored]
    rows += [summarize(entry, draws, {}, dataset)[0] for entry in baselines]
    write_json(str(Path(args.out) / "scores.json"), {"scored_by": "labels", "rows": rows})
    report_path = Path(args.out) / "report.html"
    report_path.write_text(render_report(dataset, rows, [x[0] for x in scored], basis), encoding="utf-8")

    for row in rows:
        print(
            f"{100 * row['score']:6.1f}  [{100 * row['score_low']:.1f}, {100 * row['score_high']:.1f}]"
            f"  joined {row['joined']:.0%}  mixed {row['mixed']:.0%}  failed {describe_failures(row)}  {row['name']}"
        )
    print(f"[done] {report_path}")


if __name__ == "__main__":
    main()

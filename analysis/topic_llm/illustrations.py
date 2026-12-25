#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
The illustrations of the verdicts.

    uv run -m analysis.topic_llm.illustrations --dir analysis/out_topic_llm_2026 --data analysis/out_frontend

Draws the missing ones with the model that also drew the months, saves them in illustrations/
as U13.webp and so on, and copies all of them to the built data as illustrations/<QQ>.webp. A
picture is drawn again when its scene has changed, unless you put your own in its place.

This sends the scene that `verdict` wrote for each member to the provider of the model, without
codes, names or messages. No endpoint of this model promises to keep nothing.

Drawing with a tool of your own is possible too: `prompts` puts the prompts of all members into
illustrations/prompts.md. Save every drawing next to it under the name given there (U13.svg, or
.png, .webp, .jpg), then `collect` checks them and copies them.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List

from analysis.pipeline.io import ensure_dir, write_json
from analysis.topic_eval.run import DEFAULT_CONFIG, load_keys
from analysis.topic_llm.verdict import STYLES

WIDTH, HEIGHT = 1600, 1200
MAX_MB = 4
IMAGES_URL = "https://openrouter.ai/api/v1/images"
MODEL, QUALITY = "openai/gpt-image-2.6-sunburst", "high"  # as for the pictures of the months
YUAN = 6.71  # for a dollar

KINDS = {".svg": b"", ".png": b"\x89PNG\r\n\x1a\n", ".webp": b"RIFF", ".jpg": b"\xff\xd8\xff"}  # how the files begin

RULES = """\
横幅 4:3，铺满底色，主体完整，四周留出裁切的余地。人物不露正脸，不像任何真人。
画面里提到的文字和标志照样画出来，字要写对；此外不加别的文字，也不加签名和水印。"""
SVG_RULES = f"""\
输出 SVG 时：一个完整的文件，viewBox="0 0 {WIDTH} {HEIGHT}"；不引用外部的图片、字体和样式，不用脚本；文字转成路径。"""


def picture_prompt(verdict: Dict[str, Any]) -> str:
    """The style of the drawing goes with the style of the verdict. Members are just a person."""
    scene = re.sub(r"\{\{\d+\}\}", "一个人", verdict["scene"])
    return f"画风：{STYLES[verdict['style']].art}\n画面：{scene}\n要求：{RULES}"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def drawings_of(folder: Path, code: str) -> List[Path]:
    return [p for p in (folder / f"{code}{kind}" for kind in KINDS) if p.exists()]


def draw(folder: Path, verdicts: Dict[str, Any], code: Dict[str, str], members: List[str], model: str, quality: str,
         workers: int, dry_run: bool) -> None:
    """Draws what is missing. drawn.json has the prompt and the file of every picture that came from here."""
    record = folder / "drawn.json"
    drawn: Dict[str, Dict[str, Any]] = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
    wanted = {code[q]: picture_prompt(verdicts[q]) for q in members}

    def is_done(c: str) -> bool:
        there, old = drawings_of(folder, c), drawn.get(c)
        if not there:
            return False
        ours = old and len(there) == 1 and digest(there[0].read_bytes()) == old["file"]
        return not ours or old["prompt"] == digest(wanted[c].encode())

    todo = [c for c in wanted if not is_done(c)]
    print(f"[draw] {len(todo)} of {len(wanted)} with {model}, quality {quality}" + (f": {', '.join(todo)}" if todo else ""))
    if dry_run or not todo:
        return
    key = load_keys(DEFAULT_CONFIG.with_name("keys.toml")).get("openrouter")
    if not key:
        raise SystemExit("No API key for openrouter")

    def one(c: str) -> str:
        body = {"model": model, "quality": quality, "aspect_ratio": "4:3", "output_format": "webp", "output_compression": 92, "n": 1,
                "provider": {"data_collection": "deny"}, "prompt": wanted[c]}
        request = urllib.request.Request(IMAGES_URL, json.dumps(body).encode(),
                                         {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        begin = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=400) as response:
                answer = json.load(response)
            image = answer["data"][0]
            if image.get("b64_json"):
                data = base64.b64decode(image["b64_json"])
            else:
                with urllib.request.urlopen(image["url"], timeout=60) as response:
                    data = response.read()
        except urllib.error.HTTPError as e:
            return f"HTTP {e.code} {e.read()[:300].decode(errors='replace')}"
        except Exception as e:  # the others go on; the next run draws this one
            return f"{type(e).__name__}: {e}"
        usage = answer.get("usage") or {}
        cost = usage.get("cost") or (usage.get("cost_details") or {}).get("upstream_inference_cost") or 0
        (folder / f"{c}.webp").write_bytes(data)
        with writing:  # at once, or an interrupted run would take its own pictures for yours
            drawn[c] = {"prompt": digest(wanted[c].encode()), "file": digest(data), "model": model, "quality": quality, "cost": cost}
            write_json(str(record), drawn)
        print(f"[done] {c}: {time.monotonic() - begin:.0f} s, about ¥{cost * YUAN:.2f}", flush=True)
        return ""

    writing = threading.Lock()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        failed = {c: error for c, error in zip(todo, pool.map(one, todo)) if error}
    print(f"[draw] {len(todo) - len(failed)} drawn, about ¥{sum(drawn[c]['cost'] for c in todo if c not in failed) * YUAN:.2f}")
    for c, error in failed.items():
        print(f"[fail] {c}: {error}")
    if failed:
        print("Run the same command again to draw these")


def prompts(folder: Path, verdicts: Dict[str, Any], code: Dict[str, str], names: Dict[str, str], members: List[str]) -> None:
    parts = [f"# 判词插画，共 {len(members)} 张\n\n每张按标题里的名字存到这个目录，SVG、PNG、WebP、JPG 都可以，"
             "不用一次画完。代码框里是完整的 prompt，可以单独复制；画成位图时，最后一行可以不要。\n"]
    for style in STYLES:
        of_style = [q for q in members if verdicts[q]["style"] == style]
        if of_style:
            parts.append(f"## {style}，{len(of_style)} 张\n")
        for qq in of_style:
            done = "，已有" if drawings_of(folder, code[qq]) else ""
            parts.append(f"### {code[qq]}（{names[qq]}{done}）\n\n```text\n{picture_prompt(verdicts[qq])}\n{SVG_RULES}\n```\n")
    path = folder / "prompts.md"
    path.write_text("\n".join(parts), encoding="utf-8")
    print(f"[done] {len(members)} prompts -> {path}")


def drawing_problems(path: Path) -> List[str]:
    """Why a drawing cannot be used. Browsers run nothing inside an <img>, but it has to work on its own."""
    data = path.read_bytes()
    if len(data) > MAX_MB * 1024 * 1024:
        return [f"{len(data) / 1024 / 1024:.1f} MB, more than {MAX_MB} MB"]
    if path.suffix != ".svg":
        good = data.startswith(KINDS[path.suffix]) and (path.suffix != ".webp" or data[8:12] == b"WEBP")
        return [] if good else [f"is not really a {path.suffix[1:]} file"]
    if re.search(rb"<!(DOCTYPE|ENTITY)[^>]*\[|<!ENTITY", data):
        return ["declares entities"]
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        return [f"not well-formed: {e}"]
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        return ["not an SVG with its namespace"]
    out = set()
    for element in root.iter():
        tag = str(element.tag).split("}")[-1]
        if tag in ("script", "foreignObject"):
            out.add(f"contains <{tag}>")
        for key, value in element.attrib.items():
            key = key.split("}")[-1]
            if key.lower().startswith("on"):
                out.add(f"contains {key}")
            if key in ("href", "src") and not value.startswith(("#", "data:image/")):
                out.add(f"refers to {value[:60]}")
        if re.search(r"@import|url\(\s*['\"]?(?!#|data:)[^)\s]", " ".join([element.text or "" if tag == "style" else "", *element.attrib.values()])):
            out.add("loads something from outside")
    box = [float(x) for x in re.findall(r"-?[\d.]+", root.get("viewBox", ""))]
    if len(box) != 4 or box[2] <= 0 or box[3] <= 0:
        out.add("has no viewBox")
    return sorted(out)


def collect(folder: Path, target: Path, verdicts: Dict[str, Any], code: Dict[str, str]) -> None:
    ensure_dir(str(target))
    qq_of = {c: q for q, c in code.items()}
    copied, wrong = 0, 0
    files = sorted(p for p in folder.iterdir() if p.suffix in KINDS)
    twice = {stem for stem, n in Counter(p.stem for p in files).items() if n > 1}
    for path in files:
        qq = qq_of.get(path.stem)
        found = (["no member has this code; the name should be like U13.svg"] if not qq
                 else ["this member has several drawings; keep one"] if path.stem in twice else drawing_problems(path))
        if found:
            wrong += 1
            print(f"[skip] {path.name}: {'; '.join(found)}")
            continue
        for old in target.glob(f"{qq}.*"):
            old.unlink()
        shutil.copyfile(path, target / f"{qq}{path.suffix}")
        copied += 1
    drawn = {p.stem for p in target.iterdir()}
    missing = [code[q] for q in verdicts if q in code and q not in drawn]
    print(f"[done] {copied} drawings -> {target}" + (f", {wrong} skipped" if wrong else "")
          + (f"; still missing: {', '.join(sorted(missing, key=lambda c: int(c[1:])))}" if missing else ""))


def main() -> None:
    ap = argparse.ArgumentParser(description="Draw the illustrations of the verdicts and copy them to the built data")
    ap.add_argument("command", nargs="?", choices=["draw", "prompts", "collect"], default="draw",
                    help="draw: draw what is missing, then collect. prompts, collect: for drawing with a tool of your own")
    ap.add_argument("--dir", type=Path, required=True, help="Directory with speakers.json; the drawings go to illustrations/ in it")
    ap.add_argument("--data", type=Path, required=True, help="Directory with the built data, after verdict")
    ap.add_argument("--select", nargs="+", type=int, metavar="QQ", help="Only draw for these members")
    ap.add_argument("--model", default=MODEL, help="Image model on OpenRouter")
    ap.add_argument("--quality", default=QUALITY, choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--workers", type=int, default=7, help="Parallel requests")
    ap.add_argument("--dry-run", action="store_true", help="Say what would be drawn and send nothing")
    args = ap.parse_args()

    members = json.loads((args.dir / "speakers.json").read_text(encoding="utf-8"))
    code = {str(who["qq"]): c for c, who in members.items()}
    names = {str(who["qq"]): who["nickname"] for who in members.values()}
    path = args.data / "user_annual_summaries.json"
    if not path.exists():
        raise SystemExit(f"No {path}; run analysis.topic_llm.verdict first")
    verdicts = json.loads(path.read_text(encoding="utf-8"))
    folder = args.dir / "illustrations"
    ensure_dir(str(folder))
    chosen = sorted((q for q, v in verdicts.items() if q in code and v.get("style") in STYLES and v.get("scene")
                     and (not args.select or int(q) in args.select)), key=lambda q: int(code[q][1:]))
    if args.command != "collect" and not chosen:
        raise SystemExit("No verdicts for these members; run analysis.topic_llm.verdict first")
    if args.command == "prompts":
        prompts(folder, verdicts, code, names, chosen)
        return
    if args.command == "draw":
        draw(folder, verdicts, code, chosen, args.model, args.quality, args.workers, args.dry_run)
        if args.dry_run:
            return
    collect(folder, args.data / "illustrations", verdicts, code)


if __name__ == "__main__":
    main()

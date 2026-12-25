#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
The data of the site, for members only, and the personal reports, each for its owner.

A member enters their QQ number and gets their link at <QQ>@qq.com. The link never changes and
works any number of times; whoever has it can read the site and that member's report. Needs Python 3.12 and nothing
else; see README.md for deployment.

    python3 app.py               serve, with config.toml
    python3 app.py --dev         serve on this machine only, and let members in without any mail
    python3 app.py link <QQ>     print the link of a member, for those without QQ mail
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import ssl
import sys
import threading
import time
import tomllib
from email.message import EmailMessage
from email.utils import formataddr
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

HERE = Path(__file__).resolve().parent
MINUTE, HOUR, DAY = 60, 3600, 86400

RESEND_AFTER = MINUTE
MAILS_PER_QQ = ((RESEND_AFTER, 1), (HOUR, 5), (DAY, 10))
MAILS_PER_IP = ((HOUR, 20),)
MAX_BODY = 2048
SITE_FILE = re.compile(r"/api/data/((?:months/)?[A-Za-z0-9_-]+\.[a-z]+)")
PICTURES = {".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg"}


class Refused(Exception):
    """A request that gets an error for an answer."""

    def __init__(self, status: int, message: str, **extra: Any):
        super().__init__(message)
        self.status, self.body = status, {"error": message, **extra}


class Reports:
    """The report files, and the key that opens each of them."""

    def __init__(self, directory: Path, secret: bytes, resets: Optional[Dict[str, int]] = None) -> None:
        self.directory, self.secret, self.resets = directory, secret, resets or {}

    def path(self, qq: str) -> Optional[Path]:
        path = self.directory / f"{qq}.json"
        return path if re.fullmatch(r"[1-9][0-9]{4,11}", qq) and path.is_file() else None

    def key(self, qq: str) -> str:
        # Without the secret, anybody could work out the link of any QQ number.
        code = hmac.digest(self.secret, f"{qq}:{self.resets.get(qq, 0)}".encode(), hashlib.sha256)
        return base64.urlsafe_b64encode(code[:18]).decode()

    def open(self, key: str) -> Optional[Path]:
        found = [p for p in self.directory.glob("*.json") if hmac.compare_digest(self.key(p.stem).encode(), key.encode())]
        return self.path(found[0].stem) if found else None


class MailLimits:
    """Keeps strangers from flooding a mailbox. Forgotten at a restart, which does no harm."""

    def __init__(self) -> None:
        self.sent: List[tuple[float, str, str]] = []
        self.lock = threading.Lock()

    def take(self, qq: str, ip: str) -> tuple[float, str, str]:
        now = time.time()
        with self.lock:
            self.sent = [m for m in self.sent if m[0] > now - DAY]
            wait = 0.0
            for field, value, limits in ((1, qq, MAILS_PER_QQ), (2, ip, MAILS_PER_IP)):
                for span, most in limits:
                    times = [m[0] for m in self.sent if m[field] == value and m[0] > now - span]
                    if len(times) >= most:
                        wait = max(wait, times[-most] + span - now)
            if wait > 0:
                raise Refused(429, "发送太频繁了，请稍后再试。", wait=int(wait) + 1)
            self.sent.append((now, qq, ip))
            return self.sent[-1]

    def give_back(self, mail: tuple[float, str, str]) -> None:
        with self.lock:
            if mail in self.sent:
                self.sent.remove(mail)


def load_secret(path: Path) -> bytes:
    """The secret behind all links, made up at the first start."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="ascii", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    secret = path.read_text(encoding="ascii").strip()
    if len(secret) < 32:
        raise SystemExit(f"{path} is damaged; put the old one back, or delete it to give everybody a new link")
    return secret.encode()


def mailer(config: Dict[str, Any]) -> Callable[[str, str], None]:
    """A function that mails a link through the SMTP account in the config."""
    host, port, user = config["host"], int(config.get("port", 465)), config["user"]

    def send(qq: str, link: str) -> None:
        message = EmailMessage()
        message["Subject"] = "打开群聊年度报告"
        message["From"] = formataddr((config.get("name", "群聊年度报告"), config.get("from", user)))
        message["To"] = f"{qq}@qq.com"
        about = "这是你的专属链接，一直有效，可以反复打开。拿到它的人能看到群里的聊天和你的个人报告，不要转发。"
        ignore = "如果不是你本人在操作，忽略这封邮件就好。"
        message.set_content(f"点开下面的链接，就能看群聊的年度报告，里面也有你自己的一份：\n\n{link}\n\n{about}\n{ignore}\n")
        message.add_alternative(
            f'<p>点开下面的链接，就能看群聊的年度报告，里面也有你自己的一份：</p><p><a href="{link}">打开年度报告</a></p>'
            f'<p>打不开的话，把这个地址复制到浏览器里：<br>{link}</p><p>{about}<br>{ignore}</p>', subtype="html")
        context = ssl.create_default_context()
        if port == 465:
            smtp = smtplib.SMTP_SSL(host, port, timeout=15, context=context)
        else:
            smtp = smtplib.SMTP(host, port, timeout=15)
        with smtp:
            if port != 465:
                smtp.starttls(context=context)
            smtp.login(user, config["password"])
            smtp.send_message(message)

    return send


def make_handler(reports: Reports, site: str, send: Optional[Callable[[str, str], None]]):
    """`send` mails a link. Without it (--dev) the link is the answer to whoever asks."""
    limits = MailLimits()

    class Handler(BaseHTTPRequestHandler):
        timeout = 20
        server_version, sys_version = "report", ""

        def do_GET(self) -> None:
            self.answer({"/api/report": self.report, "/api/illustration": self.illustration})

        def do_POST(self) -> None:
            self.answer({"/api/link": self.link})

        def answer(self, routes: Dict[str, Any]) -> None:
            try:
                path = self.path.split("?")[0]
                route = routes.get(path)
                if self.command == "GET" and (file := SITE_FILE.fullmatch(path)):
                    route = lambda: self.site_file(file[1])  # noqa: E731
                if not route:
                    raise Refused(404, "没有这个接口。")
                status, body = 200, route()
            except Refused as err:
                status, body = err.status, err.body
            kind = "application/json; charset=utf-8"
            version = None
            if isinstance(body, Path):
                about = body.stat()
                version = f"{about.st_mtime_ns:x}-{about.st_size:x}"
                # Caddy may have added to the tag when it compressed the answer.
                if version in self.headers.get("If-None-Match", ""):
                    self.send_response(304)
                    self.caching(version)
                    self.end_headers()
                    return
                data = body.read_bytes()
                kind = PICTURES.get(body.suffix, kind)
            else:
                data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.caching(version)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def caching(self, version: Optional[str]) -> None:
            # A browser may keep a file, but has to show the key again before each use.
            self.send_header("Cache-Control", "private, no-cache" if version else "no-store")
            self.send_header("Vary", "Authorization")
            if version:
                self.send_header("ETag", f'"{version}"')

        def asked_qq(self) -> str:
            # Other sites cannot send this content type without asking first, and nothing here says yes.
            if self.headers.get_content_type() != "application/json":
                raise Refused(415, "请求格式不对。")
            try:
                length = int(self.headers.get("Content-Length", ""))
                if not 0 <= length <= MAX_BODY:
                    raise ValueError
                return json.loads(self.rfile.read(length))["qq"].strip()
            except (ValueError, KeyError, TypeError, AttributeError):
                raise Refused(400, "请求格式不对。") from None

        def client_ip(self) -> str:
            # The proxy on this machine adds the address it saw at the end; earlier ones may be made up.
            peer = self.client_address[0]
            forwarded = self.headers.get("X-Forwarded-For", "")
            return forwarded.split(",")[-1].strip() if forwarded and peer in ("127.0.0.1", "::1") else peer

        def link(self) -> Any:
            qq = self.asked_qq()
            if not reports.path(qq):
                raise Refused(404, "名单上没有这个QQ号。只收录这一年有发言的成员。")
            address = f"/?key={reports.key(qq)}"
            if send is None:
                # Caddy sets this header, the dev server does not: --dev must never answer the internet.
                if self.headers.get("X-Forwarded-For"):
                    raise Refused(403, "服务是用 --dev 启动的，只能在本机用。")
                return {"link": address}
            mail = limits.take(qq, self.client_ip())
            try:
                send(qq, site + address)
            except (smtplib.SMTPException, OSError) as err:
                print(f"[mail] to {qq}: {err!r}", file=sys.stderr, flush=True)
                if isinstance(err, smtplib.SMTPRecipientsRefused):
                    # Still counts as a mail: asking again would not help.
                    raise Refused(502, "这个QQ邮箱收不了信，可能还没有开通。") from err
                limits.give_back(mail)
                raise Refused(502, "邮件没有发出去，请稍后再试。") from err
            return {"wait": RESEND_AFTER}

        def report(self) -> Path:
            # Whose report it is comes from the key alone; the request has no other say in it.
            scheme, _, key = self.headers.get("Authorization", "").partition(" ")
            path = reports.open(key.strip()) if scheme == "Bearer" else None
            if not path:
                raise Refused(401, "这个链接不对，或者已经换过了。重新获取一个就好。")
            return path

        def illustration(self) -> Path:
            report = self.report()
            for suffix in PICTURES:
                if (path := report.with_suffix(suffix)).is_file():
                    return path
            raise Refused(404, "这份报告没有插画。")

        def site_file(self, name: str) -> Path:
            # The same for every member, but for members only.
            path = self.report().parent.with_name("site") / name
            if not path.is_file():
                raise Refused(404, "没有这份数据。")
            return path

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="The site's data and the personal reports, for members with a link")
    ap.add_argument("--config", type=Path, default=HERE / "config.toml")
    ap.add_argument("--dev", action="store_true", help="On this machine only: let members in without any mail; no config needed")
    commands = ap.add_subparsers(dest="command")
    commands.add_parser("link", help="Print the link of a member").add_argument("qq")
    args = ap.parse_args()

    if args.config.exists():
        config = tomllib.loads(args.config.read_text(encoding="utf-8"))
    elif args.dev:
        config = {}
    else:
        raise SystemExit(f"{args.config} not found; copy config.example.toml and fill it in")
    site = "http://localhost:5173" if args.dev else config["site"].rstrip("/")
    reports = Reports(HERE / config.get("reports", "data/reports"), load_secret(HERE / "data/secret"), config.get("resets"))

    if args.command == "link":
        if not reports.path(args.qq):
            raise SystemExit(f"No report for {args.qq}")
        print(f"{site}/?key={reports.key(args.qq)}")
        return

    port = int(config.get("port", 8787))
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(reports, site, None if args.dev else mailer(config["mail"])))
    server.daemon_threads = True
    print(f"Serving on http://127.0.0.1:{port}" + (" (dev: no mail, members get in right away)" if args.dev else ""), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

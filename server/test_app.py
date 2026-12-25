"""python3 -m unittest discover server"""

import http.client
import json
import smtplib
import sys
import tempfile
import threading
import time
import tomllib
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import app  # noqa: E402

ANN, BOB = "10000001", "10000002"
SITE = "https://report.example.com"


class ReportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "reports").mkdir()
        for qq in (ANN, BOB):
            (self.root / "reports" / f"{qq}.json").write_text(json.dumps({"qq": qq}))
        (self.root / "secret.json").write_text("{}")
        self.reports = app.Reports(self.root / "reports", app.load_secret(self.root / "secret"))
        self.send = mock.Mock()
        self.port = self.serve(self.send)

    def serve(self, send):
        handler = app.make_handler(self.reports, SITE, send)
        handler.log_message = lambda *a: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def call(self, method, path, body=None, port=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=5)
        headers = {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}}
        conn.request(method, path, json.dumps(body) if body is not None else None, headers)
        res = conn.getresponse()
        data = json.loads(res.read())
        conn.close()
        return res.status, data

    def ask(self, qq=ANN, **headers):
        return self.call("POST", "/api/link", {"qq": qq}, **headers)

    def report(self, key, path="/api/report"):
        return self.call("GET", path, Authorization=f"Bearer {key}")

    def test_mailed_link_opens_own_report_again_and_again(self):
        self.assertEqual(self.ask(), (200, {"wait": app.RESEND_AFTER}))  # and no link in the answer
        qq, link = self.send.call_args[0]
        self.assertEqual(qq, ANN)
        address, key = link.split("?key=")
        self.assertEqual(address, f"{SITE}/")
        for path in ("/api/report", "/api/report", f"/api/report?qq={BOB}"):
            self.assertEqual(self.report(key, path), (200, {"qq": ANN}))

    def test_one_link_per_member(self):
        self.assertEqual(self.reports.key(ANN), self.reports.key(ANN))
        self.assertNotEqual(self.reports.key(ANN), self.reports.key(BOB))

    def test_site_data_is_for_members(self):
        (self.root / "site" / "months").mkdir(parents=True)
        (self.root / "site" / "topics.json").write_text(json.dumps({"days": {}}))
        (self.root / "site" / "months" / "2026-01.webp").write_bytes(b"picture")
        path = "/api/data/topics.json"
        for refused in (self.call("GET", path), self.report("wrong", path), self.report("", "/api/data/months/2026-01.webp"),
                        self.report("wrong", "/api/data/missing.json")):
            self.assertEqual(refused[0], 401)
        for qq in (ANN, BOB):
            self.assertEqual(self.report(self.reports.key(qq), path), (200, {"days": {}}))
        self.assertEqual(self.report(self.reports.key(ANN), "/api/data/missing.json")[0], 404)

    def test_site_data_stays_inside_its_directory(self):
        (self.root / "site").mkdir()
        for name in ("../secret.json", "../secret", f"../reports/{BOB}.json", f"..%2Freports%2F{BOB}.json", "months/../../secret.json", "", "months/"):
            self.assertEqual(self.report(self.reports.key(ANN), f"/api/data/{name}")[0], 404, name)

    def test_kept_files_still_need_the_key(self):
        (self.root / "site").mkdir()
        file = self.root / "site" / "topics.json"
        file.write_text("{}")

        def get(key, **headers):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            self.addCleanup(conn.close)
            conn.request("GET", "/api/data/topics.json", headers={"Authorization": f"Bearer {key}", **headers})
            res = conn.getresponse()
            return res.status, res.getheader("ETag"), res.read()

        key = self.reports.key(ANN)
        status, tag, _ = get(key)
        self.assertEqual(status, 200)
        self.assertEqual(get(key, **{"If-None-Match": tag}), (304, tag, b""))
        self.assertEqual(get(key, **{"If-None-Match": f'W/{tag[:-1]}-gzip"'})[0], 304)
        self.assertEqual(get("wrong", **{"If-None-Match": tag})[0], 401)
        file.write_text('{"new": 1}')
        self.assertEqual(get(key, **{"If-None-Match": tag})[0], 200)

    def test_illustration_belongs_to_the_report(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        for suffix, kind in ((".webp", "image/webp"), (".svg", "image/svg+xml")):
            picture = self.root / "reports" / f"{ANN}{suffix}"
            picture.write_bytes(b"picture")
            conn.request("GET", "/api/illustration", headers={"Authorization": f"Bearer {self.reports.key(ANN)}"})
            res = conn.getresponse()
            self.assertEqual((res.status, res.getheader("Content-Type"), res.read()), (200, kind, b"picture"))
            picture.unlink()
        self.assertEqual(self.report(self.reports.key(BOB), "/api/illustration")[0], 404)
        self.assertEqual(self.report("wrong", "/api/illustration")[0], 401)

    def test_wrong_keys(self):
        self.assertEqual(self.call("GET", "/api/report")[0], 401)
        for key in ("", ANN, "x", "é", self.reports.key(ANN)[:-1], self.reports.key("10000003")):
            self.assertEqual(self.report(key)[0], 401, key)
        self.assertEqual(self.call("GET", f"/api/report/{BOB}")[0], 404)

    def test_secret_stays_and_matters(self):
        path = self.root / "secret"
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(app.load_secret(path), self.reports.secret)
        other = app.Reports(self.reports.directory, app.load_secret(self.root / "other"))
        self.assertNotEqual(other.key(ANN), self.reports.key(ANN))
        (self.root / "empty").touch()
        with self.assertRaises(SystemExit):
            app.load_secret(self.root / "empty")

    def test_reset_changes_one_link(self):
        old_ann, old_bob = self.reports.key(ANN), self.reports.key(BOB)
        self.reports.resets = tomllib.loads(f"[resets]\n{ANN} = 1")["resets"]
        self.assertEqual(self.report(old_ann)[0], 401)
        self.assertEqual(self.report(self.reports.key(ANN))[0], 200)
        self.assertEqual(self.report(old_bob)[0], 200)

    def test_only_listed_members_get_mail(self):
        for qq in ("99999999", "../secret", "", "10000001\n@x.com", "１００００００１"):
            self.assertEqual(self.ask(qq)[0], 404, qq)
        self.send.assert_not_called()

    def test_mail_limits(self):
        base = time.time()
        with mock.patch.object(app.time, "time") as clock:
            def at(seconds):
                clock.return_value = base + seconds
                return self.ask()
            self.assertEqual(at(0)[0], 200)
            self.assertEqual(at(1), (429, {"error": mock.ANY, "wait": 60}))
            self.assertEqual([at(i * 61)[0] for i in range(1, 6)], [200] * 4 + [429])
            self.assertEqual(at(app.HOUR + 1)[0], 200)

    def test_address_limit_ignores_made_up_addresses(self):
        with mock.patch.object(app, "MAILS_PER_IP", ((app.HOUR, 1),)):
            self.assertEqual(self.ask(ANN, X_Forwarded_For="1.1.1.1, 9.9.9.9")[0], 200)
            self.assertEqual(self.ask(BOB, X_Forwarded_For="2.2.2.2, 9.9.9.9")[0], 429)
            self.assertEqual(self.ask(BOB, X_Forwarded_For="8.8.8.8")[0], 200)

    def test_failed_mail(self):
        with mock.patch.object(app.sys, "stderr"):
            self.send.side_effect = OSError("down")
            self.assertEqual(self.ask()[0], 502)
            self.send.side_effect = smtplib.SMTPRecipientsRefused({})
            self.assertEqual(self.ask()[0], 502)  # the first failure did not count
            self.assertEqual(self.ask()[0], 429)  # the refused address did

    def test_mail(self):
        config = {"host": "smtp.example.com", "user": "me@example.com", "password": "pw", "name": "年报"}
        with mock.patch.object(app.smtplib, "SMTP_SSL") as smtp:
            app.mailer(config)(ANN, f"{SITE}/?key=k3y")
        smtp.return_value.login.assert_called_once_with("me@example.com", "pw")
        message = smtp.return_value.send_message.call_args[0][0]
        self.assertEqual(message["To"], f"{ANN}@qq.com")
        for kind in ("plain", "html"):
            self.assertIn(f"{SITE}/?key=k3y", message.get_body((kind,)).get_content())
        self.assertTrue(message.as_bytes())

    def test_dev_answers_with_the_link_but_not_through_a_proxy(self):
        port = self.serve(None)
        self.assertEqual(self.ask(port=port), (200, {"link": f"/?key={self.reports.key(ANN)}"}))
        self.assertEqual(self.ask(port=port, X_Forwarded_For="9.9.9.9")[0], 403)
        self.assertEqual(self.ask("99999999", port=port)[0], 404)

    def test_bad_requests(self):
        self.assertEqual(self.call("POST", "/api/link", {"qq": ANN}, Content_Type="text/plain")[0], 415)
        for body in ([], {}, {"qq": 10000001}, {"qq": "1" * 3000}):
            self.assertEqual(self.call("POST", "/api/link", body)[0], 400)


if __name__ == "__main__":
    unittest.main()

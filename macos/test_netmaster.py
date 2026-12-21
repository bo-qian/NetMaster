"""离线测试。所有网络请求仅发往本机模拟门户。"""
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import capture_payload as setup
import netmaster_daemon as nm
import netmaster_tui as tui


class Portal(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(302 if self.path == "/" and self.server.portal else self.server.status)
        self.send_header("Location", self.server.location)
        self.end_headers()

    def do_POST(self):
        self.server.posts.append((self.path, self.headers["User-Agent"],
                                  self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.server.reply)
        if self.server.restore:
            self.server.status = 204


class NetworkTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        server = self.server = HTTPServer(("127.0.0.1", 0), Portal)
        server.status, server.posts, server.restore, server.portal = 302, [], True, False
        server.reply = b'{"result":"success"}'
        address = "127.0.0.1:%d" % server.server_port
        server.location = "http://" + address + "/eportal/index.jsp"
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for target, kwargs in [
            (nm, dict(ROOT=root, CONFIG=root / "config.json", PORTAL_HOST=address,
                      PROBE=address, LOG=root / "netmaster.log")),
            (setup, dict(ROOT=root, CONFIG=root / "config.json")),
            (nm.time, dict(sleep=lambda _: None)),
        ]:
            change = patch.multiple(target, **kwargs)
            change.start()
            self.addCleanup(change.stop)
        self.cfg = {"login_payload": "userId=testuser&password=fake%2B", "headers": {"User-Agent": "Fixture"}}
        setup.save(self.cfg)

    def test_reconnect_once(self):
        self.assertTrue(nm.check()[0])
        self.assertEqual(nm.network(), nm.ONLINE)
        self.assertEqual(self.server.posts, [("/eportal/InterFace.do?method=login", "Fixture",
                                              self.cfg["login_payload"].encode())])

    def test_online_does_not_verify(self):
        self.server.status = 204
        self.assertFalse(nm.check(test=True)[0])
        self.assertTrue(nm.check()[0])
        self.assertFalse(self.server.posts)

    def test_unrelated_redirect(self):
        self.server.location = "http://10.10.9.9.example.org/"
        self.assertFalse(nm.check()[0])
        self.assertFalse(self.server.posts)

    def test_direct_portal_fallback(self):
        self.server.status = 503
        self.server.portal = True
        self.assertTrue(nm.check()[0])
        self.assertEqual(len(self.server.posts), 1)

    def test_unknown_network(self):
        self.server.status = 503
        self.assertFalse(nm.check()[0])
        self.assertFalse(self.server.posts)

    def test_failed_recovery(self):
        self.server.restore = False
        self.assertFalse(nm.check()[0])

    def test_invalid_response(self):
        self.server.reply = b"<html>error</html>"
        self.assertFalse(nm.check()[0])

    def test_login_declined(self):
        self.server.reply = b'{"result":"fail","message":"sensitive"}'
        ok, message = nm.check(test=True)
        self.assertFalse(ok)
        self.assertNotIn("sensitive", message)

    def test_import_atomic_and_masked(self):
        self.assertEqual(nm.CONFIG.stat().st_mode & 0o777, 0o600)
        self.assertEqual(tui.account(), "te****er")
        for value in (0, False, -1, "20"):
            with self.assertRaises(ValueError):
                setup.save(dict(self.cfg, check_interval=value))
        self.assertEqual(nm.read_config()["check_interval"], 20)

    def test_no_concurrent_login(self):
        with nm.exclusive(), self.assertRaises(ValueError):
            nm.check()
        self.assertFalse(self.server.posts)

    def test_firefox_mode(self):
        setup.save({"mode": "firefox"})
        with patch.object(setup, "browser_login", return_value=(True, "已联网")) as login:
            self.assertTrue(nm.check()[0])
            login.assert_called_once()
        self.assertFalse(self.server.posts)

    def test_log_retention(self):
        nm.LOG.write_text("[2000-01-01 00:00:00] 旧\n[2999-01-01 00:00:00] 新\n")
        nm.prune_logs(7)
        self.assertNotIn("旧", nm.LOG.read_text())
        self.assertIn("新", nm.LOG.read_text())


if __name__ == "__main__":
    unittest.main()

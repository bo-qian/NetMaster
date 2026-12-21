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
                      PROBE=address, APPLE_PROBE="http://" + address + "/apple", LOG=root / "netmaster.log")),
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

    def test_safari_once_per_outage(self):
        setup.save({"mode": "safari"})
        session = nm.SafariSession()
        with patch.object(nm.subprocess, "run") as launch:
            self.assertFalse(nm.check(session=session)[0])
            self.assertFalse(nm.check(session=session)[0])
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0], ["/usr/bin/open", "-b", "com.apple.Safari", nm.PORTAL])
            self.server.status = 204
            self.assertTrue(nm.check(session=session)[0])
            self.server.status = 302
            self.assertFalse(nm.check(session=session)[0])
            self.assertEqual(launch.call_count, 2)
        self.assertFalse(self.server.posts)

    def test_safari_config(self):
        with patch.object(setup, "network", side_effect=[nm.AUTH, nm.ONLINE]), \
                patch.object(setup, "open_safari") as launch, \
                patch("builtins.input", side_effect=["1", "", "y"]), patch("builtins.print"):
            setup.configure()
        launch.assert_called_once()
        self.assertEqual(nm.read_config(), {"mode": "safari", "check_interval": 20, "max_log_days": 7})
        self.assertIn("Safari", tui.account())

    def test_safari_failure_preserves_import(self):
        before = nm.CONFIG.read_bytes()
        with patch.object(setup, "network", side_effect=[nm.AUTH, nm.UNKNOWN]), \
                patch.object(setup, "open_safari"), patch("builtins.input", return_value=""), \
                self.assertRaises(ValueError):
            setup.configure_safari()
        self.assertEqual(nm.CONFIG.read_bytes(), before)

    def test_safari_online_no_logout(self):
        self.server.status = 204
        with patch.object(setup, "open_safari") as launch, patch("builtins.print"):
            self.assertEqual(setup.configure_safari()["mode"], "safari")
        launch.assert_not_called()

    def test_legacy_browser_mode(self):
        setup.save({"mode": "firefox", "check_interval": 30})
        self.assertEqual(nm.read_config()["mode"], "safari")
        self.assertEqual(nm.read_config()["check_interval"], 30)

    def test_safari_test_login_rechecks_network(self):
        setup.save({"mode": "safari"})
        with patch.object(nm, "network", side_effect=[nm.AUTH, nm.ONLINE]), \
                patch.object(nm, "open_safari"), patch.object(nm.sys.stdin, "isatty", return_value=True), \
                patch("builtins.input", return_value=""):
            self.assertTrue(nm.check(test=True)[0])

    def test_log_retention(self):
        nm.LOG.write_text("[2000-01-01 00:00:00] 旧\n[2999-01-01 00:00:00] 新\n")
        nm.prune_logs(7)
        self.assertNotIn("旧", nm.LOG.read_text())
        self.assertIn("新", nm.LOG.read_text())

    def test_apple_probe_when_primary_fails(self):
        with patch.object(nm, "fetch", side_effect=[OSError(), (200, "", "<BODY>Success</BODY>")]):
            self.assertEqual(nm.network(), nm.ONLINE)

    def test_portal_intermediate_and_javascript(self):
        base = "http://" + nm.PORTAL_HOST
        query = "wlanuserip=192.0.2.8&wlanacname=campus"
        replies = [OSError(), (503, "", ""), (302, "/eportal/redirectortosuccess.jsp", ""),
                   (200, "", "top.location.href='" + base + "/eportal/index.jsp?" + query + "';")]
        with patch.object(nm, "fetch", side_effect=replies):
            self.assertEqual(nm.detect(("en5", "192.0.2.8")), (nm.AUTH, query))

    def test_online_portal_without_internet_is_not_login(self):
        replies = [OSError(), OSError(), (302, "/eportal/redirectortosuccess.jsp", ""),
                   (302, "/eportal/./success.jsp?userIndex=dummy", "")]
        with patch.object(nm, "fetch", side_effect=replies):
            self.assertEqual(nm.network(), nm.PORTAL_ONLY)
        self.assertFalse(self.server.posts)

    def bind_script(self):
        cfg = dict(mode="shunet", interface="en5", router="192.0.2.1", subnet="192.0.2.0/24")
        setup.save(cfg)
        origin = nm.ROOT / "demo.py"
        origin.write_text("def login_shunet_auto():\n"
                          "    USERNAME='fictional'\n"
                          "    PASSWORD='sample&+word'\n"
                          "    QUERY_STRING='stale'\n"
                          "    POST_URL='http://10.10.9.9/eportal/InterFace.do?method=login'\n"
                          "raise RuntimeError('must never execute')\n")
        origin.chmod(0o600)
        item = patch.object(nm, "LOGIN_FILE", origin)
        item.start()
        self.addCleanup(item.stop)
        return ("en5", "192.0.2.8")

    def test_automatic_uses_current_query_without_storing_credentials(self):
        link = self.bind_script()
        q = "wlanuserip=192.0.2.8&wlanacname=campus&url=http%3A%2F%2Fexample.org%2F"
        with patch.object(nm, "interface_link", return_value=link), \
                patch.object(nm, "detect", side_effect=[(nm.AUTH, q), (nm.ONLINE, "")]), \
                patch.object(nm, "connection", side_effect=lambda h, t, l: nm.http.client.HTTPConnection(h,timeout=t)):
            self.assertTrue(nm.check(session=nm.SafariSession())[0])
        post = nm.parse_qs(self.server.posts[0][2].decode())
        self.assertEqual(post['queryString'], [q])
        self.assertEqual(post['password'], ['sample&+word'])
        self.assertNotIn('fictional', nm.CONFIG.read_text())
        self.assertNotIn('sample', nm.CONFIG.read_text())
        self.assertIn('自动登录', tui.account())

    def test_panel_shows_guard_line_without_login(self):
        link = self.bind_script()
        with patch.object(tui, "interface_link", return_value=link) as get_link, \
                patch.object(tui, "detect", return_value=(nm.AUTH, "dummy")) as detect:
            self.assertEqual(tui.connection_status(), nm.AUTH)
            detect.assert_called_once_with(link)
            get_link.return_value = None
            self.assertIn("未接入", tui.connection_status())
            self.assertEqual(detect.call_count, 1)
        self.assertFalse(self.server.posts)

    def test_linux_import_rejects_local_binding(self):
        self.bind_script()
        with patch("builtins.input", side_effect=["2", str(nm.CONFIG)]):
            with self.assertRaisesRegex(ValueError, "Linux"):
                setup.configure()
        self.assertEqual(nm.read_config()["mode"], "shunet")

    def test_no_login_on_unbound_network(self):
        self.bind_script()
        with patch.object(nm, "interface_link", return_value=None), patch.object(nm, "local_login") as read:
            self.assertFalse(nm.check()[0])
            read.assert_not_called()
        self.assertFalse(self.server.posts)

    def test_no_login_on_foreign_gateway_or_invalid_dhcp(self):
        self.bind_script()
        for val in ("192.0.2.254", "invalid"):
            with patch.object(nm.subprocess, "check_output", side_effect=["192.0.2.8", val]):
                self.assertIsNone(nm.interface_link(nm.read_config()))

    def test_stale_portal_params_never_load_password(self):
        link = self.bind_script()
        with patch.object(nm, "local_login") as read:
            for params in ("", "wlanuserip=192.0.2.9&nasip=example", "wlanuserip=192.0.2.8"):
                with self.assertRaises(ValueError):
                    nm.local_config(params, link)
            read.assert_not_called()

    def test_bad_source_refused(self):
        self.bind_script()
        nm.LOGIN_FILE.write_text("def login_shunet_auto():\n    USERNAME='sample'\n")
        with self.assertRaises(ValueError):
            nm.local_login()

    def test_no_repeated_rejections(self):
        self.server.restore = False
        self.server.reply = b'{"result":"fail"}'
        session = nm.SafariSession()
        self.assertFalse(nm.check(session=session)[0])
        self.assertFalse(nm.check(session=session)[0])
        self.assertEqual(len(self.server.posts), 1)

    def test_no_post_on_redirect_outside_portal(self):
        with patch.object(nm, "fetch", return_value=(302, "http://10.10.9.9.example.org/eportal/index.jsp", "")):
            self.assertFalse(nm.check()[0])
        self.assertFalse(self.server.posts)


if __name__ == "__main__":
    unittest.main()

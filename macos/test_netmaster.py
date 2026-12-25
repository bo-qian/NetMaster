"""离线测试。所有网络请求仅发往本机模拟门户。"""
import io
import json
import os
import re
import socket
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import capture_payload as setup
import netmaster_daemon as nm
import trusted
import netmaster_tui as tui


class BannerTests(unittest.TestCase):
    def test_layout(self):
        for columns in (8, 32, 60, 80, 100, 120, 132, 160):
            for rows in (24, 30):
                with self.subTest(columns=columns, rows=rows), patch.object(
                    tui.shutil, "get_terminal_size", return_value=os.terminal_size((columns, rows))
                ), patch("sys.stdout", new_callable=io.StringIO) as output:
                    tui.banner()
                    lines = re.sub(r"\x1b\[[0-9;]*m", "", output.getvalue()).splitlines()
                    self.assertLessEqual(max(map(tui.display_width, lines)), columns)
                    self.assertEqual(len(set(map(tui.display_width, lines))), 1)
                    if columns >= 80:
                        self.assertIn("Campus Network Auto-Guardian", lines[-1])
                    if columns >= 120:
                        self.assertEqual(len(lines), 10 if rows >= 30 else 8)
                        for mark, line in zip(tui.LOGO, lines[2 if rows >= 30 else 1:]):
                            self.assertIn(mark + "    ", line)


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
        server.location = "http://" + address + "/eportal/index.jsp?wlanuserip=127.0.0.1"
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for target, kwargs in [
            (nm, dict(ROOT=root, CONFIG=root / "config.json", PORTAL_HOST=address,
                      PROBE=address, APPLE_PROBE="http://" + address + "/apple", LOG=root / "netmaster.log")),
            (setup, dict(ROOT=root, CONFIG=root / "config.json")),
            (tui, dict(LOG=root / "netmaster.log")),
            (nm.time, dict(sleep=lambda _: None)),
        ]:
            change = patch.multiple(target, **kwargs)
            change.start()
            self.addCleanup(change.stop)
        self.link = dict(device="en0", router="127.0.0.2", ip="127.0.0.1", name="Fixture", kind="Wi-Fi")
        for change in (patch.object(trusted, "FILE", root / "trusted.json"),
                       patch.object(trusted, "current", return_value=self.link)):
            change.start()
            self.addCleanup(change.stop)
        trusted.add(self.link)
        self.cfg = {"login_payload": "userId=testuser&password=fake%2B", "headers": {"User-Agent": "Fixture"}}
        setup.save(self.cfg)

    def test_interactive_launch_starts_on_dashboard(self):
        for state in ("未配置", "已配置"):
            with self.subTest(state=state), patch.object(tui.sys.stdin, "isatty", return_value=True), \
                    patch.object(tui, "clear"), patch.object(tui, "banner") as banner, \
                    patch.object(tui, "draw_status", return_value=(nm.Profile(state), "")), \
                    patch.object(tui, "read_action", return_value="q"), \
                    patch.object(tui, "prompt", side_effect=AssertionError("unexpected prompt")), \
                    patch("builtins.print"):
                tui.main()
                banner.assert_called_once_with()

    def test_unknown_network_never_reads_credentials(self):
        vault = self.keychain_fixture()
        for link in (None, dict(self.link, name="Guest"), dict(self.link, router="127.0.0.3"),
                     dict(self.link, device="en2"), dict(self.link, ip="127.0.0.9")):
            with patch.object(trusted, "current", return_value=link):
                self.assertFalse(nm.check(session=nm.MonitorSession())[0])
        vault.assert_not_called()
        self.assertFalse(self.server.posts)

    def test_tunnel_pins_portal_to_verified_interface(self):
        self.keychain_fixture()
        link = self.link["device"], self.link["ip"]
        with patch.object(nm, "portal_source", return_value="192.0.2.1"), \
                patch.object(nm, "interface_link", return_value=link), \
                patch.object(nm, "detect", return_value=(nm.AUTH, "wlanuserip=127.0.0.1&wlanacname=campus")), \
                patch.object(nm.ProbeGroup, "detect", return_value=(nm.ONLINE, "")), \
                patch.object(nm, "login", return_value=(True, "ok")) as post:
            self.assertTrue(nm.check(session=nm.MonitorSession())[0])
            self.assertEqual(post.call_args.args[1], link)
            self.assertEqual(post.call_args.args[0]["source_ip"], link[1])

    def test_network_changed_during_auth(self):
        self.keychain_fixture()
        with patch.object(trusted, "current", side_effect=[self.link, None]):
            self.assertFalse(nm.check(session=nm.MonitorSession())[0])
        self.assertFalse(self.server.posts)

    def test_trust_menu_remove_and_add(self):
        with patch("builtins.print"), patch("builtins.input", side_effect=["2", "1", "q"]):
            tui.manage_trust()
        self.assertFalse(trusted.allowed(self.link))
        with patch("builtins.print"), patch("builtins.input", side_effect=["1", "y", "q"]):
            tui.manage_trust()
        self.assertTrue(trusted.allowed(self.link))
        self.assertNotIn("ip", trusted.entries()[0])

    def test_permissions_can_refresh(self):
        with patch.object(trusted, "query", return_value="notifications=2 ssid=true") as read, \
                patch("builtins.print"), patch("builtins.input", side_effect=["r", "q"]):
            tui.permissions()
        self.assertEqual(read.call_count, 2)

    def test_invalid_trust_fails_closed(self):
        trusted.FILE.write_text("invalid")
        self.assertFalse(trusted.allowed(self.link))
        self.assertFalse(nm.check()[0])
        self.assertFalse(self.server.posts)

    def test_transient_probe_is_debug_only(self):
        session = nm.MonitorSession()
        session.event = nm.ONLINE
        with patch.object(nm, "network", return_value=nm.PORTAL_ONLY), \
                patch.object(nm, "detect", return_value=(nm.ONLINE, "")), \
                patch.object(nm.time, "sleep") as delay, patch.object(nm.logger, "info") as info, \
                self.assertLogs(nm.debug, "INFO") as trace:
            nm.monitor(session)
            delay.assert_called_once_with(3)
            info.assert_not_called()
            self.assertIn("复查", str(trace.output))
        self.assertFalse(self.server.posts)

    def test_outage_single_warning_and_recovery(self):
        session = nm.MonitorSession()
        with patch.object(nm, "network", side_effect=[nm.UNKNOWN]*4+[nm.ONLINE]), \
                patch.object(nm, "detect", return_value=(nm.UNKNOWN, "")), \
                patch.object(nm.time, "monotonic", side_effect=[0,0,20,20,61,61,81,81]), \
                self.assertLogs(nm.logger, "INFO") as events:
            for _ in range(5):
                nm.monitor(session)
        self.assertEqual(len(events.output), 3)
        self.assertIn("持续异常", events.output[1])
        self.assertIn("自行恢复", events.output[2])
        self.assertFalse(nm.LOG.with_name("today.json").exists())

    def test_automatic_stats_and_redaction(self):
        path = nm.LOG.with_name("today.json")
        with self.assertLogs(nm.debug, "INFO") as trace, self.assertLogs(nm.logger, "INFO") as events:
            nm.monitor(nm.MonitorSession())
        self.assertIn("自动重连成功", events.output[-1])
        self.assertNotIn("testuser", str(trace.output))
        self.assertNotIn("fake", str(trace.output))
        self.server.status = 302
        nm.check(test=True)
        self.server.status = 302
        self.server.restore = False
        self.server.reply = b'{"result":"fail"}'
        session = nm.MonitorSession()
        nm.monitor(session)
        nm.monitor(session)
        stats = nm.daily_stats(path)
        self.assertEqual((stats["success"], stats["failure"]), (1,1))
        self.assertEqual(len(self.server.posts), 3)
        with patch.object(nm.time,"strftime",return_value="2099-01-01"):
            self.assertEqual(nm.daily_stats(path)["success"],0)

    def test_manual_lock_is_quiet(self):
        with nm.exclusive(), patch.object(nm.logger,"info") as info, self.assertLogs(nm.debug,"INFO"):
            nm.monitor(nm.MonitorSession())
            info.assert_not_called()

    def test_stats_average(self):
        nm.count_attempt(True, 2)
        nm.count_attempt(True, 4)
        nm.count_attempt(False, 9)
        with patch.object(tui,"LOG",nm.LOG), patch("builtins.print") as output:
            tui.show_summary()
        self.assertIn("3.0 秒",str(output.call_args_list))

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
        session = nm.MonitorSession()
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

    def test_identity_prefers_portal(self):
        with patch.object(tui, "portal_account", return_value="demo"), patch.object(tui, "read_secret") as secret:
            self.assertEqual(tui.identity(nm.ONLINE), ("在线账号", "demo"))
            secret.assert_not_called()

    def test_identity_fallback(self):
        self.keychain_fixture()
        with patch.object(tui, "portal_account", return_value=None):
            self.assertEqual(tui.identity(nm.ONLINE), ("配置账号", "demo"))
        self.assertNotIn("\x1b", tui.fit("demo\x1b", 10))

    def test_log_tail(self):
        with patch.object(tui, "LOG", nm.LOG):
            self.assertEqual(len(tui.recent_logs()), 3)
            nm.LOG.write_text("old\n[1] A\n[2] B\n[3] C\n")
            rows = tui.recent_logs()
            self.assertEqual(len(rows), 3)
            self.assertNotIn("old", "".join(rows))
            self.assertTrue(rows[-1].endswith("C"))

    def test_home_links(self):
        with patch("builtins.print") as output:
            tui.draw_links()
        self.assertEqual(output.call_count, 2)
        for call, url in zip(output.call_args_list, ["https://github.com/bo-qian/NetMaster",
                                                     "https://github.com/bo-qian"]):
            self.assertIn("\033]8;;" + url + "\033\\", call.args[0])
            self.assertIn("\033]8;;\033\\", call.args[0])
        self.assertIn("Bo Qian", output.call_args.args[0])

    def test_link_hitboxes(self):
        from os import terminal_size
        size = terminal_size((80, 24))
        self.assertEqual(tui.click_target(15, 16, 24, 2, size), "g")
        self.assertEqual(tui.click_target(21, 17, 24, 2, size), "a")
        self.assertFalse(tui.click_target(21, 18, 24, 2, size))
        self.assertFalse(tui.click_target(12, 16, 24, 2, size))

    def test_subpage_layout(self):
        from contextlib import redirect_stdout
        self.keychain_fixture()
        for width in (40, 48, 80, 110):
            with patch.object(tui.shutil, "get_terminal_size", return_value=os.terminal_size((width, 24))), \
                    patch("builtins.input", return_value="q"), redirect_stdout(io.StringIO()) as buf:
                self.assertIsNone(setup.configure())
                tui.do_logs()
            rendered = re.sub(r"\033\[[0-9;]*[mHJ]", "", buf.getvalue())
            self.assertIn("● 自动重连", rendered)
            self.assertIn("移除与下线", rendered)
            self.assertEqual(rendered.count("返回主页"), 2)
            self.assertTrue(all(tui.display_width(line) <= width for line in rendered.splitlines()))

    def test_daemon_keychain_pipe(self):
        with patch.dict(os.environ, NETMASTER_DAEMON="1"), patch.object(nm.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b"fixture"
            key = "b"*32
            self.assertEqual(nm.keychain_data(key), b"fixture")
            self.assertNotIn(key, str(run.call_args.args))
            self.assertEqual(run.call_args.kwargs["input"], key.encode())
            self.assertEqual(run.call_args.kwargs["stdout"], nm.subprocess.PIPE)
            run.return_value.returncode = 1
            with self.assertRaises(ValueError):
                nm.keychain_data(key)

    def test_empty_menu(self):
        setup.save({"mode": "unconfigured"})
        with patch("builtins.input", return_value="9") as ask, patch("builtins.print"), \
                patch.object(setup.subprocess, "run") as stop:
            setup.configure()
            self.assertNotIn("[2]", ask.call_args.args[0])
            stop.assert_not_called()
        self.assertEqual(set(tui.disabled_actions(nm.profile_status(), "守护已停止")), {"2"})
        self.assertEqual(set(tui.disabled_actions(nm.profile_status(), "守护运行中")), {"2"})

    def test_save_only_does_not_logout(self):
        setup.save({"mode": "unconfigured"})
        self.server.status = 204
        data = dict(user="demo", password="dummy", save=True)
        store = {}
        def item(key, add=None):
            if add:
                store[key] = add
            return store[key]
        with patch.object(nm.vault, "item", side_effect=item), patch("builtins.print"), \
                patch.object(setup, "native_login", return_value=data) as dialog, \
                patch.object(nm, "prepare") as prepare, patch("builtins.input", side_effect=["2","n"]):
            self.assertFalse(setup.configure())
        dialog.assert_called_once_with(save_only=True)
        prepare.assert_not_called()
        self.assertFalse(self.server.posts)
        self.assertNotIn("dummy", nm.CONFIG.read_text())
        self.assertIn(nm.read_config()["key"], store)

    def test_gateway_recheck_after_status_redirect(self):
        self.keychain_fixture()
        q = "wlanuserip=192.0.2.7&wlanacname=campus&token="
        base = "http://" + nm.PORTAL_HOST + "/eportal/"
        replies = [(200, "", "location='" + base + "index.jsp?" + q + "first'"),
                   (302, base+"redirectortosuccess.jsp", ""), (302, base+"success.jsp", ""),
                   (302, base+"index.jsp?" + q + "second", ""), (204, "", "")]
        with patch.object(nm, "fetch", side_effect=replies):
            self.assertTrue(nm.check()[0])
        self.assertEqual(nm.parse_qs(self.server.posts[0][2].decode())["queryString"], [q+"second"])

    def test_gateway_recheck_rejects_change(self):
        q = "wlanuserip=192.0.2.7&wlanacname=campus"
        for other in (q+"2", q.replace(".7", ".8")):
            with patch.object(nm, "detect", side_effect=[(nm.PORTAL_ONLY,""),(nm.AUTH,other)]), self.assertRaises(ValueError):
                nm.current_query(q)

    def test_active_menu(self):
        profile = nm.profile_status()
        self.assertEqual(profile.user, "testuser")
        self.assertEqual(set(tui.disabled_actions(profile, "守护已停止")), set())
        self.assertEqual(set(tui.disabled_actions(profile, "守护运行中")), set())
        self.assertEqual(set(tui.disabled_actions(profile, "守护已加载，进程未运行")), set())

    def test_damaged_profile(self):
        nm.CONFIG.write_text("{")
        self.assertEqual(nm.profile_status().state, "配置异常")
        self.keychain_fixture().side_effect = ValueError("locked")
        self.assertIn("不可读", nm.profile_status().reason)

    def test_rejection_only_for_saved_profile(self):
        self.server.reply = json.dumps({"result":"fail","message":"密码错误"}).encode()
        with self.assertRaisesRegex(ValueError, "大小写"):
            setup.verify(self.cfg)
        self.assertEqual(nm.profile_status().state, "已配置")
        self.server.status = 302
        self.assertFalse(nm.check()[0])
        self.assertEqual(nm.profile_status().state, "配置异常")
        setup.save({"mode": "unconfigured"})
        self.assertEqual(nm.profile_status().state, "未配置")

    def test_stop_failure_preserves_profile(self):
        before = nm.CONFIG.read_bytes()
        with patch.object(setup.subprocess, "run") as stop, patch("builtins.print"), \
                patch("builtins.input", side_effect=["2", "y"]), self.assertRaisesRegex(ValueError, "停止守护"):
            stop.return_value.returncode = 1
            setup.configure()
        self.assertEqual(nm.CONFIG.read_bytes(), before)

    def test_multi_account_lifecycle(self):
        setup.save({"mode":"keychain", "key":"a"*32})
        store = {"a"*32: json.dumps(dict(user="first", password="mock", query="")).encode()}
        def item(key, add=None, delete=False):
            if delete:
                del store[key]
            elif add:
                store[key] = add
            else:
                return store[key]

        def run(answers, user="second"):
            data = dict(user=user, password="fixture", save=True)
            self.server.status = 302
            with patch.object(nm.vault, "item", side_effect=item), patch("builtins.print"), \
                    patch.object(setup, "native_login", return_value=data) as dialog, \
                    patch("builtins.input", side_effect=answers), patch.object(setup, "control") as ctl:
                setup.configure()
                return dialog, ctl

        run(["2"])
        second = nm.read_config()["key"]
        self.assertEqual(len(store), 2)
        self.assertEqual(setup.account_keys(nm.read_config()), ["a"*32, second])
        self.assertNotIn("second", nm.CONFIG.read_text())
        with self.assertRaises(ValueError):
            run(["2"])
        self.server.reply = b'{"result":"fail"}'
        with self.assertRaises(ValueError):
            run(["1","1"])
        self.assertEqual(nm.read_config()["key"], second)
        self.server.reply = b'{"result":"success"}'
        dialog, _ = run(["1","1"])
        dialog.assert_not_called()
        self.assertEqual(nm.read_config()["key"], "a"*32)
        dialog, _ = run(["3","1"], "first")
        dialog.assert_called_once_with("first")
        self.assertNotIn("a"*32, store)
        self.assertEqual(len(store), 2)
        _, ctl = run(["4","1","y"])
        ctl.assert_not_called()
        self.assertNotIn(second, store)
        _, ctl = run(["4","y"])
        ctl.assert_called_once_with("stop")
        self.assertFalse(store)

    def test_preferences_keep_accounts(self):
        self.keychain_fixture()
        with patch.object(tui.subprocess, "run") as status, patch("builtins.print"), \
                patch("builtins.input", side_effect=["2", "42"]):
            status.return_value.stdout = "守护运行中"
            tui.preferences()
        self.assertEqual(nm.read_config()["check_interval"],42)
        self.assertEqual(setup.account_keys(nm.read_config()),["a"*32])

    def test_pause_on_logout(self):
        self.keychain_fixture()
        self.server.status = 204
        with patch.object(setup, "control") as ctl, patch("builtins.print"), \
                patch.object(nm, "portal_account", return_value="demo"), \
                patch("builtins.input", side_effect=["5","y"]), \
                patch.object(nm, "detect", side_effect=[(nm.ONLINE,""),(nm.ONLINE,""),(nm.AUTH,"")]):
            setup.configure()
        ctl.assert_called_once_with("pause")
        self.assertTrue(self.server.posts[0][0].endswith("logout"))

    def test_config_menu(self):
        with patch("builtins.input", return_value="q"), patch("builtins.print") as output:
            self.assertIsNone(setup.configure())
        rendered = str(output.call_args_list)
        for label in ("重新配置登录", "清除登录配置", "返回主页"):
            self.assertIn(label, rendered)

    def test_native_failure_preserves_import(self):
        before = nm.CONFIG.read_bytes()
        with patch.object(setup, "native_login", side_effect=ValueError) as launch, patch("builtins.print"), \
                patch("builtins.input", side_effect=["1", ""]), self.assertRaises(ValueError):
            setup.configure()
        launch.assert_called_once()
        self.assertEqual(nm.CONFIG.read_bytes(), before)

    def test_native_online_decline(self):
        self.server.status = 204
        with patch.object(setup, "native_login") as launch, patch("builtins.print"), \
                patch.object(nm, "portal_account", return_value="demo"), \
                patch("builtins.input", side_effect=["1", "n"]):
            setup.configure()
        launch.assert_not_called()
        self.assertFalse(self.server.posts)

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
            self.assertTrue(nm.check(session=nm.MonitorSession())[0])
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

    def test_cancel_clear_preserves_binding(self):
        self.bind_script()
        with patch("builtins.input", side_effect=["2", "n"]):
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
        session = nm.MonitorSession()
        self.assertFalse(nm.check(session=session)[0])
        self.assertFalse(nm.check(session=session)[0])
        self.assertEqual(len(self.server.posts), 1)

    def test_no_post_on_redirect_outside_portal(self):
        with patch.object(nm, "fetch", return_value=(302, "http://10.10.9.9.example.org/eportal/index.jsp", "")):
            self.assertFalse(nm.check()[0])
        self.assertFalse(self.server.posts)


    def test_online_new_profile(self):
        self.server.status = 204
        self.server.portal = True
        original = nm.login

        def submit(cfg, *args, **kwargs):
            result = original(cfg, *args, **kwargs)
            if kwargs.get("logout"):
                self.server.status = 302
            return result

        setup.save({"mode": "safari"})
        store = {}

        def item(key, add=None, delete=False):
            if delete:
                del store[key]
            elif add:
                store[key] = add
            else:
                return store[key]

        fields = dict(user="fixture", password="dummy+", save=True)
        with patch.object(nm.vault, "item", side_effect=item), \
                patch.object(nm, "portal_account", return_value="fixture"), \
                patch.object(nm, "login", side_effect=submit), \
                patch("builtins.input", side_effect=["1", "y", "n", "4", "y"]), \
                patch.object(setup, "native_login", return_value=fields) as launch, patch("builtins.print"):
            setup.configure()
            self.assertEqual(nm.read_config()["mode"], "keychain")
            self.assertNotIn("dummy", nm.CONFIG.read_text())
            self.assertEqual(len(self.server.posts), 2)
            self.assertEqual(self.server.posts[0][2], b"userId=fixture")
            self.assertTrue(self.server.posts[0][0].endswith("logout"))
            self.assertIn(b"password=dummy%2B", self.server.posts[1][2])
            launch.assert_called_once()
            self.server.status = 302
            self.assertTrue(nm.check(session=nm.MonitorSession())[0])
            with patch.object(setup.subprocess, "run") as stop:
                stop.return_value.returncode = 0
                setup.configure()
                stop.assert_called_once_with([str(nm.ROOT / "ctl.sh"), "stop"])
            self.assertFalse(store)
            self.assertFalse(nm.check()[0])
            self.assertIn("未配置", tui.account())

    def test_native_cancel(self):
        before = nm.CONFIG.read_bytes()
        with patch.object(setup, "native_login", return_value=None), patch("builtins.print"), \
                patch("builtins.input", return_value="1"):
            self.assertFalse(setup.configure())
        self.assertFalse(self.server.posts)
        self.assertEqual(before, nm.CONFIG.read_bytes())

    def test_native_one_time(self):
        before = nm.CONFIG.read_bytes()
        data = dict(user="fixture", password="dummy", save=False)
        with patch.object(setup, "native_login", return_value=data), patch("builtins.print"), \
                patch("builtins.input", return_value="1"), patch.object(nm.vault, "item") as vault:
            self.assertFalse(setup.configure())
            vault.assert_not_called()
        self.assertEqual(len(self.server.posts), 1)
        self.assertEqual(before, nm.CONFIG.read_bytes())

    def test_native_rejected_no_write(self):
        self.server.reply = b'{"result":"fail"}'
        before = nm.CONFIG.read_bytes()
        data = dict(user="fixture", password="dummy", save=True)
        with patch.object(setup, "native_login", return_value=data), patch("builtins.print"), \
                patch("builtins.input", return_value="1"), patch.object(nm.vault, "item") as vault:
            with self.assertRaises(ValueError):
                setup.configure()
            vault.assert_not_called()
        self.assertEqual(before, nm.CONFIG.read_bytes())

    def keychain_fixture(self):
        setup.save({"mode": "keychain", "key": "a" * 32})
        secret = json.dumps(dict(user="demo", password="fixture", query="stale")).encode()
        change = patch.object(nm.vault, "item", return_value=secret)
        self.addCleanup(change.stop)
        return change.start()

    def test_window_parameter_alone_cannot_authorize_encoded_address(self):
        q = "wlanuserip=" + "a"*64 + "&wlanacname=campus"
        probes = nm.ProbeGroup()
        with patch.object(probes, "run", return_value=((nm.UNKNOWN, ""), (nm.PORTAL_ONLY, ""))):
            with self.assertRaises(ValueError):
                nm.current_query(q, ("en0", "127.0.0.1"), probes)
            self.assertEqual(nm.current_query("wlanuserip=127.0.0.1", ("en0", "127.0.0.1"), probes)[1], "127.0.0.1")

    def test_captive_close_once_then_probe_again(self):
        self.keychain_fixture()
        session = nm.MonitorSession()
        session.channel = object()
        session.fast_until = nm.time.monotonic() + 15
        with patch.object(trusted, "dismiss_campus", return_value=True) as close, patch.object(
                session.probes, "detect", side_effect=[(nm.PORTAL_ONLY, ""), (nm.PORTAL_ONLY, ""), (nm.ONLINE, "")]):
            self.assertFalse(nm.check(session=session)[0])
            self.assertTrue(session.dismissed)
            self.assertFalse(nm.check(session=session)[0])
            self.assertTrue(nm.check(session=session)[0])
            self.assertFalse(session.dismissed)
            close.assert_called_once_with(self.link)
            self.assertFalse(self.server.posts)

    def test_captive_manual_login_preserved(self):
        vault = self.keychain_fixture()
        with patch.object(trusted, "dismiss_campus") as close:
            for link in [None, dict(self.link, name="Guest"), dict(self.link, router="127.0.0.3"),
                         dict(self.link, kind="以太网"), dict(self.link, device="en1")]:
                session = nm.MonitorSession()
                session.channel = object()
                session.fast_until = nm.time.monotonic() + 15
                with patch.object(trusted, "current", return_value=link):
                    self.assertFalse(session.try_dismiss())
            vault.assert_not_called()
            for flag in ["declined", "attempted", "dismissed"]:
                setattr(session, flag, True)
                self.assertFalse(session.try_dismiss())
                setattr(session, flag, False)
            vault.side_effect = ValueError("locked")
            self.assertFalse(session.try_dismiss())
            close.assert_not_called()

    def test_missing_or_foreign_query_never_posts(self):
        vault = self.keychain_fixture()
        for query in ("", "wlanuserip=192.0.2.5", "wlanuserip=127.0.0.1&wlanuserip=1"):
            with patch.object(nm, "detect", return_value=(nm.AUTH, query)), self.assertRaises(ValueError):
                nm.check(session=nm.MonitorSession())
        vault.assert_not_called()
        self.assertFalse(self.server.posts)

    def test_add_account_with_portal_token(self):
        setup.save({"mode": "unconfigured"})
        self.server.location = self.server.location.split("?")[0] + "?wlanacname=campus&token=fresh"
        store = {}
        def save_fake(key, add=None, **kwargs):
            if add:
                store[key] = add
            return store[key]
        with patch.object(nm.vault, "item", side_effect=save_fake), patch("builtins.print"), \
                patch.object(setup, "native_login", return_value=dict(user="demo", password="dummy", save=True)), \
                patch("builtins.input", side_effect=["1", "n"]):
            setup.configure()
        self.assertEqual(nm.read_config()["mode"], "keychain")
        self.assertNotIn("query", json.loads(next(iter(store.values()))))
        self.assertEqual(len(self.server.posts), 1)

    def test_retry_uses_only_direct_portal_query(self):
        self.keychain_fixture()
        for fresh in ("wlanuserip=127.0.0.1", "WLANUSERIP="+"a"*32, "token=new"):
            with patch.object(nm, "detect", side_effect=[(nm.AUTH, "token=old"), (nm.AUTH, fresh)]) as probe, \
                    patch.object(nm, "network", return_value=nm.ONLINE):
                self.assertTrue(nm.check()[0])
                probe.assert_called_with(portal_only=True)
                self.assertEqual(nm.parse_qs(self.server.posts[-1][2].decode())["queryString"], [fresh])

    def test_no_fallback_to_saved_params(self):
        vault = self.keychain_fixture()
        for fresh in ("", "wlanuserip=192.0.2.1", "wlanuserip=127.0.0.1&wlanuserip="):
            with patch.object(nm, "detect", side_effect=[(nm.AUTH, ""), (nm.AUTH, fresh)]), self.assertRaises(ValueError):
                nm.check()
        vault.assert_not_called()
        self.assertFalse(self.server.posts)

    def test_old_log_display(self):
        self.assertEqual(tui.log_text("外网探测 HTTP 204"), "网络检测 HTTP 204")
        self.assertIn("网络已恢复", tui.log_row("外网已恢复", 80))

    def test_legacy_keychain_rebuilds_request(self):
        vault = self.keychain_fixture()
        vault.return_value = json.dumps(dict(login_payload="userId=test&password=a%2Bb&queryString=old")).encode()
        self.assertTrue(nm.check(session=nm.MonitorSession())[0])
        post = nm.parse_qs(self.server.posts[0][2].decode())
        self.assertEqual(post["queryString"], ["wlanuserip=127.0.0.1"])
        self.assertEqual(post["password"], ["a+b"])

    def test_changed_route_before_post(self):
        cfg = dict(self.cfg, source_ip="192.0.2.9")
        self.assertFalse(nm.login(cfg)[0])
        self.assertFalse(self.server.posts)

    def test_bare_redirect_does_not_hide_new_query(self):
        page = "http://" + nm.PORTAL_HOST + "/eportal/index.jsp"
        with patch.object(nm, "fetch", side_effect=[(302, page, ""), (302, page+"?wlanuserip=127.0.0.1", "")]):
            self.assertEqual(nm.detect(), (nm.AUTH, "wlanuserip=127.0.0.1"))

    def test_wake_and_network_interrupt_poll(self):
        session = nm.MonitorSession()
        session.retry_at = 10
        native, channel = socket.socketpair()
        with native, channel:
            session.channel = channel
            native.settimeout(2)
            session.signal_native(b"B")
            self.assertEqual(native.recv(1), b"B")
            native.sendall(b"W")
            nm.wait_for_check(channel, 2, session)
            self.assertEqual(session.retry_at, 10)
            native.sendall(b"N")
            nm.wait_for_check(channel, 2, session)
            self.assertEqual(session.retry_at, 0)

    def test_portal_runs_while_dns_is_blocked_and_late_result_is_discarded(self):
        probes = nm.ProbeGroup()
        release, portal_seen = threading.Event(), threading.Event()
        blocked = threading.Barrier(3, timeout=2)
        def fetch(address, link, **kwargs):
            if address == "http://" + nm.PORTAL_HOST + "/":
                blocked.wait()
                portal_seen.set()
                return 302, self.server.location, ""
            blocked.wait()
            release.wait(3)
            return 204, "", ""
        with patch.object(nm, "fetch", side_effect=fetch):
            try:
                self.assertEqual(probes.detect(), (nm.AUTH, "wlanuserip=127.0.0.1"))
                self.assertTrue(portal_seen.is_set())
                self.assertEqual(len(probes.active), 3)
                self.assertEqual(probes.detect(verify=True)[0], nm.UNKNOWN)
            finally:
                release.set()
                for task in probes.active.values():
                    task.result(2)
        self.assertEqual(probes.detect()[0], nm.AUTH)

    def test_parallel_online_beats_login_and_portal_reachability_is_insufficient(self):
        probes = nm.ProbeGroup()
        def fetch(address, link, **kwargs):
            if address == nm.APPLE_PROBE:
                return 200, "", "<body>Success</body>"
            return 302, self.server.location, ""
        with patch.object(nm, "fetch", side_effect=fetch):
            self.assertEqual(probes.detect(), (nm.ONLINE, ""))
            for task in probes.active.values():
                task.result(1)
        with patch.object(nm, "fetch", return_value=(200, "", "eportal loginlink")):
            self.assertEqual(probes.detect(), (nm.PORTAL_ONLY, ""))

    def test_fast_recheck_requires_matching_gateway_and_fresh_parameters(self):
        probes = nm.ProbeGroup()
        q = "wlanuserip=192.0.2.9&wlanacname=campus&token="
        for value in ("second", "changed"):
            fresh = (q + value).replace("campus", "other" if value == "changed" else "campus")
            with patch.object(probes, "run", return_value=((nm.AUTH, fresh), (nm.PORTAL_ONLY, ""))):
                if value == "changed":
                    with self.assertRaises(ValueError):
                        nm.current_query(q + "first", probes=probes)
                else:
                    self.assertEqual(nm.current_query(q + "first", probes=probes)[0], fresh)

    def test_network_event_interrupts_periodic_probe_without_consuming_event(self):
        session = nm.MonitorSession()
        native, channel = socket.socketpair()
        with native, channel, patch.object(nm, "detect", return_value=(nm.UNKNOWN, "")):
            native.sendall(b"W")
            with self.assertRaises(nm.ProbeInterrupted):
                session.probes.detect(channel, normal=True)
            nm.wait_for_check(channel, 20, session)
            self.assertIsNotNone(session.wake_at)
            self.assertGreater(session.fast_until, session.wake_at)
            for task in session.probes.active.values():
                task.result(1)

    def test_fast_login_immediate_verification_and_wake_clock(self):
        self.keychain_fixture()
        session = nm.MonitorSession()
        now = nm.time.monotonic()
        session.fast_start, session.fast_until, session.wake_at = now, now + 15, now - 4
        with patch.object(nm.time, "sleep") as pause, self.assertLogs(nm.logger, "INFO") as logs, \
                self.assertLogs(nm.debug, "INFO") as trace:
            nm.monitor(session)
            for task in session.probes.active.values():
                task.result(1)
        pause.assert_not_called()
        self.assertEqual(len(self.server.posts), 1)
        self.assertIn("唤醒后用时", logs.output[-1])
        self.assertIn("认证请求结束", str(trace.output))
        self.assertNotIn("fixture", str(trace.output))
        self.assertIsNone(session.wake_at)
        self.assertEqual(session.fast_until, 0)

    def test_wake_burst_preserves_first_timestamp_and_backoff(self):
        session = nm.MonitorSession()
        with patch.object(nm.time, "monotonic", return_value=10) as clock, \
                patch.object(nm, "wait_event", side_effect=[b"W", b"N", b"W", b"", b""]) as event:
            nm.wait_for_check(None, 20, session)
            clock.return_value = 11
            nm.wait_for_check(None, 20, session)
            clock.return_value = 12
            nm.wait_for_check(None, 20, session)
            self.assertEqual(session.wake_at, 10)
            clock.return_value = 15
            nm.wait_for_check(None, 20, session)
            self.assertEqual(event.call_args.args[1], 2)
            clock.return_value = 27
            nm.wait_for_check(None, 20, session)
            self.assertEqual(event.call_args.args[1], 20)

    def test_fast_untrusted_network_skips_keychain_and_login(self):
        vault = self.keychain_fixture()
        session = nm.MonitorSession()
        session.fast_until = nm.time.monotonic() + 15
        with patch.object(trusted, "current", return_value=dict(self.link, name="Guest")):
            nm.monitor(session)
        vault.assert_not_called()
        self.assertFalse(self.server.posts)

    def test_verify_changed_link_does_not_notify(self):
        self.keychain_fixture()
        session = nm.MonitorSession()
        with patch.object(trusted, "current", side_effect=[self.link, self.link, None]), \
                patch.object(session, "signal_native") as send:
            nm.monitor(session)
            for task in session.probes.active.values():
                task.result(1)
        send.assert_called_once_with(b"B")
        self.assertEqual(len(self.server.posts), 1)

    def test_fast_rejection_stays_paused_after_network_event(self):
        self.keychain_fixture()
        session = nm.MonitorSession()
        session.fast_until = nm.time.monotonic() + 15
        self.server.restore = False
        self.server.reply = b'{"result":"fail"}'
        nm.monitor(session)
        self.assertTrue(session.declined)
        with patch.object(nm, "wait_event", return_value=b"NW"):
            nm.wait_for_check(None, 20, session)
        nm.monitor(session)
        self.assertEqual(len(self.server.posts), 1)

    def test_fast_checks_end_after_recovery_or_timeout(self):
        session = nm.MonitorSession()
        with patch.object(nm.time, "monotonic", return_value=10) as clock, \
             patch.object(nm, "wait_event", side_effect=[b"W", b"", b"", b"N"]) as wait:
            nm.wait_for_check(None, 20, session)
            self.assertEqual(session.fast_until, 25)
            nm.wait_for_check(None, 20, session)
            self.assertEqual(wait.call_args.args[1], 0.5)
            clock.return_value = 26
            nm.wait_for_check(None, 20, session)
            self.assertEqual(wait.call_args.args[1], 20)
            nm.wait_for_check(None, 20, session)
            with patch.object(nm, "check", return_value=(True, nm.ONLINE)):
                nm.monitor(session)
            self.assertEqual(session.fast_until, 0)

    def test_notify_only_after_verified_reconnect(self):
        session = nm.MonitorSession()
        with patch.object(session, "signal_native") as send:
            nm.monitor(session)
            nm.monitor(session)
            self.assertEqual([c.args for c in send.call_args_list], [(b"B",), (b"S",)])
            send.reset_mock()
            self.server.status = 302
            self.server.reply = b'{"result":"fail"}'
            nm.monitor(session)
            self.assertEqual([c.args for c in send.call_args_list], [(b"B",)])

    def test_event_fallback(self):
        with patch.object(nm.time, "sleep") as sleep:
            nm.wait_for_check(None, 20, nm.MonitorSession())
            sleep.assert_called_once_with(20)

    def test_reconnect_from_online(self):
        vault = self.keychain_fixture()
        before = nm.CONFIG.read_bytes()
        self.server.status = 204
        original = nm.login

        def submit(cfg, *args, **kwargs):
            with self.assertRaisesRegex(ValueError, "正在配置"):
                nm.check(session=nm.MonitorSession())
            result = original(cfg, *args, **kwargs)
            if kwargs.get("logout"):
                self.server.status = 302
                self.server.location += "&fresh=1"
            return result

        with patch.object(nm, "portal_account", return_value="demo"), patch("builtins.input", return_value="y"), \
                patch.object(nm, "login", side_effect=submit), patch("builtins.print"):
            ok, message = nm.check(test=True)
        self.assertTrue(ok, message)
        self.assertIn("测试通过", message)
        self.assertEqual([p[0].split("=")[-1] for p in self.server.posts], ["logout", "login"])
        self.assertIn(b"fresh%3D1", self.server.posts[1][2])
        self.assertEqual(before, nm.CONFIG.read_bytes())
        vault.assert_called_once()

    def test_reconnect_cancel(self):
        self.keychain_fixture()
        self.server.status = 204
        with patch.object(nm, "portal_account", return_value="demo"), patch("builtins.input", return_value="n"), \
                patch("builtins.print"):
            self.assertIn("取消", nm.check(test=True)[1])
        self.assertFalse(self.server.posts)

    def test_reconnect_unreadable(self):
        self.keychain_fixture().side_effect = ValueError("locked")
        with patch.object(nm, "detect") as detect, self.assertRaises(ValueError):
            nm.check(test=True)
        detect.assert_not_called()
        self.assertFalse(self.server.posts)

    def test_reconnect_already_online_is_not_success(self):
        self.keychain_fixture()
        self.server.reply = json.dumps({"message": "已经在线"}).encode()
        with patch("builtins.print"):
            self.assertFalse(nm.check(test=True)[0])
        self.assertEqual(len(self.server.posts), 1)

    def test_reconnect_requires_internet(self):
        self.keychain_fixture()
        self.server.restore = False
        with patch("builtins.print"):
            self.assertFalse(nm.check(test=True)[0])
        self.assertEqual(len(self.server.posts), 1)

    def test_session_logout_without_account(self):
        with patch.object(nm, "detect", side_effect=[(nm.ONLINE, ""), (nm.AUTH, "query")]), \
                patch.object(nm, "portal_account", return_value=None), patch("builtins.input", return_value="y"), \
                patch.object(nm, "fetch", side_effect=[(302, "/eportal/success.jsp", ""), (200, "", '{"result":"success"}')]) as get:
            self.assertEqual(nm.prepare(), "query")
            self.assertTrue(get.call_args.args[0].endswith("method=logout"))

    def test_decline_logout(self):
        self.server.status = 204
        with patch.object(nm, "portal_account", return_value="demo"), patch("builtins.input", return_value="n"):
            self.assertIsNone(nm.prepare())
        self.assertFalse(self.server.posts)

    def test_portal_frame(self):
        html = "当前登录的用户名：<span>demo</span>".encode().decode("latin1")
        with patch.object(nm, "fetch", side_effect=[(200, "", '<iframe src="/frame">'), (200, "", html)]):
            self.assertEqual(nm.portal_account(), "demo")
        with patch.object(nm, "fetch", return_value=(200, "", '<iframe src="http://bad.invalid/">')) as get:
            self.assertIsNone(nm.portal_account())
            self.assertEqual(get.call_count, 1)

    def test_online_reply_never_confirms_candidate(self):
        self.server.reply = json.dumps({"message": "已经在线"}).encode()
        before = nm.CONFIG.read_bytes()
        with self.assertRaisesRegex(ValueError, "无法验证"):
            setup.verify(self.cfg)
        self.assertEqual(before, nm.CONFIG.read_bytes())

    def test_failure_preserves_previous(self):
        before = nm.CONFIG.read_bytes()
        with patch.object(nm.vault, "item", return_value=json.dumps(self.cfg).encode()) as vault, patch.object(setup, "save", side_effect=OSError), \
                self.assertRaises(OSError):
            setup.replace_profile({}, {}, self.cfg)
        self.assertEqual(vault.call_count, 3)
        self.assertTrue(vault.call_args.kwargs["delete"])
        self.assertEqual(before, nm.CONFIG.read_bytes())

    def test_logout_not_effective(self):
        self.server.status = 204
        with patch.object(nm, "portal_account", return_value="fixture"), patch("builtins.input", return_value="y"), \
                self.assertRaisesRegex(ValueError, "未检测到"):
            nm.prepare()
        self.assertEqual(len(self.server.posts), 1)


if __name__ == "__main__":
    unittest.main()

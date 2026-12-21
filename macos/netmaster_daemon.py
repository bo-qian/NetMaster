#!/usr/bin/env python3
"""macOS 校园网守护和手动登录测试。"""
import fcntl
import http.client
import json
import logging
import os
import signal
import subprocess
import sys
import time
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "daemon_config.json"
LOG = ROOT / "logs/netmaster.log"
PORTAL_HOST = "10.10.9.9"
PORTAL = "http://" + PORTAL_HOST
PROBE = "connect.rom.miui.com"
ONLINE, AUTH, UNKNOWN = "已联网", "需要校园网认证", "未确认联网"
logger = logging.getLogger("netmaster")


def read_config(path=None):
    path = path or CONFIG
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        raise ValueError("无法读取配置，请检查 daemon_config.json") from None
    if not isinstance(cfg, dict):
        raise ValueError("配置应为 JSON 对象")
    for key, default, limit in (("check_interval", 20, 86400), ("max_log_days", 7, 3650)):
        value = cfg.setdefault(key, default)
        if type(value) is not int or not 1 <= value <= limit:
            raise ValueError(f"{key} 应为 1 至 {limit} 的整数")
    if cfg.get("mode") in ("safari", "firefox"):
        cfg["mode"] = "safari"  # 兼容旧浏览器配置，不改写用户文件
        return cfg
    body = cfg.get("login_payload")
    if not isinstance(body, str) or len(body) > 65536 or "YOUR_" in body:
        raise ValueError("请按 [6] 完成登录配置")
    fields = parse_qs(body)
    if not fields.get("userId") or not any(fields.get(k) for k in ("password", "pwd", "mm", "pass")):
        raise ValueError("登录配置不完整，请按 [6] 重新配置")
    headers = cfg.get("headers", {})
    if not isinstance(headers, dict) or not all(isinstance(v, str) for v in headers.values()):
        raise ValueError("headers 应为字符串键值对")
    return cfg


def init_log(days):
    LOG.parent.mkdir(mode=0o700, exist_ok=True)
    handler = RotatingFileHandler(LOG, maxBytes=1024 * 1024, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    prune_logs(days)


def prune_logs(days):
    cutoff = time.strftime("[%Y-%m-%d %H:%M:%S]", time.localtime(time.time() - days * 86400))
    for path in (LOG, LOG.with_suffix(".log.1")):
        if path.exists():
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines(True)
            if lines and lines[0][:21] < cutoff:
                path.write_text("".join(s for s in lines if s[:21] >= cutoff), encoding="utf-8")


@contextmanager
def exclusive():
    with (ROOT / ".login.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("正在配置或登录，请稍后重试") from None
        yield


def portal_url(address):
    url = urlsplit(address)
    return url.scheme in ("", "http") and url.netloc in (
        PORTAL_HOST, PORTAL_HOST + ":80", PORTAL_HOST + ":8080")


def portal_available():
    # 部分校园网未认证时 DNS 不可用，直接检查门户自身的登录入口。
    conn = http.client.HTTPConnection(PORTAL_HOST, timeout=4)
    try:
        conn.request("GET", "/")
        response = conn.getresponse()
        if response.status in (301, 302, 303, 307, 308):
            address = urljoin(PORTAL, response.getheader("Location", ""))
            return portal_url(address) and urlsplit(address).path == "/eportal/index.jsp"
        if response.status == 200:
            html = response.read(65536)
            return b"/eportal/index.jsp" in html or (b"eportal" in html and b"loginLink" in html)
    except (OSError, ValueError, http.client.HTTPException):
        pass
    finally:
        conn.close()
    return False


def network():
    conn = http.client.HTTPConnection(PROBE, timeout=5)
    try:
        conn.request("GET", "/generate_204")
        response = conn.getresponse()
        if response.status == 204:
            return ONLINE
        if response.status in (301, 302, 303, 307, 308):
            return AUTH if portal_url(response.getheader("Location", "")) else UNKNOWN
    except (OSError, ValueError, http.client.HTTPException):
        pass
    finally:
        conn.close()
    return AUTH if portal_available() else UNKNOWN


def open_safari():
    try:
        subprocess.run(["/usr/bin/open", "-b", "com.apple.Safari", PORTAL],
                       check=True, timeout=10, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("无法打开 Safari，请检查当前 macOS 登录会话") from None


class SafariSession:
    """同一次断线只自动打开一次门户，联网后重置。"""
    opened = False

    def prompt(self):
        if not self.opened:
            open_safari()
            self.opened = True
        return False, "断网，等待在 Safari 中完成校园网登录"


def login(cfg):
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Safari/537.36",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Origin": PORTAL, "Referer": PORTAL + "/eportal/index.jsp",
    }
    for name in headers:
        if name in cfg.get("headers", {}):
            headers[name] = cfg["headers"][name]
    conn = http.client.HTTPConnection(PORTAL_HOST, timeout=10)
    try:
        conn.request("POST", "/eportal/InterFace.do?method=login",
                     cfg["login_payload"].encode("utf-8"), headers)
        response = conn.getresponse()
        if response.status != 200:
            return False, "认证服务未返回成功状态"
        result = json.loads(response.read(131072))
        if isinstance(result, dict) and result.get("result") == "success":
            return True, "登录成功"
        message = str(result.get("message", "")) if isinstance(result, dict) else ""
        if "已在线" in message or "已经在线" in message:
            return False, "账号已在线，本次无法验证登录配置"
        return False, "登录失败，请检查配置"
    except (OSError, ValueError, http.client.HTTPException):
        return False, "认证服务不可用或响应格式异常"
    finally:
        conn.close()


def check(test=False, session=None):
    with exclusive():
        cfg = read_config()
        state = network()
        if state == ONLINE:
            if session is not None:
                session.opened = False
            return (False, "已联网，本次未验证配置") if test else (True, ONLINE)
        if state != AUTH:
            return False, "未检测到校园网认证入口，未提交登录"
        if cfg.get("mode") == "safari":
            if session is not None:
                return session.prompt()
            open_safari()
            if not test or not sys.stdin.isatty():
                return False, "已打开 Safari，等待登录"
            input("请在 Safari 中完成校园网登录，回到终端按 Enter 检测联网状态。")
            if network() == ONLINE:
                return True, "Safari 登录后已联网"
            return False, "尚未确认网络恢复"
        if session is not None:
            session.opened = False
        logger.info("测试登录" if test else "断网，尝试自动重连")
        ok, message = login(cfg)
        if not ok:
            return False, message
        time.sleep(5)
        if network() != ONLINE:
            return False, "认证已通过，尚未确认网络恢复"
        return True, "登录成功，网络已恢复"


def main(action):
    os.umask(0o077)
    cfg = read_config()
    if action == "validate":
        return 0
    init_log(cfg["max_log_days"])
    if action in ("check", "test"):
        ok, message = check(action == "test")
        logger.info("%s：%s", "测试登录" if action == "test" else "手动检测", message)
        print(message)
        return 0 if ok else 1

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    interval = cfg["check_interval"]
    logger.info("守护进程启动，检测间隔 %d 秒", interval)
    session = SafariSession()
    last = None
    day = time.localtime().tm_yday
    try:
        while True:
            try:
                ok, message = check(session=session)
            except ValueError as exc:
                ok, message = False, str(exc)
            if message != last or (not ok and "失败" in message):
                logger.info(message)
            last = message
            time.sleep(interval)
            today = time.localtime().tm_yday
            if today != day:
                prune_logs(cfg["max_log_days"])
                day = today
    finally:
        logger.info("守护进程停止")


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "run"))
    except (KeyboardInterrupt, EOFError):
        sys.exit("已取消")
    except ValueError as error:
        sys.exit(str(error))

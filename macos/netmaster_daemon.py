#!/usr/bin/env python3
"""macOS 校园网守护和手动登录测试。"""
import ast
import fcntl
import re
import socket
import stat
import http.client
import json
import logging
import os
import signal
import subprocess
import sys
import time
from contextlib import contextmanager
from html import unescape
from ipaddress import IPv4Address, IPv4Network
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "daemon_config.json"
LOG = ROOT / "logs/netmaster.log"
PORTAL_HOST = "10.10.9.9"
PORTAL = "http://" + PORTAL_HOST
PROBE = "connect.rom.miui.com"
APPLE_PROBE = "http://captive.apple.com/hotspot-detect.html"
LOGIN_FILE = Path.home() / "Documents/shunetreLogin.py"
PORTAL_ONLY = "门户可达，未确认外网"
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
    if cfg.get("mode") == "shunet":
        if not all(isinstance(cfg.get(k), str) for k in ("interface", "router", "subnet")):
            raise ValueError("请先绑定校园网接口")
        if not re.fullmatch(r"en[0-9]+", cfg["interface"]):
            raise ValueError("无效的校园网接口")
        try:
            if IPv4Address(cfg["router"]) not in IPv4Network(cfg["subnet"]):
                raise ValueError
        except ValueError:
            raise ValueError("无效的校园网网段") from None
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
    try:
        url = urlsplit(address)
        return url.scheme == "http" and url.netloc in (
            PORTAL_HOST, PORTAL_HOST + ":80", PORTAL_HOST + ":8080")
    except ValueError:
        return False


def local_login():
    """仅解析本人脚本中的常量，不导入、执行或复制脚本。"""
    try:
        info = LOGIN_FILE.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError
        source = ast.parse(LOGIN_FILE.read_bytes())
        func = next(f for f in source.body if isinstance(f, ast.FunctionDef)
                    and f.name == "login_shunet_auto")
        fields = {s.targets[0].id: s.value.value for s in func.body
                  if isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name)
                  and isinstance(s.value, ast.Constant)}
        if fields.get("POST_URL") != PORTAL + "/eportal/InterFace.do?method=login":
            raise ValueError
        user, password = fields["USERNAME"], fields["PASSWORD"]
        if not all(isinstance(x, str) and x for x in (user, password)):
            raise ValueError
        return user, password
    except (OSError, SyntaxError, ValueError, KeyError, StopIteration):
        raise ValueError("无法读取本人校园网脚本，请检查文件或文稿访问权限") from None


def interface_link(cfg):
    """只在用户确认的物理网卡、网关和校园子网内启用自动认证。"""
    interface = cfg["interface"]
    try:
        def ipconfig(*args):
            data = subprocess.check_output(["/usr/sbin/ipconfig", *args], timeout=2,
                                           stderr=subprocess.DEVNULL, text=True)
            return str(IPv4Address(data.strip()))
        ip = ipconfig("getifaddr", interface)
        router = ipconfig("getoption", interface, "router")
        if router != cfg["router"] or IPv4Address(ip) not in IPv4Network(cfg["subnet"]):
            return None
        return interface, ip
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def connection(target, timeout, link):
    conn = http.client.HTTPConnection(target, timeout=timeout)
    if link:
        # Darwin IP_BOUND_IF。仅绑定本次请求，不更改系统路由或 VPN 配置。
        interface, ip = link
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.settimeout(timeout)
            sock.setsockopt(socket.IPPROTO_IP, getattr(socket, "IP_BOUND_IF", 25),
                            socket.if_nametoindex(interface))
            sock.bind((ip, 0))
            sock.connect((conn.host, conn.port))
            conn.sock = sock
        except Exception:
            sock.close()
            raise
    return conn


def fetch(address, link):
    url = urlsplit(address)
    conn = connection(url.netloc, 3, link)
    try:
        conn.request("GET", (url.path or "/") + ("?" + url.query if url.query else ""))
        response = conn.getresponse()
        if response.status in (301, 302, 303, 307, 308):
            return response.status, response.getheader("Location") or "", ""
        body = response.read(65536).decode("latin-1") if response.status == 200 else ""
        return response.status, "", body
    finally:
        conn.close()


def redirect(address, location, body):
    # 仅读取跳转，不执行门户返回的脚本。
    if not location and body:
        match = re.search(r"""(?:location(?:\.href)?\s*=\s*|location\.replace\(\s*|url\s*=\s*)["']?([^'"\s<>]+)""",
                          body, re.I)
        if match:
            location = match[1]
    if location:
        target = urljoin(address, unescape(location.strip()))
        if portal_url(target):
            return target
    return ""


def detect(link=None):
    """返回状态与当次门户参数。未知网络、普通重定向均不提交登录。"""
    base = "http://" + PORTAL_HOST
    checked = set()
    reachable = False
    for probe in ("http://" + PROBE + "/generate_204", APPLE_PROBE, base + "/"):
        address = probe
        for _ in range(4):
            if not address or address in checked:
                break
            checked.add(address)
            url = urlsplit(address)
            path = url.path.replace("/./", "/").lower()
            external = address == probe and probe != base + "/"
            if not external and portal_url(address):
                if path == "/eportal/index.jsp" and url.query:
                    return AUTH, url.query
                if path == "/eportal/success.jsp":
                    break
                if path not in ("/", "/eportal/", "/eportal/index.jsp",
                                "/eportal/redirectortosuccess.jsp", "/eportal/redirect.jsp"):
                    break
                if path == "/eportal/index.jsp" and not link:
                    return AUTH, ""
            try:
                status, location, body = fetch(address, link)
                if external:
                    if (probe == APPLE_PROBE and status == 200 and
                            re.search(r"<body>\s*Success\s*</body>", body, re.I)):
                        return ONLINE, ""
                    if probe != APPLE_PROBE and status == 204:
                        return ONLINE, ""
                if not external and portal_url(address) and status in (200, 301, 302, 303, 307, 308):
                    reachable = True
                    if status == 200 and "eportal" in body.lower() and "loginlink" in body.lower():
                        if not link:
                            return AUTH, ""
                address = redirect(address, location, body)
            except (OSError, ValueError, http.client.HTTPException):
                break
    return (PORTAL_ONLY if reachable else UNKNOWN), ""


def network():
    return detect()[0]


def local_config(query, link):
    params = parse_qs(query, max_num_fields=100)
    if (not link or len(query) > 8192 or params.get("wlanuserip") != [link[1]]
            or not any(params.get(k) for k in ("wlanacname", "wlanacip", "nasip"))):
        raise ValueError("认证页缺少本机的有效参数，未发送账号密码")
    user, password = local_login()
    return {"login_payload": urlencode(dict(userId=user, password=password, service="shu",
                                            queryString=query, operatorPwd="", operatorUserId="",
                                            validCode=""))}


def open_safari():
    try:
        subprocess.run(["/usr/bin/open", "-b", "com.apple.Safari", PORTAL],
                       check=True, timeout=10, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("无法打开 Safari，请检查当前 macOS 登录会话") from None


class SafariSession:
    """同一次断线只自动打开一次门户，联网后重置。"""
    opened = False
    retry_at = 0
    declined = False

    def prompt(self):
        if not self.opened:
            open_safari()
            self.opened = True
        return False, "断网，等待在 Safari 中完成校园网登录"


def login(cfg, link=None):
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Safari/537.36",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Origin": PORTAL, "Referer": PORTAL + "/eportal/index.jsp",
    }
    for name in headers:
        if name in cfg.get("headers", {}):
            headers[name] = cfg["headers"][name]
    conn = None
    try:
        conn = connection(PORTAL_HOST, 10, link)
        conn.request("POST", "/eportal/InterFace.do?method=login",
                     cfg["login_payload"].encode("utf-8"), headers)
        response = conn.getresponse()
        if response.status != 200:
            return False, "认证服务未返回成功状态"
        payload = response.read(131072)
        try:
            result = json.loads(payload)
        except UnicodeDecodeError:
            result = json.loads(payload.decode("gb18030", "replace"))
        if isinstance(result, dict) and result.get("result") == "success":
            return True, "登录成功"
        message = str(result.get("message", "")) if isinstance(result, dict) else ""
        if "已在线" in message or "已经在线" in message:
            return False, "账号已在线，本次无法验证登录配置"
        return False, "登录失败，请检查配置"
    except (OSError, ValueError, http.client.HTTPException):
        return False, "认证服务不可用或响应格式异常"
    finally:
        if conn:
            conn.close()


def check(test=False, session=None):
    with exclusive():
        cfg = read_config()
        local = cfg.get("mode") == "shunet"
        link = interface_link(cfg) if local else None
        if local and not link:
            return False, "未接入已绑定的校园网线路，未发送登录信息"
        if local:
            state, query = detect(link)
        else:
            state, query = network(), ""
        if state == ONLINE:
            if session is not None:
                session.opened = False
                session.retry_at = 0
                session.declined = False
            return (False, "已联网，本次未验证配置") if test else (True, ONLINE)
        if state == UNKNOWN:
            return False, "暂时无法连接外网或认证入口，请检查网线、Wi-Fi 与校园网连接"
        if state == PORTAL_ONLY and not (cfg.get("mode") == "safari" and test):
            return False, "校园网门户可达，但未确认需要认证，未提交登录"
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
            if session.declined:
                return False, "认证未通过，已暂停重试。请核对配置后重启守护"
            if time.monotonic() < session.retry_at:
                return False, "等待网络恢复，暂不重复认证"
        if local:
            cfg = local_config(query, link)
        if session is not None:
            session.retry_at = time.monotonic() + 90
        logger.info("测试登录" if test else "断网，尝试自动重连")
        ok, message = login(cfg, link)
        if not ok and "已在线" not in message:
            if session is not None and message == "登录失败，请检查配置":
                session.declined = True
            return False, message
        for wait in (2, 4):
            time.sleep(wait)
            restored = detect(link)[0] == ONLINE if local else network() == ONLINE
            if restored:
                if session is not None:
                    session.retry_at = 0
                if not ok:
                    return not test, "当前已联网，未验证本次登录"
                return True, "登录成功，网络已恢复"
        return False, "尚未确认外网恢复，将继续检测" if session is not None else "尚未确认外网恢复"


def main(action):
    os.umask(0o077)
    cfg = read_config()
    if cfg.get("mode") == "shunet" and action == "validate":
        local_login()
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
    if cfg.get("mode") == "shunet":
        try:
            local_login()
            logger.info("已核对本人校园网登录信息来源")
        except ValueError as exc:
            logger.info("%s", exc)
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

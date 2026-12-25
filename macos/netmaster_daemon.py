#!/usr/bin/env python3
"""macOS 校园网守护和手动登录测试。"""
import ast
import threading
from concurrent.futures import Future, FIRST_COMPLETED, wait as wait_futures
from dataclasses import dataclass
import vault
import trusted
import fcntl
import re
import socket
import stat
import http.client
import json
import logging
import os
import select
import signal
import subprocess
import sys
import time
import tempfile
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
PORTAL_ONLY = "门户可达，未确认联网"
ONLINE, AUTH, UNKNOWN = "已联网", "需要校园网认证", "未确认联网"
logger = logging.getLogger("netmaster")
debug = logging.getLogger("netmaster.diagnostics")
debug.propagate = False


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
    keys = cfg.get("accounts", [])
    if (not isinstance(keys, list) or any(not isinstance(k, str) or not re.fullmatch("[a-f0-9]{32}", k)
                                         for k in keys) or len(keys) != len(set(keys))
            or (keys and cfg.get("mode") == "keychain" and cfg.get("key") not in keys)):
        raise ValueError("账号列表异常，请检查配置文件")
    if cfg.get("mode") == "unconfigured":
        return cfg
    if cfg.get("mode") == "keychain":
        if not isinstance(cfg.get("key"), str) or not re.fullmatch("[a-f0-9]{32}", cfg["key"]):
            raise ValueError("钥匙串引用无效")
        return cfg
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
        raise ValueError("请按 [4] 完成登录配置")
    fields = parse_qs(body)
    if not fields.get("userId") or not any(fields.get(k) for k in ("password", "pwd", "mm", "pass")):
        raise ValueError("登录配置不完整，请按 [4] 重新配置")
    headers = cfg.get("headers", {})
    if not isinstance(headers, dict) or not all(isinstance(v, str) for v in headers.values()):
        raise ValueError("headers 应为字符串键值对")
    return cfg


def init_log(days=None):
    LOG.parent.mkdir(mode=0o700, exist_ok=True)
    for target, path in ((logger, LOG), (debug, LOG.with_name("debug.log"))):
        if not target.handlers:
            handler = RotatingFileHandler(path, maxBytes=1024 * 1024, backupCount=1, encoding="utf-8")
            stamp = "%(asctime)s.%(msecs)03d" if target is debug else "%(asctime)s"
            handler.setFormatter(logging.Formatter("[" + stamp + "] %(message)s", "%Y-%m-%d %H:%M:%S"))
            target.addHandler(handler)
        target.setLevel(logging.INFO)
    if days is not None:
        prune_logs(days)


def prune_logs(days):
    cutoff = time.strftime("[%Y-%m-%d %H:%M:%S]", time.localtime(time.time() - days * 86400))
    for path in (LOG, LOG.with_suffix(".log.1"), LOG.with_name("debug.log"), LOG.with_name("debug.log.1")):
        if path.exists():
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines(True)
            if lines and lines[0][:20] < cutoff[:20]:
                path.write_text("".join(s for s in lines if s[:20] >= cutoff[:20]), encoding="utf-8")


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


def fetch(address, link, cookies=None, *, timeout=3):
    url = urlsplit(address)
    conn = connection(url.netloc, timeout, link)
    try:
        headers = {}
        if cookies:
            headers["Cookie"] = "; ".join(cookies.values())
        conn.request("GET", (url.path or "/") + ("?" + url.query if url.query else ""), headers=headers)
        response = conn.getresponse()
        if cookies is not None:
            for name, value in response.getheaders():
                if name.lower() == "set-cookie":
                    pair = value.split(";", 1)[0]
                    if re.fullmatch(r"[A-Za-z0-9_.-]+=[!-~]{1,2048}", pair):
                        cookies[pair.split("=", 1)[0]] = pair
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


def detect(link=None, *, portal_only=False, recheck=False, single=None, cancel=None):
    """返回状态与当次门户参数。未知网络、普通重定向均不提交登录。"""
    base = "http://" + PORTAL_HOST
    checked = set()
    reachable = False
    needs_auth = False
    probes = (base + "/",) if portal_only else ("http://" + PROBE + "/generate_204", APPLE_PROBE, base + "/")
    if recheck:
        probes = (APPLE_PROBE, "http://" + PROBE + "/generate_204")
    if single:
        probes = (single,)
    for probe in probes:
        address = probe
        for _ in range(4):
            if (cancel and cancel.is_set()) or not address or address in checked:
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
                if path == "/eportal/index.jsp":
                    needs_auth = True
            try:
                if single:
                    status, location, body = fetch(address, link, timeout=0.8)
                    if cancel and cancel.is_set():
                        return UNKNOWN, ""
                else:
                    status, location, body = fetch(address, link)
                debug.info("%s HTTP %d", "网络检测" if external else "校园网门户", status)
                if external:
                    if (probe == APPLE_PROBE and status == 200 and
                            re.search(r"<body>\s*Success\s*</body>", body, re.I)):
                        return ONLINE, ""
                    if probe != APPLE_PROBE and status == 204:
                        return ONLINE, ""
                if not external and portal_url(address) and status in (200, 301, 302, 303, 307, 308):
                    reachable = True
                    if status == 200 and "eportal" in body.lower() and "loginlink" in body.lower():
                        needs_auth = True
                address = redirect(address, location, body)
            except (OSError, ValueError, http.client.HTTPException) as error:
                debug.info("网络检测异常 %s", type(error).__name__)
                break
    if needs_auth and not link:
        return AUTH, ""
    return (PORTAL_ONLY if reachable else UNKNOWN), ""


def network():
    return detect()[0]


def local_config(query, link):
    params = parse_qs(query, max_num_fields=100)
    if (not link or len(query) > 8192 or params.get("wlanuserip") != [link[1]]
            or not any(params.get(k) for k in ("wlanacname", "wlanacip", "nasip"))):
        raise ValueError("认证页缺少本机的有效参数，未发送账号密码")
    user, password = local_login()
    return manual_profile(user, password, query)


def open_safari():
    try:
        subprocess.run(["/usr/bin/open", "-b", "com.apple.Safari", PORTAL],
                       check=True, timeout=10, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("无法打开 Safari，请检查当前 macOS 登录会话") from None


class ProbeInterrupted(Exception):
    """Leave queued wake/network events for wait_for_check to consume."""


class ProbeGroup:
    """One in-flight GET chain per endpoint. Never queue work behind slow DNS."""
    def __init__(self):
        self.active = {}

    def run(self, channel=None, *, normal=False, portal_link=None, verify=False):
        base = "http://" + PORTAL_HOST + "/"
        urls = ["http://" + PROBE + "/generate_204", APPLE_PROBE]
        if not verify:
            urls.append(base)
        if normal:
            urls = [None]
        cancel = threading.Event()
        pending = {}
        results = {}
        started = time.monotonic()

        def worker(url, future):
            try:
                if url is None:
                    result = detect(cancel=cancel)
                else:
                    result = detect(portal_link if url == base else None, single=url, cancel=cancel)
                future.set_result(result)
            except Exception as exc:
                future.set_exception(exc)

        for url in urls:
            previous = self.active.get(url)
            if previous and not previous.done():
                continue
            future = self.active[url] = Future()
            pending[future] = url
            threading.Thread(target=worker, args=(url, future), daemon=True).start()
        deadline = started + (12 if normal else 0.95)
        try:
            while pending:
                if channel is not None and select.select([channel], [], [], 0)[0]:
                    raise ProbeInterrupted
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    debug.info("探测超时，忽略本轮未完成的请求")
                    break
                done, _ = wait_futures(pending, timeout=min(remaining, 0.05),
                                       return_when=FIRST_COMPLETED)
                for future in done:
                    url = pending.pop(future)
                    state, query = future.result()
                    if state == ONLINE:
                        return (ONLINE, ""), (UNKNOWN, "")
                    results[url] = (state, query)
        finally:
            cancel.set()
        if normal:
            return results.get(None, (UNKNOWN, "")), (UNKNOWN, "")
        portal = results.get(base, (UNKNOWN, ""))
        external = [results[u] for u in urls[:2] if u in results]
        redirects = [q for state, q in external if state == AUTH and q]
        if redirects:
            if len(redirects) > 1 and (query_addresses(redirects[0]) != query_addresses(redirects[1])
                                       or gateway_identity(redirects[0]) != gateway_identity(redirects[1])):
                debug.info("本轮登录跳转不一致，等待线路稳定")
                return (UNKNOWN, ""), (UNKNOWN, "")
            return (AUTH, redirects[0]), portal
        if any(state == AUTH for state, _ in external):
            return (AUTH, ""), portal
        return (UNKNOWN, ""), portal

    def detect(self, channel=None, *, normal=False, verify=False):
        external, portal = self.run(channel, normal=normal, verify=verify)
        if external[0] != UNKNOWN:
            return external
        # A reachable portal or an empty login form alone cannot authorize a POST.
        if portal == (AUTH, ""):
            return PORTAL_ONLY, ""
        return portal


class MonitorSession:
    """同一次断线只自动打开一次门户，联网后重置。"""
    opened = False
    retry_at = 0
    declined = False
    profile = None
    event = None
    outage = None
    warned = False
    started = None
    result = None
    attempted = False
    fast_until = 0
    channel = None
    wake_at = None
    fast_start = None
    dismissed = False
    window_check_at = 0

    def try_dismiss(self):
        now = time.monotonic()
        if (self.channel is None or self.dismissed or self.declined or self.attempted
                or now >= self.fast_until or now < max(self.retry_at, self.window_check_at)):
            return False
        self.window_check_at = now + 1
        candidate = trusted.current("--campus-link")
        if not trusted.allowed(candidate) or candidate["kind"] != "Wi-Fi":
            debug.info("没有匹配可信无线线路的系统认证助手")
            return False
        if profile_status().state != "已配置":
            debug.info("账号不可用，保留系统认证窗口")
            return False
        if not trusted.dismiss_campus(candidate):
            debug.info("无法核实或关闭校园网登录页，保留手动登录")
            return False
        self.dismissed = True
        self.fast_start = time.monotonic()
        self.fast_until = self.fast_start + 15
        self.window_check_at = self.fast_start + 60
        debug.info("已请求关闭校园网登录窗口，重新探测线路和认证参数")
        return True

    def __init__(self):
        self.probes = ProbeGroup()

    def signal_native(self, command):
        if self.channel is not None:
            try:
                self.channel.sendall(command)
            except OSError:
                debug.info("通知服务不可用")

    def prompt(self):
        if not self.opened:
            open_safari()
            self.opened = True
        return False, "断网，等待在 Safari 中完成校园网登录"


def portal_session_online():
    base = "http://" + PORTAL_HOST + "/"
    try:
        _, location, body = fetch(base, None)
        target = redirect(base, location, body)
        return urlsplit(target).path.lower().replace("/./", "/") in (
            "/eportal/redirectortosuccess.jsp", "/eportal/success.jsp")
    except (OSError, ValueError, http.client.HTTPException):
        return False


def logout_session():
    try:
        status, _, body = fetch("http://" + PORTAL_HOST + "/eportal/InterFace.do?method=logout", None)
        reply = json.loads(body)
        return status == 200 and isinstance(reply, dict) and reply.get("result") == "success"
    except (OSError, ValueError, http.client.HTTPException):
        return False


def portal_account():
    """Only accept an explicit current-account label on the campus portal."""
    address = "http://" + PORTAL_HOST + "/"
    cookies = {}
    for _ in range(5):
        if not address or not portal_url(address):
            break
        try:
            status, location, raw = fetch(address, None, cookies)
        except (OSError, http.client.HTTPException, ValueError):
            break
        for encoding in ("utf-8", "gb18030"):
            html = raw.encode("latin1").decode(encoding, "replace")
            text = unescape(re.sub("<[^>]*>", " ", html))
            match = re.search(r"当前登录(?:的用户名(?:为)?|账号)\s*[:：]\s*([A-Za-z0-9_.@-]{1,128})(?=\s|$)", text)
            if match:
                return match[1]
        frame = re.search(r"""<i?frame\b[^>]*?\bsrc=["']([^"']+)""", raw, re.I)
        address = redirect(address, location, raw) or (urljoin(address, frame[1]) if frame else "")
    return None


def prepare(before_logout=None):
    state, query = detect()
    if state == AUTH:
        return query
    account = portal_account()
    if not account and not portal_session_online():
        raise ValueError("未确认校园网会话，未执行注销。请检查校园网连接。")
    if input("将注销当前校园网连接，网络会暂时中断。继续？ [y/N] ").strip().lower() != "y":
        return None
    if before_logout:
        before_logout()
    print("正在注销校园网，等待认证页面…", flush=True)
    if account:
        ok, _ = login({"login_payload": urlencode({"userId": account})}, logout=True)
    else:
        ok = logout_session()
    if not ok:
        raise ValueError("学校未确认下线，未提交新登录")
    for delay in (1, 2, 4):
        time.sleep(delay)
        state, query = detect()
        if state == AUTH:
            return query
    raise ValueError("未检测到认证页面，旧配置已保留")


def keychain_data(key):
    # Keychain items created by the setup dialog belong to its Python executable.
    # Use the same executable on demand, with anonymous pipes in both directions.
    if os.environ.get("NETMASTER_DAEMON") != "1":
        return vault.item(key)
    env = os.environ.copy()
    env.pop("__PYVENV_LAUNCHER__", None)
    reader = "import sys,vault; sys.stdout.buffer.write(vault.item(sys.stdin.read()))"
    try:
        result = subprocess.run([ROOT / "python.sh", "-c", reader],
                                cwd=ROOT, input=key.encode(), stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, env=env, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("钥匙串读取程序未响应，请检查安装和解锁状态") from None
    if result.returncode or not result.stdout:
        raise ValueError("无法读取钥匙串，请解锁或检查账号配置")
    return result.stdout


def read_secret(cfg):
    secret = json.loads(keychain_data(cfg["key"]))
    if not isinstance(secret, dict):
        raise ValueError("钥匙串配置格式无效")
    if "login_payload" in secret:
        body = secret["login_payload"]
        fields = parse_qs(body) if isinstance(body, str) else {}
        if not fields.get("userId") or not any(fields.get(k) for k in ("password", "pwd", "mm", "pass")):
            raise ValueError("钥匙串登录信息不完整")
    elif not all(isinstance(secret.get(k), str) and secret[k] for k in ("user", "password")):
        raise ValueError("钥匙串登录信息不完整")
    return secret


@dataclass(frozen=True)
class Profile:
    state: str
    user: str = ""
    storage: str = ""
    reason: str = ""


def validation_id():
    cfg = read_config()
    return cfg.get("key") or str(CONFIG.stat().st_mtime_ns)


def profile_status():
    try:
        cfg = read_config()
    except ValueError as exc:
        if not CONFIG.exists() or is_template():
            return Profile("未配置")
        return Profile("配置异常", reason=str(exc))
    mode = cfg.get("mode")
    if mode in ("unconfigured", "safari"):
        return Profile("未配置", storage="Safari 手动登录" if mode == "safari" else "")
    storage = {"keychain": "macOS 钥匙串", "shunet": "本机脚本"}.get(mode, "本机配置文件")
    try:
        if mode == "shunet":
            user = local_login()[0]
        else:
            data = read_secret(cfg) if mode == "keychain" else cfg
            user = data.get("user") or parse_qs(data["login_payload"])["userId"][0]
        user = "".join(ch for ch in user if ch.isprintable())[:128]
    except (ValueError, OSError, KeyError, TypeError, IndexError):
        return Profile("配置异常", storage=storage, reason=storage + "中的登录信息不可读或不完整")
    try:
        rejected = (ROOT / ".auth-rejected").read_text() == validation_id()
    except (OSError, UnicodeError):
        rejected = False
    if rejected:
        return Profile("配置异常", user, storage, "最近一次使用已保存凭据认证被拒，请核对账号和密码")
    return Profile("已配置", user, storage)


def is_template():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8-sig")).get("login_payload", "").startswith("userId=YOUR_STUDENT_ID&")
    except (AttributeError, ValueError, OSError):
        return False


def record_auth(ok, message):
    marker = ROOT / ".auth-rejected"
    try:
        if ok:
            marker.unlink(missing_ok=True)
        elif message.startswith("认证被拒"):
            marker.write_text(validation_id())
    except OSError:
        logger.warning("无法更新最近认证状态")


def credentials(cfg, query, secret=None, *, link=None, probes=None):
    if cfg.get("mode") != "keychain":
        return cfg
    begin = time.monotonic()
    query, source = current_query(query, link, probes)
    debug.info("认证参数校验通过，耗时 %.0f ms", (time.monotonic() - begin) * 1000)
    if secret is None:
        begin = time.monotonic()
        secret = read_secret(cfg)
        debug.info("钥匙串读取完成，耗时 %.0f ms", (time.monotonic() - begin) * 1000)
    if "login_payload" in secret:
        fields = parse_qs(secret["login_payload"])
        password = next(fields[k][0] for k in ("password", "pwd", "mm", "pass") if fields.get(k))
        user = fields["userId"][0]
    else:
        user, password = secret["user"], secret["password"]
    return dict(manual_profile(user, password, query), source_ip=source)


def portal_source():
    # UDP connect selects the route without sending a datagram.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((urlsplit("http://" + PORTAL_HOST).hostname, 80))
            return sock.getsockname()[0]
    except OSError:
        raise ValueError("校园网线路尚未就绪，未提交登录") from None


def query_addresses(query):
    if len(query) > 8192 or any(ord(c) < 32 for c in query):
        raise ValueError("校园网认证参数格式异常，未提交登录")
    fields = parse_qs(query, keep_blank_values=True, max_num_fields=100)
    return [value for key, values in fields.items() if key.lower() == "wlanuserip"
            for value in values]


def gateway_identity(query):
    # Compare only stable gateway fields. Never log URLs, addresses or tokens.
    fields = parse_qs(query, keep_blank_values=True, max_num_fields=100)
    return {k.lower(): v for k, v in fields.items()
            if k.lower() in ("wlanacname", "wlanacip", "nasip", "wlanacmac")
            and len(v) == 1 and v[0].strip()}


def current_query(query, link=None, probes=None):
    source = link[1] if link else portal_source()
    addresses = query_addresses(query)
    if addresses == [source]:
        return query, source
    # A probe redirect can be incomplete or belong to the previous route.
    # The portal root may redirect to a status page, not the login page.
    debug.info("网络检测返回%s，向校园网门户重新获取参数",
               "不同的地址" if addresses else "无明文地址的参数")
    if probes:
        external, (state, fresh) = probes.run(portal_link=link)
        if external[0] == ONLINE:
            raise ProbeInterrupted
    else:
        state, fresh = detect(link, portal_only=True) if link else detect(portal_only=True)
    if state != AUTH or not fresh:
        if len(addresses) != 1 or not addresses[0] or not gateway_identity(query):
            raise ValueError("缺少可复核的校园网登录参数，未提交登录")
        debug.info("门户首页未提供登录参数，重新检测校园网登录跳转")
        state, fresh = external if probes else detect(recheck=True)
        if state != AUTH or not fresh or (not link and source != portal_source()):
            raise ValueError("未能在同一线路复核校园网登录跳转，未提交登录")
        if query_addresses(fresh) != addresses or gateway_identity(fresh) != gateway_identity(query):
            raise ValueError("两次校园网登录跳转的地址或网关不一致，未提交登录")
        return fresh, source
    if not link and source != portal_source():
        raise ValueError("获取参数时网络线路发生变化，请重试")
    addresses = query_addresses(fresh)
    # Some portals encode the client address as a long hexadecimal token.
    encoded = len(addresses) == 1 and re.fullmatch(r"[0-9a-fA-F]{32,256}", addresses[0])
    if addresses and addresses != [source] and not encoded:
        raise ValueError("校园网门户返回的地址与当前线路不符，未提交登录")
    if not addresses and not parse_qs(fresh) and not re.fullmatch(r"[A-Za-z0-9_%-]{32,}", fresh):
        raise ValueError("校园网门户未返回可用参数，未提交登录")
    return fresh, source


def manual_profile(user, password, query):
    return {"login_payload": urlencode(dict(userId=user, password=password, service="shu",
                                            queryString=query, operatorPwd="", operatorUserId="",
                                            validCode=""))}


def login(cfg, link=None, *, logout=False):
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
        if cfg.get("source_ip") and not logout:
            if not link:
                conn.connect()
            if conn.sock.getsockname()[0] != cfg["source_ip"]:
                return False, "认证期间线路发生变化，未提交登录"
        method = "logout" if logout else "login"
        conn.request("POST", "/eportal/InterFace.do?method=" + method,
                     cfg["login_payload"].encode("utf-8"), headers)
        response = conn.getresponse()
        debug.info("%s HTTP %d", "注销" if logout else "认证", response.status)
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
        if any(word in message for word in ("密码错误", "用户名或密码", "账号或密码", "密码不正确")):
            return False, "认证被拒：请核对账号和密码，注意大小写"
        if "锁定" in message:
            return False, "认证被拒：账号已锁定，请稍后再试或联系校园网服务台"
        if "过期" in message or "到期" in message:
            return False, "认证被拒：账号或服务已到期"
        if not isinstance(result, dict) or not result.get("result"):
            return False, "认证服务响应格式异常"
        return False, "认证被拒：学校未明确说明原因，请检查账号、密码和服务权限"
    except (OSError, ValueError, http.client.HTTPException):
        return False, "认证服务不可用或响应格式异常"
    finally:
        if conn:
            conn.close()


def check(test=False, session=None):
    with exclusive():
        cfg = read_config()
        if cfg.get("mode") == "unconfigured":
            return False, "未配置，请按 [4] 配置登录"
        if session is not None and session.profile != cfg.get("key"):
            session.profile = cfg.get("key")
            session.declined = session.opened = False
            session.retry_at = 0
        local = cfg.get("mode") == "shunet"
        link = interface_link(cfg) if local else None
        if local and not link:
            return False, "未接入已绑定的校园网线路，未发送登录信息"
        secret = None
        reconnect_test = test and cfg.get("mode") == "keychain"
        fast = session is not None and bool(session.fast_until) and cfg.get("mode") == "keychain"
        if reconnect_test:
            # Hold the login lock through logout, authentication and verification.
            secret = read_secret(cfg)
            print("[1/3] 钥匙串凭据可读。正在检查校园网状态…", flush=True)
            query = prepare()
            if query is None:
                return False, "已取消测试，未注销当前连接"
            state = AUTH
            print("[2/3] 已确认需要认证，正在用钥匙串凭据重连…", flush=True)
        elif fast:
            started = time.monotonic()
            state, query = session.probes.detect(session.channel)
            debug.info("并行探测结束，耗时 %.0f ms", (time.monotonic() - started) * 1000)
        elif local:
            state, query = detect(link)
        elif session is not None and session.channel is not None and cfg.get("mode") == "keychain":
            state, query = session.probes.detect(session.channel, normal=True)
        else:
            state, query = detect() if cfg.get("mode") == "keychain" else (network(), "")
        if session is not None:
            debug.info("检测结果 %s", state)
            if fast and (state == PORTAL_ONLY or (state == AUTH and not query)) and session.try_dismiss():
                return False, "网络连接异常，正在复查"
            if state in (UNKNOWN, PORTAL_ONLY) and session.outage is None and not session.fast_until:
                debug.info("3 秒后复查网络连接和校园网认证状态")
                if session.channel is None:
                    time.sleep(3)
                elif select.select([session.channel], [], [], 3)[0]:
                    raise ProbeInterrupted
                state, query = (session.probes.detect(session.channel, normal=True)
                                if session.channel is not None and not local else detect(link))
                debug.info("复查结果 %s", state)
            if state in (UNKNOWN, PORTAL_ONLY):
                now = time.monotonic()
                if session.outage is None:
                    session.outage = now
                    session.warned = False
                return False, "网络连接异常，正在复查"
            if state == AUTH:
                session.outage = None
        if state == ONLINE:
            if session is not None:
                session.opened = session.dismissed = False
                session.retry_at = 0
                session.declined = False
            if test and cfg.get("mode") not in ("safari", "shunet"):
                if not portal_account():
                    return False, "未确认校园网在线账号，未提交测试"
                result = login(credentials(cfg, ""))
                record_auth(*result)
                return result
            return (False, "已联网，本次未验证配置") if test else (True, ONLINE)
        if test and state == PORTAL_ONLY and cfg.get("mode") not in ("safari", "shunet"):
            if portal_account():
                result = login(credentials(cfg, ""))
                record_auth(*result)
                return result
        if state == UNKNOWN:
            return False, "网络检测失败，请检查校园网连接"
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
        # Background and non-interactive checks require explicit trust.
        # Manual tests and account setup have their own user confirmation.
        automatic = not test and not local
        if automatic:
            active = trusted.current()
            if not trusted.allowed(active):
                return False, "未信任当前网络，已跳过自动认证。请在偏好设置中确认"
            if active["ip"] != portal_source():
                # A tunnel may handle private destinations. Pin only the campus
                # portal to the trusted interface, leaving Internet probes alone.
                link = interface_link(dict(interface=active["device"], router=active["router"],
                                           subnet=active["ip"] + "/32"))
                if not link or link != (active["device"], active["ip"]):
                    return False, "校园网线路已变化，已暂停自动认证"
                if trusted.current() != active:
                    return False, "网络已改变，已取消自动认证"
            debug.info("可信校园网线路校验通过")
        cfg = credentials(cfg, query, secret, link=link if automatic else None,
                          probes=session.probes if fast else None)
        if automatic:
            if active != trusted.current() or not trusted.allowed(active):
                return False, "网络已改变，已取消自动认证"
            if session is not None and session.channel is not None and select.select([session.channel], [], [], 0)[0]:
                raise ProbeInterrupted
            cfg = dict(cfg, source_ip=active["ip"])
        if local:
            cfg = local_config(query, link)
        if session is not None:
            session.signal_native(b"b" if session.dismissed else b"B")
            session.started = time.monotonic()
            if session.wake_at is not None:
                debug.info("从唤醒通知到提交认证 %.0f ms", (session.started - session.wake_at) * 1000)
            session.retry_at = session.started + 90
            session.attempted = True
            logger.info("校园网需要认证，正在自动重连")
        else:
            debug.info("手动登录请求")
        request_time = time.monotonic()
        ok, message = login(cfg, link)
        debug.info("认证请求结束，耗时 %.0f ms", (time.monotonic() - request_time) * 1000)
        record_auth(ok, message)
        if session is not None:
            session.result = ok
            debug.info("自动认证结果 %s", message)
        if reconnect_test:
            if not ok:
                return False, "重连测试未通过：" + message
            print("[3/3] 校园网认证成功，正在检测网络连接…", flush=True)
        if not ok and "已在线" not in message:
            if session is not None and message.startswith("认证被拒"):
                session.declined = True
            return False, message
        parallel = session is not None and automatic and cfg.get("source_ip")
        verify_start = time.monotonic()
        for delay in (0, 0.3, 0.8, 1.8, 3.5, 6):
            if delay and time.monotonic() - verify_start > 6:
                break
            remaining = verify_start + delay - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            if parallel:
                restored = session.probes.detect(verify=True)[0] == ONLINE
            else:
                restored = detect(link)[0] == ONLINE if local else network() == ONLINE
            if restored:
                if parallel and (trusted.current() != active or not trusted.allowed(active)):
                    return False, "认证后线路已改变，已取消本次联网确认"
                debug.info("联网验证通过，耗时 %.0f ms", (time.monotonic() - verify_start) * 1000)
                if session is not None:
                    session.retry_at = 0
                if not ok:
                    return not test, "当前已联网，未验证本次登录"
                if reconnect_test:
                    return True, "重连测试通过：钥匙串登录成功，网络已恢复"
                return True, "登录成功，网络已恢复"
        return False, "尚未确认网络恢复，将继续检测" if session is not None else "尚未确认网络恢复"


def daily_stats(path):
    today = time.strftime("%Y-%m-%d")
    try:
        data = json.loads(path.read_text())
        if (isinstance(data, dict) and data.get("date") == today and
                all(type(data.get(k)) is int and data[k] >= 0 for k in ("success", "failure", "ms"))):
            return data
    except (OSError, ValueError):
        pass
    return dict(date=today, success=0, failure=0, ms=0)


def count_attempt(success, elapsed):
    path = LOG.with_name("today.json")
    data = daily_stats(path)
    data["success" if success else "failure"] += 1
    if success:
        data["ms"] += round(elapsed * 1000)
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as out:
            json.dump(data, out)
        try:
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)
    except OSError:
        debug.info("今日概览写入失败")


def monitor(session):
    session.started = session.result = None
    try:
        ok, message = check(session=session)
    except ProbeInterrupted:
        debug.info("网络状态已更新，丢弃本轮探测")
        return
    except ValueError as error:
        if str(error).startswith("正在配置或登录"):
            debug.info("账号操作占用登录锁，本轮跳过")
            return
        ok, message = False, str(error)
    total = ""
    if session.wake_at is not None:
        since = time.monotonic() - session.wake_at
        if ok and since <= 120:
            total = "，唤醒后用时 %.1f 秒" % since
            debug.info("从收到唤醒通知到确认联网 %.0f ms", since * 1000)
        if ok or since > 120 or session.declined:
            session.wake_at = None
    if ok:
        session.dismissed = False
    if ok or session.started is not None or session.declined:
        session.fast_until = 0
    if session.started is not None:
        elapsed = time.monotonic() - session.started
        success = ok and session.result is True
        count_attempt(success, elapsed)
        if success:
            session.signal_native(b"S")
            logger.info("自动重连成功，耗时 %.1f 秒%s", elapsed, total)
        elif ok:
            logger.info("网络已恢复，校园网返回账号已在线，本次重连验证失败")
        elif session.result:
            logger.info("自动重连失败，%s", message)
        elif session.declined:
            logger.info("自动重连失败，%s。已暂停重试，请检查账号管理", message)
        else:
            logger.info("自动重连失败，%s", message)
        session.event = ONLINE if ok else "attempt"
        session.attempted = not ok
        return
    if ok:
        if session.event != ONLINE:
            if session.outage is not None and not session.attempted:
                logger.info("网络自行恢复，无需重新登录%s", total)
            else:
                logger.info(("网络连接正常" if session.event is None else "网络已恢复") + total)
        session.event = ONLINE
        session.outage = None
        session.attempted = False
        return
    if (session.declined and message.startswith("认证未通过")) or message.startswith("等待网络恢复"):
        debug.info("%s", message)
        return
    if session.outage is not None and message.startswith("网络连接异常"):
        if time.monotonic() - session.outage >= 60 and not session.warned:
            logger.info("网络持续异常，请检查网线或 Wi-Fi 连接")
            session.warned = True
    if message != session.event:
        logger.info("%s", message)
        session.event = message


def wait_event(channel, interval):
    if channel is None:
        time.sleep(interval)
        return b""
    if select.select([channel], [], [], interval)[0]:
        events = channel.recv(4096)
        if events:
            return events
        logger.warning("事件监听已停止，继续定时检测")
    return b""


def wait_for_check(channel, interval, session):
    now = time.monotonic()
    if session.fast_until > now and session.fast_start is not None:
        elapsed = now - session.fast_start
        # Offsets are relative to the event, not the end of the last HTTP request.
        for offset in (0.5, 1, 2, 3, 5, 8, 12, 15):
            if offset > elapsed:
                interval = min(interval, offset - elapsed)
                break
    else:
        session.fast_until = 0
    events = wait_event(channel, interval)
    if b"N" in events and not session.declined:
        session.retry_at = 0
    if events:
        if not session.declined:
            session.fast_start = time.monotonic()
            session.fast_until = session.fast_start + 15
            if b"W" in events and (session.wake_at is None or session.fast_start - session.wake_at > 15):
                session.wake_at = session.fast_start
        debug.info("收到%s通知，立即复查", "唤醒" if b"W" in events else "网络变化")


def main(action):
    os.umask(0o077)
    cfg = read_config()
    if cfg.get("mode") == "shunet" and action == "validate":
        local_login()
    if action == "validate":
        if cfg.get("mode") == "unconfigured":
            raise ValueError("请按 [4] 配置登录")
        if cfg.get("mode") == "keychain":
            read_secret(cfg)
        return 0
    init_log(cfg["max_log_days"] if action == "run" else None)
    if action in ("check", "test"):
        try:
            ok, message = check(action == "test")
        except ValueError as exc:
            debug.info("手动检测中止，%s", type(exc).__name__)
            raise
        debug.info("手动操作结果 %s", message)
        if message.startswith("校园网门户可达"):
            message = "网络检测失败，校园网没有要求重新登录"
        logger.info("%s：%s", "测试登录" if action == "test" else "手动检测", message)
        print(message)
        return 0 if ok else 1

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    interval = cfg["check_interval"]
    logger.info("自动守护已启动，检测间隔 %d 秒", interval)
    if cfg.get("mode") == "shunet":
        try:
            local_login()
            debug.info("已核对本机登录配置")
        except ValueError as exc:
            logger.info("%s", exc)
    session = MonitorSession()
    channel = None
    if os.environ.get("NETMASTER_DAEMON") == "1" and len(sys.argv) == 3:
        channel = socket.socket(fileno=int(sys.argv[2]))
    else:
        logger.warning("事件监听不可用，继续定时检测")
    session.channel = channel
    if channel is not None:
        (ROOT / ".ready").write_text(str(os.getpid()))
    day = time.localtime().tm_yday
    try:
        while True:
            monitor(session)
            try:
                updated = read_config()
                interval = updated["check_interval"]
                cfg["max_log_days"] = updated["max_log_days"]
            except ValueError:
                pass
            wait_for_check(channel, interval, session)
            today = time.localtime().tm_yday
            if today != day:
                prune_logs(cfg["max_log_days"])
                day = today
    finally:
        if channel is not None:
            channel.close()
        logger.info("自动守护已停止")


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "run"))
    except (KeyboardInterrupt, EOFError):
        sys.exit("已取消")
    except ValueError as error:
        sys.exit(str(error))

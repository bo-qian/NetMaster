#!/usr/bin/env python3
"""NetMaster macOS — 终端面板。"""
import os
import select
import re
import termios
import tty
import trusted
import sys
import shutil
import subprocess
import time
import unicodedata
from collections import deque
from urllib.parse import parse_qs

from netmaster_daemon import daily_stats, profile_status, portal_account, read_secret, ROOT, LOG, ONLINE, detect, interface_link, network, read_config

CTL = str(ROOT / "ctl.sh")
AUTHOR_URL = "https://github.com/bo-qian"
REPO_URL = AUTHOR_URL + "/NetMaster"
LINKS = {"g": ("项目仓库", REPO_URL), "a": ("作者主页", AUTHOR_URL)}

C_RESET = "\033[0m"
C_BOLD = "\033[1m"
C_SECONDARY = "\033[38;5;250m"
C_DISABLED = "\033[38;5;248m"
C_RED = "\033[31m"
C_GREEN = "\033[38;5;114m"
C_YELLOW = "\033[33m"
C_BLUE = "\033[34m"
C_CYAN = "\033[36m"
C_BG_BLACK = "\033[40m"


def clear():
    print("\033[2J\033[H", end="")


def display_width(s: str) -> int:
    """计算字符串的终端显示宽度，CJK 字符和中文标点算 2 列"""
    w = 0
    for c in s:
        w += 2 if unicodedata.east_asian_width(c) in ('W', 'F') else 1
    return w


# Two vertical pixels per cell keep the mark aligned with the six-row wordmark.
LOGO = (
    "        ▄▄▄▄██",
    "   ▄██████▀▀  ",
    "  ██████▄▄    ",
    "     ▀▀█████▄ ",
    "  ▄▄▄██████▀  ",
    "██▀▀▀▀▀       ",
)


def banner():
    """NetMaster 彩色 ASCII 艺术字 banner"""

    size = shutil.get_terminal_size()
    columns, rows = size.columns or 80, size.lines or 24
    if columns < 9:
        print("NETMASTER"[:columns])
        return
    letters = {
        'N': [
            "███╗    ██╗",
            "████╗   ██║",
            "██╔██╗  ██║",
            "██║╚██╗ ██║",
            "██║ ╚██╗██║",
            "╚═╝   ╚═══╝",
        ],
        'E': [
            "███████╗ ",
            "██╔════╝ ",
            "█████╗   ",
            "██╔══╝   ",
            "███████╗ ",
            "╚══════╝ ",
        ],
        'T': [
            "████████╗",
            "╚══██╔══╝",
            "   ██║   ",
            "   ██║   ",
            "   ██║   ",
            "   ╚═╝   ",
        ],
        'M': [
            "███╗   ███╗",
            "████╗ ████║",
            "██╔████╔██║",
            "██║╚██╔╝██║",
            "██║ ╚═╝ ██║",
            "╚═╝     ╚═╝",
        ],
        'A': [
            " █████╗  ",
            "██╔══██╗ ",
            "███████║ ",
            "██╔══██║ ",
            "██║  ██║ ",
            "╚═╝  ╚═╝ ",
        ],
        'S': [
            " ██████╗ ",
            "██╔════╝ ",
            "╚█████╗  ",
            " ╚═══██╗ ",
            "██████╔╝ ",
            "╚═════╝  ",
        ],
        'R': [
            "██████╗  ",
            "██╔══██╗ ",
            "██████╔╝ ",
            "██╔══██╗ ",
            "██║  ██║ ",
            "╚═╝  ╚═╝ ",
        ],
    }

    name = "NETMASTER"
    height = 6
    gap = "  "
    colors = [196, 202, 208, 214, 220, 226, 190, 154, 118]

    available = columns - 4
    logo_width = len(LOGO[0]) + 4
    minimum = sum(max(len(line.rstrip()) for line in letters[ch]) for ch in name)
    if available >= minimum + 8 + logo_width:
        available -= logo_width
    else:
        logo_width = 0
    total_content = sum(len(letters[ch][0]) for ch in name) + 16
    if available < total_content:
        widths = {ch: max(len(line.rstrip()) for line in lines) for ch, lines in letters.items()}
        letters = {ch: [line.rstrip().ljust(widths[ch]) for line in lines] for ch, lines in letters.items()}
        gap = " " if available >= sum(widths[ch] for ch in name) + 8 else ""
        if available < sum(widths[ch] for ch in name) + len(gap) * 8:
            glyphs = {
                "N": (17, 25, 21, 19, 17), "E": (31, 16, 30, 16, 31),
                "T": (31, 4, 4, 4, 4), "M": (17, 27, 21, 17, 17),
                "A": (14, 17, 31, 17, 17), "S": (15, 16, 14, 1, 30),
                "R": (30, 17, 30, 18, 17),
            }
            height = 5
            letters = {ch: ["".join("█" if bits & (16 >> i) else " "
                                     for i in range(5)) for bits in glyphs[ch]] for ch in glyphs}
            gap = "  " if available >= 61 else " "
    per_line = len(name) if height == 6 else max(1, (available + len(gap)) // (5 + len(gap)))
    lines = []
    for start in range(0, len(name), per_line):
        indices = range(start, min(start + per_line, len(name)))
        for row in range(height):
            text = gap.join(f"\033[38;5;{colors[i]};1m{letters[name[i]][row]}{C_RESET}" for i in indices)
            width = len(gap.join(letters[name[i]][row] for i in indices))
            lines.append((text, width))
    subtitle = "Campus Network Auto-Guardian"
    content = max(width for _, width in lines)
    if logo_width:
        lines = [(f"\033[38;5;33m{mark}{C_RESET}    {text}", width + logo_width)
                 for mark, (text, width) in zip(LOGO, lines)]
        content += logo_width
    inner = min(columns - 2, content + 6)
    margin = " " * max(0, (columns - inner - 2) // 2)
    border = f"{C_BOLD}{C_CYAN}"
    edge = border + "║" + C_RESET
    print(f"{margin}{border}╔{'═' * inner}╗{C_RESET}")
    if rows >= 30:
        lines.insert(0, ("", 0))
        lines.append(("", 0))
    bottom = "═" * inner
    if inner >= len(subtitle) + 8:
        left = (inner - len(subtitle) - 4) // 2
        right = inner - len(subtitle) - 4 - left
        bottom = f"{'═' * left}  {C_RESET}{C_BOLD}{subtitle}{C_RESET}{border}  {'═' * right}"
    for text, width in lines:
        left = (inner - width) // 2
        print(f"{margin}{edge}{' ' * left}{text}{' ' * (inner - width - left)}{edge}")
    print(f"{margin}{border}╚{bottom}╝{C_RESET}")


def account():
    try:
        config = read_config()
    except ValueError as exc:
        return str(exc)
    if config.get("mode") == "unconfigured":
        return "未配置 · 按 [4] 配置登录"
    if config.get("mode") == "keychain":
        return "钥匙串 · 校园网自动登录"
    if config.get("mode") == "safari":
        return "Safari 网页登录"
    if config.get("mode") == "shunet":
        return "本机脚本 · 校园网自动登录"
    uid = parse_qs(config["login_payload"])["userId"][0]
    return uid[:2] + "****" + uid[-2:] if len(uid) > 4 and uid.isalnum() else "****"


def connection_status():
    try:
        config = read_config()
    except ValueError:
        return network()
    if config.get("mode") != "shunet":
        return network()
    link = interface_link(config)
    return detect(link)[0] if link else "未接入已绑定的校园网线路"


def identity(state, profile=None):
    if state == ONLINE:
        current = portal_account()
        if current:
            return "在线账号", current
    if profile is not None:
        return "配置账号", profile.user or "未获取"
    try:
        cfg = read_config()
        if cfg.get("mode") == "keychain":
            cfg = read_secret(cfg)
        if "user" in cfg:
            return "配置账号", cfg["user"]
        if "login_payload" in cfg:
            return "配置账号", parse_qs(cfg["login_payload"])["userId"][0]
    except (ValueError, OSError, KeyError):
        return "配置账号", "暂不可读"
    return "校园账号", "未获取"


def fit(text, width):
    clean = "".join(c for c in text if c.isprintable())
    if display_width(clean) <= width:
        return clean
    used = 0
    for i, char in enumerate(clean):
        used += display_width(char)
        if used >= width:
            return clean[:i] + "…"
    return clean


def panel_width():
    return min(78, max(20, (shutil.get_terminal_size().columns or 80) - 4))


def divider():
    print(f"  {C_DISABLED}{'─' * panel_width()}{C_RESET}")


def page(title):
    clear()
    print(f"  {C_CYAN}{C_BOLD}NetMaster{C_RESET}  {C_SECONDARY}/{C_RESET}  {C_BOLD}{title}{C_RESET}")
    divider()


def section(title, detail="", color=C_SECONDARY):
    remaining = panel_width() - display_width(title) - 3
    info = f"   {color}{fit(detail, remaining)}{C_RESET}" if detail and remaining > 3 else ""
    print(f"\n  {C_BOLD}{title}{C_RESET}{info}")


def option(key, label, hint="", color=C_CYAN):
    pad = " " * max(2, 16 - display_width(label))
    remaining = panel_width() - 20
    info = f"{pad}{C_SECONDARY}{fit(hint, remaining)}{C_RESET}" if hint and remaining >= 8 else ""
    print(f"  {color}{C_BOLD}[{key}]{C_RESET} {label}{info}")


def prompt(label="选择"):
    return input(f"\n  {C_CYAN}{C_BOLD}›{C_RESET} {label}  ").strip()


def back():
    print()
    divider()
    option("q", "返回主页", color=C_YELLOW)
    return prompt().lower()


def log_text(line):
    # 仅转换历史日志的显示文字，不改写文件。
    return line.replace("外网探测", "网络检测").replace("外网", "网络")


def log_row(line, width):
    line = log_text(line)
    stamp, sep, body = fit(line.rstrip(), width).partition("] ")
    if not sep:
        return "  " + stamp
    tone = ""
    if any(word in body for word in ("失败", "被拒", "未通过", "暂停重试")):
        tone = "\033[38;5;210m"
    elif any(word in body for word in ("已恢复", "自行恢复", "连接正常", "成功", "已联网", "测试通过")):
        tone = C_GREEN
    elif "正在自动重连" in body:
        tone = C_CYAN
    elif "断网" in body or "异常" in body:
        tone = C_YELLOW
    return f"  {C_SECONDARY}{stamp}{sep}{C_RESET}{tone}{body}" + (C_RESET if tone else "")


def draw_links():
    columns = shutil.get_terminal_size().columns or 80
    for key, (title, url) in LINKS.items():
        label = url if key == "g" else "Bo Qian  " + url
        if display_width(label) + 14 >= columns:
            label = "bo-qian/NetMaster" if key == "g" else "Bo Qian (@bo-qian)"
        link = f"\033]8;;{url}\033\\{label}\033]8;;\033\\"
        print(f"  {title}    {C_CYAN}\033[4m{link}{C_RESET}")


def draw_status():
    status = subprocess.run([CTL, "status"], capture_output=True, text=True)
    state = connection_status()
    profile = profile_status()
    title, name = identity(state, profile)
    width = max(8, (shutil.get_terminal_size().columns or 80) - 16)
    if shutil.get_terminal_size().lines >= 28:
        print()
    tone = C_GREEN if profile.state == "已配置" else C_YELLOW
    print(f"  {C_BOLD}系统状态{C_RESET}    {tone}{profile.state}{C_RESET}")

    def row(label, value, color=""):
        print(f"  {label}    {color}{fit(value, width)}{C_RESET}")

    row(title, name, C_BOLD + C_CYAN)
    row("网络连接", state, C_GREEN if state == ONLINE else C_YELLOW)
    row("登录方式", profile.storage or "按 [4] 配置登录")
    if profile.storage == "macOS 钥匙串" and not trusted.allowed(trusted.current()):
        row("自动认证", "当前网络未信任 · 按 [5] → [6]", C_YELLOW)
    for line in status.stdout.splitlines():
        color = C_GREEN if "运行中" in line or "已启用" in line else C_YELLOW
        if line.startswith("守护"):
            row("后台守护", line[2:].lstrip("，"), color)
        elif line.startswith("登录启动"):
            row("登录启动", line[4:], color)
    draw_links()
    if shutil.get_terminal_size().lines >= 28:
        print()
    print(f"  {C_BOLD}最近日志{C_RESET}  {C_CYAN}实时更新{C_RESET}")
    return profile, status.stdout


def recent_logs():
    try:
        with LOG.open(encoding="utf-8", errors="replace") as stream:
            lines = list(deque(stream, 3))
    except OSError:
        lines = []
    width = max(8, (shutil.get_terminal_size().columns or 80) - 3)
    rows = []
    for line in lines or ["暂无日志"]:
        rows.append(log_row(line, width))
    return rows + [""] * (3 - len(rows))


def log_stamp():
    try:
        info = LOG.stat()
        return info.st_ino, info.st_mtime_ns, info.st_size
    except OSError:
        return None


def click_target(x, y, prompt_row, menu_rows, size):
    # The two links precede the optional spacer, log heading, three logs and menu.
    first = prompt_row - menu_rows - 6 - int(size.lines >= 28)
    if size.columns < 52 or not 1 <= y <= size.lines:
        return ""
    for offset, (key, (_, url)) in enumerate(LINKS.items()):
        width = len(url) + (9 if key == "a" else 0)
        if y == first + offset and 15 <= x < 15 + width:
            return key
    return ""


def read_action(menu_rows, stamp):
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return prompt()
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    size = shutil.get_terminal_size()
    prompt_row = None
    value = ""
    pending = b""
    try:
        tty.setcbreak(fd)
        print(f"  {C_CYAN}›{C_RESET}  \033[?1000h\033[?1006h\033[6n", end="", flush=True)
        while True:
            if shutil.get_terminal_size() != size:
                return ""
            if not select.select([fd], [], [], 0.5)[0]:
                updated = log_stamp()
                if updated != stamp:
                    stamp = updated
                    block = "\r\n".join("\033[2K" + line for line in recent_logs())
                    print(f"\0337\033[{menu_rows + 3}A\r{block}\0338", end="", flush=True)
                continue
            chunk = os.read(fd, 128)
            if not chunk:
                raise EOFError
            for byte in chunk:
                if pending or byte == 27:
                    pending += bytes([byte])
                    if pending == b"\033" or pending == b"\033[":
                        continue
                    if pending.startswith(b"\033[M"):
                        if len(pending) < 6:
                            continue
                        if pending[3] == 32 and prompt_row:
                            key = click_target(pending[4]-32, pending[5]-32, prompt_row, menu_rows, size)
                            if key:
                                subprocess.run(["/usr/bin/open", LINKS[key][1]], stdin=subprocess.DEVNULL)
                        pending = b""
                        continue
                    if len(pending) < 48 and byte in b"0123456789;<":
                        continue
                    report = re.fullmatch(rb"\x1b\[(\d+);\d+R", pending)
                    click = re.fullmatch(rb"\x1b\[<0;(\d+);(\d+)M", pending)
                    pending = b""
                    if report:
                        prompt_row = int(report[1])
                    elif click and prompt_row:
                        key = click_target(int(click[1]), int(click[2]), prompt_row, menu_rows, size)
                        if key:
                            subprocess.run(["/usr/bin/open", LINKS[key][1]], stdin=subprocess.DEVNULL)
                    continue
                if byte in (10, 13):
                    return value
                if byte == 4:
                    raise EOFError
                if byte in (8, 127) and value:
                    value = ""
                    print("\b \b", end="", flush=True)
                elif not value and chr(byte).lower() in "12345qga":
                    value = chr(byte)
                    print(value, end="", flush=True)
    finally:
        print("\033[?1006l\033[?1000l", flush=True)
        termios.tcsetattr(fd, termios.TCSANOW, saved)


def disabled_actions(profile, status):
    disabled = {}
    if profile.state != "已配置":
        reason = profile.reason or "尚未配置自动重连"
        disabled["2"] = reason + "，请按 [4] 管理账号"
    return disabled


def manage_trust():
    from capture_payload import confirm
    from netmaster_daemon import exclusive
    while True:
        page("可信网络")
        active = trusted.current()
        try:
            items = trusted.entries()
            section("当前网络", "已信任" if trusted.allowed(active) else "未信任")
            print("  " + fit(trusted.label(active) if active else "请检查网络和定位权限", panel_width()))
            section("允许自动认证", f"{len(items)} 条")
            for i, item in enumerate(items, 1):
                print("  " + fit(f"{i}. {trusted.label(item)}", panel_width()))
            section("管理")
            option("1", "信任当前网络", "仅在确认是校园网时添加")
            option("2", "移除网络", "保留账号及当前连接")
            choice = back()
            if choice in ("q", ""):
                return
            if choice == "1" and active:
                if confirm("校园网使用 HTTP。确认这是可信校园网并允许自动登录？"):
                    with exclusive():
                        trusted.add(active)
            elif choice == "2" and items:
                i = prompt("要移除的编号")
                if i.isdecimal() and len(i) <= 5 and 1 <= int(i) <= len(items):
                    with exclusive():
                        updated = trusted.entries()
                        updated.remove(items[int(i)-1])
                        trusted.save(updated)
            elif choice == "1":
                prompt("未读到网络名称，请在权限管理中检查定位服务。按 Enter 返回")
        except (OSError, ValueError):
            prompt("无法更新可信网络，请检查列表或稍后重试。按 Enter 返回")
            return


def permissions():
    pages = {"1": "com.apple.Notifications-Settings.extension?id=io.github.bo-qian.NetMaster.daemon",
             "2": "com.apple.preference.security?Privacy_LocationServices",
             "3": "com.apple.preference.security?Privacy_Accessibility"}
    while True:
        page("权限管理")
        info = dict(re.findall(r"(\w+)=(\w+)", trusted.query("--access")))
        profile = profile_status()
        section("钥匙串", ("可读取" if profile.user else "请检查账号") if profile.storage == "macOS 钥匙串" else "未使用")
        section("系统设置", "按数字打开对应页面")
        option("1", "连接通知", {"2": "已允许", "1": "已关闭", "0": "尚未请求"}.get(info.get("notifications"), "待检查"))
        option("2", "Wi-Fi 名称", "可读取" if info.get("ssid") == "true" else "未读取，有线连接无需定位")
        option("3", "认证窗口控制", "已有授权，请核对范围" if info.get("accessibility") == "true" else "未授权，仅影响关窗")
        print("  " + fit("只需允许控制 Captive Network Assistant。", panel_width()))
        option("r", "重新检测")
        choice = back()
        if choice in ("q", ""):
            return
        if choice in pages:
            subprocess.run(["/usr/bin/open", "x-apple.systempreferences:" + pages[choice]])
            prompt("设置后按 Enter 重新检测")


def welcome():
    marker = ROOT / ".guided"
    if marker.exists() or not sys.stdin.isatty():
        return
    while True:
        page("首次使用")
        section("设置校园网自动认证")
        option("1", "确认网络", "仅信任自己的校园网线路")
        option("2", "账号管理", "登录验证或先保存到钥匙串")
        option("3", "权限管理", "通知与自动关窗可选")
        option("q", "进入主页", "以后可从偏好设置管理可信网络")
        choice = prompt()
        if choice in ("q", ""):
            marker.touch(mode=0o600)
            return
        if choice == "1":
            manage_trust()
        elif choice == "2":
            subprocess.run([CTL, "configure", "--panel"])
        elif choice == "3":
            permissions()


def preferences():
    from capture_payload import save, confirm
    from netmaster_daemon import exclusive
    status = subprocess.run([CTL, "status"], capture_output=True, text=True).stdout
    enabled = "登录启动已启用" in status
    try:
        cfg = read_config()
    except ValueError:
        cfg = {"check_interval":20, "max_log_days":7}
    page("偏好设置")
    section("自动重连")
    option("1", "登录后启动", "已开启" if enabled else "已关闭")
    option("2", "检测间隔", f"{cfg['check_interval']} 秒")
    option("3", "日志保留", f"{cfg['max_log_days']} 天")
    section("维护")
    option("4", "重启守护", "仅重启当前会话")
    option("5", "恢复默认设置", "保留所有账号", C_YELLOW)
    section("网络与权限")
    option("6", "可信网络", "添加或移除校园网线路")
    option("7", "权限管理", "通知、定位与窗口控制")
    choice = back()
    if choice in ("q", ""):
        return "back"
    if choice in ("6", "7"):
        (manage_trust if choice == "6" else permissions)()
        return "back"
    if choice == "1":
        subprocess.run([CTL, "disable" if enabled else "enable"])
    elif choice == "4":
        if "守护运行中" in status:
            subprocess.run([CTL, "reload"])
        else:
            print("守护尚未运行，请从主菜单启动")
    elif choice in ("2", "3", "5"):
        if choice == "5":
            if not confirm("恢复 20 秒检测、7 天日志和关闭登录启动？保留所有账号"):
                return
            updates = {"check_interval": 20, "max_log_days": 7}
        else:
            field, limit = ("check_interval", 86400) if choice == "2" else ("max_log_days", 3650)
            raw = prompt(f"输入 1 到 {limit} 的整数")
            if not raw.isdecimal() or len(raw) > 5 or not 1 <= int(raw) <= limit:
                print("输入无效，设置未变")
                return
            updates = {field: int(raw)}
        try:
            with exclusive():
                save(dict(read_config(), **updates))
            if choice == "5" and subprocess.run([CTL, "disable"]).returncode:
                print("时间设置已恢复，登录启动未关闭")
                return
            print("设置已保存，守护将在下次检测时读取")
        except (OSError, ValueError) as error:
            print("无法保存设置", error)


def menu(profile, disabled, status):
    if "守护运行中" in status:
        primary = ("1", "暂停守护", "pause")
    elif profile.state == "已配置":
        primary = ("1", "启动守护", "resume")
    else:
        primary = ("1", "配置账号", "configure")
    items = [primary, ("2", "测试重连", "test"), ("3", "运行记录", "logs"),
             ("4", "账号管理", "configure"), ("5", "偏好设置", "preferences"),
             ("q", "退出", "quit")]
    width = (shutil.get_terminal_size().columns or 80) - 4
    cols = next(n for n in (6, 3, 2, 1) if n == 1 or n * 15 <= width)
    gap = " " * max(2, min(7, width // cols - 12))
    for index, (key, label, _) in enumerate(items):
        if index % cols == 0:
            print("  ", end="")
        color = C_YELLOW if key == "q" else C_CYAN
        if key in disabled:
            print(f"{C_DISABLED}[{key}] {label}{C_RESET}", end="")
        else:
            print(f"{color}{C_BOLD}[{key}]{C_RESET} {label}", end="")
        if (index + 1) % cols == 0 or index == len(items) - 1:
            print()
        else:
            print(gap, end="")
    return {k: a for k, _, a in items}, (len(items) + cols - 1) // cols


def show_summary():
    stats = daily_stats(LOG.with_name("today.json"))
    ok, failed = stats["success"], stats["failure"]
    avg = f"{stats['ms'] / ok / 1000:.1f} 秒" if ok else "—"
    section("今日概览")
    values = [
        ("自动重连", f"{ok + failed} 次", C_CYAN),
        ("平均耗时", avg, C_SECONDARY if not ok else C_BOLD),
        ("重连成功", f"{ok} 次", C_GREEN if ok else C_SECONDARY),
        ("重连失败", f"{failed} 次", C_YELLOW if failed else C_SECONDARY),
    ]
    width = max(display_width(value) for _, value, _ in values)
    columns = 2 if panel_width() >= 2 * (10 + width) + 5 else 1
    cells = []
    for label, value, color in values:
        pad = " " * (width - display_width(value))
        cells.append(f"{label}  {pad}{color}{value}{C_RESET}")
    for start in range(0, len(cells), columns):
        print("  " + "     ".join(cells[start:start + columns]))
    return len(cells) // columns


def do_logs():
    while True:
        page("运行记录")
        try:
            with LOG.open(encoding="utf-8", errors="replace") as stream:
                lines = [log_text(line) for line in stream]
        except OSError:
            lines = []
        summary_rows = show_summary()
        limit = min(10, max(2, (shutil.get_terminal_size().lines or 24) - 18 - summary_rows))
        section("最近记录", f"显示 {min(len(lines), limit)} 条  ·  共 {len(lines)} 条")
        for line in lines[-limit:]:
            print(log_row(line, (shutil.get_terminal_size().columns or 80) - 4))
        if not lines:
            print("  暂无记录，启动守护后会在这里显示。")
        section("查看方式")
        option("f", "实时追踪", "Ctrl+C 停止追踪")
        option("a", "完整日志", "按 q 结束浏览")
        option("g", "搜索记录", "默认搜索重连")
        option("d", "调试日志", "网络检测与校园网认证详情")
        choice = back()
        if choice in ("q", ""):
            return
        if choice == "f":
            try:
                subprocess.run([CTL, "logs"])
            except KeyboardInterrupt:
                pass
        elif choice == "a" and LOG.is_file():
            subprocess.run(["less"], input="".join(lines), text=True)
        elif choice == "d":
            path = LOG.with_name("debug.log")
            if path.is_file():
                subprocess.run(["less", "+G"], input=log_text(path.read_text(errors="replace")), text=True)
            else:
                prompt("暂无调试记录，按 Enter 返回")
        elif choice == "g":
            keyword = prompt("关键词（默认：重连）") or "重连"
            matches = [line for line in lines if keyword in line]
            page("搜索记录")
            section("匹配结果", f"{len(matches)} 条  ·  {keyword}")
            for line in matches:
                print(log_row(line, (shutil.get_terminal_size().columns or 80) - 4))
            prompt("按 Enter 返回运行记录")


def main():
    os.umask(0o077)
    welcome()
    while True:
        clear()
        banner()
        profile, status = draw_status()
        disabled = disabled_actions(profile, status)
        stamp = log_stamp()
        print(*recent_logs(), sep="\n")
        print()
        actions, rows = menu(profile, disabled, status)
        # Count the spacer for both log repainting and link hit testing.
        choice = read_action(rows + 1, stamp).strip().lower()
        if choice in LINKS:
            if subprocess.run(["/usr/bin/open", LINKS[choice][1]]).returncode:
                input("无法打开浏览器，按 Enter 返回")
            continue
        if choice in disabled:
            input(disabled[choice] + "。按 Enter 返回")
            continue
        action = actions.get(choice)
        if action == "quit":
            return
        if action == "logs":
            do_logs()
        elif action == "preferences":
            if preferences() != "back":
                prompt("按 Enter 返回主页")
        elif action:
            if action == "test":
                page("测试重连")
            command = [CTL, action]
            if action == "configure":
                command.append("--panel")
            if subprocess.run(command).returncode != 10:
                prompt("按 Enter 返回主页")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--format-log"]:
            for line in sys.stdin:
                print(log_text(line), end="", flush=True)
        else:
            main()
    except (EOFError, KeyboardInterrupt):
        print()

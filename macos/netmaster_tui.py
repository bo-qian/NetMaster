#!/usr/bin/env python3
"""NetMaster macOS — 六项终端操作。"""
import os
import select
import re
import termios
import tty
import sys
import shutil
import subprocess
import time
import unicodedata
from collections import deque
from urllib.parse import parse_qs

from netmaster_daemon import profile_status, portal_account, read_secret, ROOT, LOG, ONLINE, detect, interface_link, network, read_config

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


def banner():
    """NetMaster 彩色 ASCII 艺术字 banner"""

    size = shutil.get_terminal_size()
    columns, rows = size.columns or 80, size.lines or 24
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
    inner = min(columns - 2, content + 6)
    margin = " " * max(0, (columns - inner - 2) // 2)
    border = f"{C_BOLD}{C_CYAN}"
    edge = border + "║" + C_RESET
    print(f"{margin}{border}╔{'═' * inner}╗{C_RESET}")
    if rows >= 30:
        lines.insert(0, ("", 0))
        lines.append(("", 0))
    if len(subtitle) <= inner:
        lines.append((subtitle, len(subtitle)))
    for text, width in lines:
        left = (inner - width) // 2
        print(f"{margin}{edge}{' ' * left}{text}{' ' * (inner - width - left)}{edge}")
    print(f"{margin}{border}╚{'═' * inner}╝{C_RESET}")


def account():
    try:
        config = read_config()
    except ValueError as exc:
        return str(exc)
    if config.get("mode") == "unconfigured":
        return "未配置 · 按 [6] 配置登录"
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
    row("登录方式", profile.storage or "按 [6] 配置登录")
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
        stamp, sep, body = fit(line.rstrip(), width).partition("] ")
        rows.append(f"  {C_SECONDARY}{stamp}{sep}{C_RESET}{body}")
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
        return input("  >>> ")
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    size = shutil.get_terminal_size()
    prompt_row = None
    value = ""
    pending = b""
    try:
        tty.setcbreak(fd)
        print("  >>> \033[?1000h\033[?1006h\033[6n", end="", flush=True)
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
                elif not value and chr(byte).lower() in "123456qga":
                    value = chr(byte)
                    print(value, end="", flush=True)
    finally:
        print("\033[?1006l\033[?1000l", flush=True)
        termios.tcsetattr(fd, termios.TCSANOW, saved)


def disabled_actions(profile, status):
    running = "守护运行中" in status
    disabled = {}
    if running:
        disabled["1"] = "守护已在运行"
    else:
        disabled["3"] = "守护未运行，请按 [1] 启动"
        if "守护已加载" not in status and "登录启动已启用" not in status:
            disabled["2"] = "守护已停止"
    if profile.state != "已配置":
        reason = (profile.reason + "，请按 [6] 管理配置" if profile.reason
                  else "请先按 [6] 配置登录")
        for key in ("1", "3", "5"):
            disabled[key] = reason
    return disabled


def menu(profile, disabled):
    items = [
        ("1", "启动守护", "start"),
        ("2", "停止守护", "stop"),
        ("3", "重启守护", "restart"),
        ("4", "查看日志", "logs"),
        ("5", "重连测试", "test"),
        ("6", "配置登录" if profile.state == "未配置" else "管理配置", "configure"),
        ("q", "退出", "quit"),
    ]
    cols = max(1, min(7, ((shutil.get_terminal_size().columns or 80) - 3) // 14))
    for index, (key, label, _) in enumerate(items):
        if index % cols == 0:
            print("  ", end="")
        color = C_YELLOW if key == "q" else C_CYAN
        if key in disabled:
            print(f"{C_DISABLED}[{key}] {label}{C_RESET}  ", end="")
        else:
            print(f"{color}{C_BOLD}[{key}]{C_RESET} {label}  ", end="")
        if (index + 1) % cols == 0 or index == len(items) - 1:
            print()
    return {k: a for k, _, a in items}, (len(items) + cols - 1) // cols


def do_logs():
    LOG_FILE = str(LOG)

    # 日志文件不存在时只显示一次提示就返回
    if not os.path.exists(LOG_FILE):
        clear()
        title_text = "NetMaster · 日志查看器"
        title_dw = display_width(title_text)
        log_box_w = max(title_dw + 4, 50)
        print(f"{C_BOLD}{C_CYAN}")
        print("╔" + "═" * log_box_w + "╗")
        left_pad = (log_box_w - title_dw) // 2
        right_pad = log_box_w - title_dw - left_pad
        print("║" + " " * left_pad + title_text + " " * right_pad + "║")
        print("╚" + "═" * log_box_w + "╝")
        print(C_RESET)
        print(f"\n  {C_SECONDARY}日志文件: {LOG_FILE}{C_RESET}")
        print(f"\n  {C_YELLOW}⚠ 日志文件不存在，守护进程尚未运行{C_RESET}")
        print(f"  {C_SECONDARY}提示: 在主页按 [1] 启动守护进程即可开始记录{C_RESET}")
        print()
        input(f"\n  {C_SECONDARY}按 Enter 返回主页...{C_RESET}")
        return

    while True:
        clear()
        # 每次渲染时重新读取日志（tail -f / less 可能改变内容）
        size = os.path.getsize(LOG_FILE)
        with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
            all_lines = f.readlines()
        total = len(all_lines)

        title_text = "NetMaster · 日志查看器"
        title_dw = display_width(title_text)
        log_box_w = max(title_dw + 4, 50)

        print(f"{C_BOLD}{C_CYAN}")
        print("╔" + "═" * log_box_w + "╗")
        left_pad = (log_box_w - title_dw) // 2
        right_pad = log_box_w - title_dw - left_pad
        print("║" + " " * left_pad + title_text + " " * right_pad + "║")
        print("╚" + "═" * log_box_w + "╝")
        print(C_RESET)

        print(f"\n  {C_SECONDARY}日志文件: {LOG_FILE}{C_RESET}")
        print(f"  {C_SECONDARY}文件大小: {size} bytes  |  总行数: {total}{C_RESET}")

        if all_lines:
            print(f"\n  {C_BOLD}最近日志 (最后 10 行):{C_RESET}")
            for l in all_lines[-10:]:
                text = l.strip()[:110]
                if "登录成功" in text:
                    print(f"  {C_GREEN}{text}{C_RESET}")
                elif "断网" in text or "登录失败" in text or "登录错误" in text:
                    print(f"  {C_RED}{text}{C_RESET}")
                elif "网络已恢复" in text:
                    print(f"  {C_GREEN}{text}{C_RESET}")
                elif "守护进程启动" in text or "收到停止" in text:
                    print(f"  {C_YELLOW}{text}{C_RESET}")
                else:
                    print(f"  {C_SECONDARY}{text}{C_RESET}")

        # 选项菜单（循环显示，q 才退出）
        print(f"\n  {C_BOLD}可选操作:{C_RESET}")
        print(f"  {C_GREEN}{C_BOLD}[f]{C_RESET} 实时追踪 (tail -f)  ")
        print(f"  {C_GREEN}{C_BOLD}[a]{C_RESET} 查看全部日志 (less)  ")
        print(f"  {C_GREEN}{C_BOLD}[g]{C_RESET} 搜索断网记录    ")
        print(f"  {C_YELLOW}{C_BOLD}[q]{C_RESET} 返回主页")

        choice = input(f"\n  {C_BOLD}>>> {C_RESET}").strip()

        if choice == "f":
            print(f"\n  {C_GREEN}▶ 实时追踪中 (Ctrl+C 退出)...{C_RESET}\n")
            print(f"  {C_SECONDARY}{'─' * (log_box_w + 2)}{C_RESET}")
            try:
                subprocess.run([CTL, "logs"])
            except KeyboardInterrupt:
                print(f"\n  {C_SECONDARY}已停止追踪{C_RESET}")
                time.sleep(0.5)
        elif choice == "a":
            subprocess.run(["less", LOG_FILE])
        elif choice == "g":
            keyword = input(f"\n  {C_SECONDARY}搜索关键词 (回车=断网): {C_RESET}").strip() or "断网"
            print(f"\n  {C_BOLD}包含 \"{keyword}\" 的记录:{C_RESET}\n")
            count = 0
            for l in all_lines:
                if keyword in l:
                    print(f"  {C_RED}{l.strip()[:110]}{C_RESET}")
                    count += 1
            if count == 0:
                print(f"  {C_SECONDARY}未找到匹配记录{C_RESET}")
            print(f"\n  {C_SECONDARY}共 {count} 条{C_RESET}")
            input(f"\n  {C_SECONDARY}按 Enter 继续...{C_RESET}")
        elif choice == "q":
            break


def main():
    os.umask(0o077)
    while True:
        clear()
        banner()
        profile, status = draw_status()
        disabled = disabled_actions(profile, status)
        stamp = log_stamp()
        print(*recent_logs(), sep="\n")
        actions, rows = menu(profile, disabled)
        choice = read_action(rows, stamp).strip().lower()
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
        elif action:
            subprocess.run([CTL, action])
            input("按 Enter 返回")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print()

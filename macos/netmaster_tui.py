#!/usr/bin/env python3
"""NetMaster macOS — 六项终端操作。"""
import os
import shutil
import subprocess
import time
import unicodedata
from collections import deque
from urllib.parse import parse_qs

from netmaster_daemon import ROOT, LOG, ONLINE, detect, interface_link, network, read_config

CTL = str(ROOT / "ctl.sh")
REPO_URL = "https://github.com/bo-qian/NetMaster"

C_RESET = "\033[0m"
C_BOLD = "\033[1m"
C_DIM = "\033[2m"
C_RED = "\033[31m"
C_GREEN = "\033[32m"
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

    if shutil.get_terminal_size().columns < 92:
        print(f"{C_BOLD}{C_CYAN}NetMaster · macOS{C_RESET}")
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

    widths = {ch: len(letters[ch][0]) for ch in name}
    total_content = sum(widths[ch] for ch in name) + len(gap) * (len(name) - 1)

    pad_left = 3
    pad_right = 3
    box_inner = total_content + pad_left + pad_right

    _border = f"{C_BOLD}{C_CYAN}"
    print()
    print(f"{_border}╔{'═' * box_inner}╗{C_RESET}")
    print(f"{_border}║{' ' * box_inner}║{C_RESET}")

    for row in range(height):
        line = ""
        for i, ch in enumerate(name):
            c = colors[i]
            line += f"\033[38;5;{c};1m{letters[ch][row]}\033[0m"
            if i < len(name) - 1:
                line += gap
        print(f"{_border}║{C_RESET}{' ' * pad_left}{line}{' ' * pad_right}{_border}║{C_RESET}")

    print(f"{_border}║{' ' * box_inner}║{C_RESET}")

    subtitle = "Campus Network Auto-Guardian"
    sub_pad = (box_inner - len(subtitle)) // 2
    print(f"{_border}║{C_RESET}{' ' * sub_pad}{subtitle}{' ' * (box_inner - len(subtitle) - sub_pad)}{_border}║{C_RESET}")

    print(f"{_border}╚{'═' * box_inner}╝{C_RESET}")
    print()


def account():
    try:
        config = read_config()
    except ValueError as exc:
        return str(exc)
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


def draw_status():
    status = subprocess.run([CTL, "status"], capture_output=True, text=True)
    print(f"\n  {C_BOLD}系统状态{C_RESET}")
    for line in status.stdout.splitlines():
        color = C_GREEN if "运行中" in line or "已启用" in line else C_YELLOW
        print(f"  {color}{line}{C_RESET}")
    state = connection_status()
    print(f"  网络连接  {C_GREEN if state == ONLINE else C_YELLOW}{state}{C_RESET}")
    print(f"  登录方式  {account()}\n  {C_DIM}{REPO_URL}{C_RESET}")
    if LOG.is_file():
        with LOG.open(encoding="utf-8", errors="replace") as stream:
            for line in deque(stream, 3):
                print(f"  {C_DIM}{line.rstrip()}{C_RESET}")


def menu():
    items = [
        ("1", "启动守护", "start"),
        ("2", "停止守护", "stop"),
        ("3", "重启守护", "restart"),
        ("4", "查看日志", "logs"),
        ("5", "测试登录", "test"),
        ("6", "配置登录", "configure"),
        ("q", "退出", "quit"),
    ]
    print(f"\n  {C_BOLD}操作:{C_RESET}")
    for key, label, _ in items:
        c = C_GREEN if key.isdigit() else C_YELLOW
        print(f"  {c}{C_BOLD}[{key}]{C_RESET} {label}  ", end="")
    print("\n")
    return dict((k, a) for k, _, a in items)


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
        print(f"\n  {C_DIM}日志文件: {LOG_FILE}{C_RESET}")
        print(f"\n  {C_YELLOW}⚠ 日志文件不存在，守护进程尚未运行{C_RESET}")
        print(f"  {C_DIM}提示: 在主页按 [1] 启动守护进程即可开始记录{C_RESET}")
        print()
        input(f"\n  {C_DIM}按 Enter 返回主页...{C_RESET}")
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

        print(f"\n  {C_DIM}日志文件: {LOG_FILE}{C_RESET}")
        print(f"  {C_DIM}文件大小: {size} bytes  |  总行数: {total}{C_RESET}")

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
                    print(f"  {C_DIM}{text}{C_RESET}")

        # 选项菜单（循环显示，q 才退出）
        print(f"\n  {C_BOLD}可选操作:{C_RESET}")
        print(f"  {C_GREEN}{C_BOLD}[f]{C_RESET} 实时追踪 (tail -f)  ")
        print(f"  {C_GREEN}{C_BOLD}[a]{C_RESET} 查看全部日志 (less)  ")
        print(f"  {C_GREEN}{C_BOLD}[g]{C_RESET} 搜索断网记录    ")
        print(f"  {C_YELLOW}{C_BOLD}[q]{C_RESET} 返回主页")

        choice = input(f"\n  {C_BOLD}>>> {C_RESET}").strip()

        if choice == "f":
            print(f"\n  {C_GREEN}▶ 实时追踪中 (Ctrl+C 退出)...{C_RESET}\n")
            print(f"  {C_DIM}{'─' * (log_box_w + 2)}{C_RESET}")
            try:
                subprocess.run([CTL, "logs"])
            except KeyboardInterrupt:
                print(f"\n  {C_DIM}已停止追踪{C_RESET}")
                time.sleep(0.5)
        elif choice == "a":
            subprocess.run(["less", LOG_FILE])
        elif choice == "g":
            keyword = input(f"\n  {C_DIM}搜索关键词 (回车=断网): {C_RESET}").strip() or "断网"
            print(f"\n  {C_BOLD}包含 \"{keyword}\" 的记录:{C_RESET}\n")
            count = 0
            for l in all_lines:
                if keyword in l:
                    print(f"  {C_RED}{l.strip()[:110]}{C_RESET}")
                    count += 1
            if count == 0:
                print(f"  {C_DIM}未找到匹配记录{C_RESET}")
            print(f"\n  {C_DIM}共 {count} 条{C_RESET}")
            input(f"\n  {C_DIM}按 Enter 继续...{C_RESET}")
        elif choice == "q":
            break


def main():
    os.umask(0o077)
    while True:
        clear()
        banner()
        draw_status()
        actions = menu()
        action = actions.get(input("  >>> ").strip().lower())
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

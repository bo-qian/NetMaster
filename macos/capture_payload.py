#!/usr/bin/env python3
"""使用 Safari 登录校园网，或导入本人 Linux 配置。"""
import json
import os
import sys
import tempfile
from pathlib import Path

from netmaster_daemon import AUTH, CONFIG, ONLINE, ROOT, exclusive, network, open_safari, read_config


def configure_safari():
    state = network()
    if state == AUTH:
        open_safari()
        input("请在 Safari 中完成校园网登录，回到终端按 Enter 检测联网状态。")
        if network() != ONLINE:
            raise ValueError("未确认网络恢复，配置文件未更新")
        print("Safari 登录后已联网。")
    elif state == ONLINE:
        print("当前已联网，不会注销现有连接。")
    else:
        print("当前未检测到校园网门户，可以先保存 Safari 模式。")
    print("启用守护后，需要认证时自动打开 Safari。请在网页中完成登录。")
    try:
        previous = read_config()
    except ValueError:
        previous = {}
    return {"mode": "safari", "check_interval": previous.get("check_interval", 20),
            "max_log_days": previous.get("max_log_days", 7)}


def save(cfg):
    with tempfile.NamedTemporaryFile(dir=ROOT, mode="w", encoding="utf-8", delete=False) as f:
        tmp = Path(f.name)
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        read_config(tmp)
        os.replace(tmp, CONFIG)
    finally:
        tmp.unlink(missing_ok=True)


def configure():
    choice = input("[1] Safari 登录  [2] 导入 Linux 配置  [q] 取消\n>>> ").strip()
    if choice == "1":
        cfg = configure_safari()
    elif choice == "2":
        path = Path(input("本人 daemon_config.json 路径：").strip()).expanduser()
        cfg = read_config(path)
        if cfg.get("mode") in ("safari", "shunet"):
            raise ValueError("请选择包含登录信息的 Linux 配置")
        print("将保存到当前用户私有目录，文件内容未加密。")
    else:
        return
    if CONFIG.exists():
        try:
            current = read_config()
        except ValueError:
            current = {}
        if current.get("mode") == "shunet":
            print("替换后将取消本机脚本自动登录和当前校园网线路绑定。")
    if cfg and input("确认替换当前配置文件？[y/N] ").lower() == "y":
        save(cfg)
        print("已保存。按 [1] 启动守护，已在运行时可按 [3] 重启。")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        with exclusive():
            configure()
    except (KeyboardInterrupt, EOFError):
        sys.exit("已取消")
    except ValueError as error:
        sys.exit(str(error))
    except OSError:
        sys.exit("配置失败，请检查文件权限")

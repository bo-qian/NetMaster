#!/usr/bin/env python3
"""配置、验证并保存校园网登录方式。"""
import json
import subprocess
import time
import uuid

import netmaster_daemon as nm
import netmaster_tui as ui
import vault
import os
import sys
import tempfile
from pathlib import Path

from netmaster_daemon import CONFIG, ONLINE, ROOT, exclusive, network, read_config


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


def confirm(prompt):
    return ui.prompt(prompt + " [y/N]").lower() == "y"


def native_login(username="", *, save_only=False):
    command = [str(Path.home() / "Applications/NetMaster.app/Contents/MacOS/NetMasterLogin")]
    if save_only:
        command.append("--save-only")
    result = subprocess.run(command, input=username.encode(), stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    if result.returncode == 1:
        return None
    if result.returncode:
        raise ValueError("无法打开原生登录窗口，请检查 macOS 图形会话")
    try:
        data = json.loads(result.stdout)
        if (isinstance(data, dict) and type(data.get("save")) is bool
                and all(isinstance(data.get(k), str) and data[k] for k in ("user", "password"))):
            return data
    except ValueError:
        pass
    raise ValueError("登录窗口返回的数据无效")


def verify(candidate):
    ok, message = nm.login(candidate)
    nm.debug.info("账号验证结果 %s", message)
    if not ok:
        nm.logger.info("账号验证失败，%s", message)
        raise ValueError(message)
    for delay in (1, 2, 4):
        time.sleep(delay)
        if network() == ONLINE:
            print("认证成功，网络连接已恢复。")
            return
    nm.logger.info("账号验证失败，学校已接受登录，网络仍不可用")
    raise ValueError("学校已接受登录，但未确认网络恢复，旧配置已保留")


def replace_profile(previous, cfg, secret=None):
    if secret is None:
        save(cfg)
    else:
        key = uuid.uuid4().hex
        data = json.dumps(secret).encode()
        vault.item(key, add=data)
        try:
            if vault.item(key) != data:
                raise ValueError("钥匙串回读失败，旧配置已保留")
            keys = [k for k in cfg.get("accounts", []) if k != previous.get("key")]
            save(dict(cfg, mode="keychain", key=key, accounts=keys + [key]))
        except (Exception, KeyboardInterrupt):
            try:
                active = read_config().get("key") == key
            except ValueError:
                active = False
            if not active:
                vault.item(key, delete=True)
            raise
    if previous.get("mode") == "keychain":
        try:
            vault.item(previous["key"], delete=True)
        except ValueError:
            print("旧钥匙串项目未删除，请在钥匙串访问中检查 NetMaster。")


def legacy_configure():
    profile = nm.profile_status()
    managed = profile.state != "未配置"
    ui.page("账号管理")
    ui.section("登录配置", profile.state)
    for label, value in (("登录账号", profile.user), ("凭据来源", profile.storage),
                         ("异常原因", profile.reason), ("网络连接", network())):
        if value:
            print(f"  {label}    {value}")
    ui.section("账号操作")
    ui.option("1", "重新配置登录" if managed else "登录并配置认证")
    if managed:
        ui.option("2", "清除登录配置", "停止守护，保留当前连接", ui.C_YELLOW)
    choice = ui.back()
    if choice in ("q", ""):
        return None
    if choice != "1" and not (managed and choice == "2"):
        return False
    try:
        previous = read_config()
    except ValueError:
        previous = {}
    cfg = {k: previous[k] for k in ("check_interval", "max_log_days") if k in previous}
    if choice == "2":
        if confirm("清除配置和关联钥匙串项目，并停止守护、取消登录启动？当前网络保持连接。"):
            stopped = subprocess.run([str(ROOT / "ctl.sh"), "stop"])
            if stopped.returncode:
                raise ValueError("未能停止守护，原配置已保留")
            replace_profile(previous, dict(cfg, mode="unconfigured"))
            print("已清除登录配置。")
        return False

    if managed:
        print("新凭据通过认证并恢复联网后才会替换原配置。")
    print("学校门户使用 HTTP，请仅在可信校园网操作。")
    query = nm.prepare()
    if query is None:
        return False
    data = native_login()
    if data is None:
        print("已取消，原配置已保留。")
        return False
    secret = dict(user=data["user"], password=data["password"])
    verify(nm.credentials({"mode": "keychain"}, query, secret))
    if not data["save"]:
        print("仅本次登录，原自动认证配置未更改。")
        return False
    replace_profile(previous, cfg, secret)
    print("登录信息已保存至 macOS 钥匙串。")
    return confirm("启动或重启守护并启用登录启动？")


def account_keys(cfg):
    return cfg.get("accounts") or ([cfg["key"]] if cfg.get("mode") == "keychain" else [])


def account_name(key):
    secret = nm.read_secret({"key": key})
    return secret.get("user") or nm.parse_qs(secret["login_payload"])["userId"][0]


def choose(keys):
    if len(keys) == 1:
        return keys[0]
    value = ui.prompt("账号序号（回车取消）")
    if value.isdecimal() and len(value) <= 6 and 1 <= int(value) <= len(keys):
        return keys[int(value) - 1]
    return None


def control(action):
    if subprocess.run([str(ROOT / "ctl.sh"), action]).returncode:
        raise ValueError("守护操作失败，未继续执行")


def configure():
    try:
        cfg = read_config()
    except ValueError:
        if CONFIG.exists() and not nm.is_template():
            raise ValueError("账号配置损坏，未覆盖原文件。请检查 daemon_config.json") from None
        cfg = {"mode": "unconfigured"}
    keys = account_keys(cfg)
    if not keys and cfg.get("mode") not in ("unconfigured", "safari"):
        return legacy_configure()
    current = cfg.get("key")
    names = {}
    ui.page("账号管理")
    state = network()
    ui.section("已保存账号", f"{len(keys)} 个  ·  {state}",
               ui.C_GREEN if state == ONLINE else ui.C_YELLOW)
    for index, key in enumerate(keys, 1):
        try:
            name = account_name(key)
            if not name.isprintable():
                raise ValueError
            names[key] = name
        except (ValueError, OSError):
            name = "钥匙串项目不可读"
        active = key == current
        color = ui.C_CYAN + ui.C_BOLD if active else ""
        label = ui.fit(name, max(8, ui.panel_width() - 20))
        gap = " " * max(2, min(17, ui.panel_width() - 15) - ui.display_width(label))
        marker = ui.C_GREEN + "● 自动重连" + ui.C_RESET if active else ""
        print(f"  {ui.C_SECONDARY}{index}.{ui.C_RESET} {color}{label}{ui.C_RESET}{gap}{marker}")
    if not keys:
        print("  添加账号后即可启用自动重连。")
    elif not current:
        print("  请选择一个账号用于自动重连。")
    if current:
        reason = nm.profile_status().reason
        if reason:
            print(f"  {ui.C_YELLOW}{reason}{ui.C_RESET}")
    ui.section("账号操作")
    if keys:
        ui.option("1", "切换账号", "用已存凭据登录" if len(keys) > 1 or not current else "仅有一个账号",
                  ui.C_DISABLED if len(keys) == 1 and current else ui.C_CYAN)
        ui.option("2", "添加账号", "保留已有账号")
        ui.option("3", "更新密码", "仅更新本机凭据")
        ui.section("移除与下线")
        ui.option("4", "删除账号", "保留网络连接", ui.C_YELLOW)
        ui.option("5", "注销校园网", "暂停守护并保留账号", ui.C_YELLOW)
    else:
        ui.option("1", "登录并添加账号")
        ui.option("2", "先保存账号", "不注销，稍后验证")
    choice = ui.back()
    if choice in ("q", ""):
        return None
    if not keys:
        if choice == "2":
            data = native_login(save_only=True)
            if not data or not data["save"]:
                return False
            replace_profile({}, cfg, dict(user=data["user"], password=data["password"]))
            nm.logger.info("已保存账号，尚未验证校园网认证")
            print("已保存至钥匙串，尚未验证。下次需要校园网认证时由守护尝试登录。")
            return confirm("启动守护并启用登录启动？")
        if choice != "1":
            return False
        choice = "2"
    if choice not in ("1", "2", "3", "4", "5"):
        return False
    if choice == "5":
        if state == nm.AUTH:
            if confirm("当前已下线，暂停守护？"):
                control("pause")
            return False
        if nm.prepare(before_logout=lambda: control("pause")) is not None:
            nm.logger.info("已注销校园网，自动守护已暂停")
            print("已注销校园网，守护已暂停。账号及登录启动设置保留。")
        return False

    target = choose(keys) if choice != "2" else None
    if choice != "2" and not target:
        return False
    if choice == "4":
        active = target == current
        warning = "同时停止守护并取消登录启动。" if active else "不影响当前连接。"
        if not confirm(f"删除本机账号 {names.get(target, '（不可读）')}？" + warning):
            return False
        if active:
            control("stop")
        updated = dict(cfg, accounts=[k for k in keys if k != target])
        if active:
            updated.pop("key", None)
            updated["mode"] = "unconfigured"
        save(updated)
        try:
            vault.item(target, delete=True)
        except (OSError, ValueError):
            save(cfg)
            raise ValueError("钥匙串删除失败，已保留账号列表，请检查守护状态") from None
        nm.logger.info("已移除本机账号")
        print("已移除本机账号。其他账号保留，不会自动切换。")
        return False
    if target and target not in names:
        raise ValueError("请先解锁钥匙串，或删除不可读的项目")
    print("学校门户使用 HTTP，请仅在可信校园网操作。验证成功后将使用所选账号重连。")
    if choice == "1":
        if target == current:
            print("已是当前账号。要验证连接请使用主菜单 [2]。")
            return False
        secret = nm.read_secret({"key": target})
        query = nm.prepare()
        if query is None:
            return False
        verify(nm.credentials({"mode": "keychain", "key": target}, query, secret))
        save(dict(cfg, mode="keychain", key=target, accounts=keys))
    else:
        data = native_login(names[target]) if target else native_login()
        if not data:
            return False
        if target and data["user"] != names[target]:
            raise ValueError("账号不匹配，未修改密码")
        if not target and len(names) != len(keys):
            raise ValueError("部分账号不可读，请先解锁钥匙串或移除失效项目")
        if not target and data["user"] in names.values():
            raise ValueError("账号已保存，请使用切换账号或更新密码")
        query = nm.prepare()
        if query is None:
            return False
        secret = dict(user=data["user"], password=data["password"])
        verify(nm.credentials({"mode": "keychain"}, query, secret))
        if not data["save"]:
            print("仅本次登录，原自动认证配置未更改。")
            return False
        previous = {"mode": "keychain", "key": target} if target else {}
        replace_profile(previous, dict(cfg, accounts=keys), secret)
    nm.logger.info({"1": "已切换自动重连账号", "2": "已添加自动重连账号", "3": "已更新自动重连凭据"}[choice])
    print("已切换自动重连账号。")
    return not current and confirm("启动守护并启用登录启动？")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        nm.init_log()
        with exclusive():
            start = configure()
        if start is None and "--panel" in sys.argv:
            sys.exit(10)
        if start:
            os.execv(str(ROOT / "ctl.sh"), ["ctl.sh", "restart"])
    except (KeyboardInterrupt, EOFError):
        sys.exit("已取消")
    except ValueError as error:
        sys.exit(str(error))
    except OSError:
        sys.exit("配置或启动失败，请检查文件权限和守护状态")

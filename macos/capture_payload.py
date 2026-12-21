#!/usr/bin/env python3
"""配置、验证并保存校园网登录方式。"""
import json
import subprocess
import time
import uuid

import netmaster_daemon as nm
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
    return input(prompt + " [y/N] ").strip().lower() == "y"


def native_login():
    result = subprocess.run([str(ROOT / "NetMasterLogin")], input=b"", stdout=subprocess.PIPE,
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
    if not ok:
        raise ValueError(message)
    for delay in (1, 2, 4):
        time.sleep(delay)
        if network() == ONLINE:
            print("认证成功，外网连接已恢复。")
            return
    raise ValueError("学校已接受登录，但未确认外网恢复，旧配置已保留")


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
            save(dict(cfg, mode="keychain", key=key))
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


def configure():
    profile = nm.profile_status()
    managed = profile.state != "未配置"
    print("\n  登录配置")
    print(f"  配置状态    {profile.state}")
    if profile.user:
        print(f"  登录账号    {profile.user}")
    if profile.storage:
        print(f"  凭据来源    {profile.storage}")
    if profile.reason:
        print(f"  异常原因    {profile.reason}")
    print(f"  网络连接    {network()}\n")
    options = "[1] 重新配置登录\n[2] 清除登录配置" if managed else "[1] 登录并配置自动认证"
    choice = input(options + "\n[q] 返回\n>>> ").strip().lower()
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
    secret = dict(user=data["user"], password=data["password"], query=query)
    verify(nm.manual_profile(**secret))
    if not data["save"]:
        print("仅本次登录，原自动认证配置未更改。")
        return False
    replace_profile(previous, cfg, secret)
    print("登录信息已保存至 macOS 钥匙串。")
    return confirm("启动或重启守护并启用登录启动？")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        with exclusive():
            start = configure()
        if start:
            os.execv(str(ROOT / "ctl.sh"), ["ctl.sh", "restart"])
    except (KeyboardInterrupt, EOFError):
        sys.exit("已取消")
    except ValueError as error:
        sys.exit(str(error))
    except OSError:
        sys.exit("配置或启动失败，请检查文件权限和守护状态")

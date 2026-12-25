"""Explicit, local network allowlist. No credentials or probe URLs are stored here."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

APP = Path.home() / "Applications/NetMaster.app/Contents/MacOS/NetMaster"
FILE = Path(__file__).resolve().parent / "trusted.json"


def query(action):
    try:
        return subprocess.check_output([APP, action], timeout=5, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def current(action="--link"):
    try:
        data = json.loads(query(action))
        if isinstance(data, dict) and all(isinstance(data.get(k), str) and data[k].isprintable()
                                          and data[k].strip() for k in ("kind", "name", "device", "router", "ip")):
            return data
    except ValueError:
        pass
    return None


def identity(link):
    return {k: link[k] for k in ("kind", "name", "device", "router")}


def entries():
    try:
        data = json.loads(FILE.read_text())
    except FileNotFoundError:
        return []
    if not isinstance(data, list) or not all(isinstance(item, dict) and
            all(isinstance(item.get(k), str) and item[k].isprintable()
                for k in ("kind", "name", "device", "router")) for item in data):
        raise ValueError("可信网络列表异常")
    return data


def allowed(link):
    try:
        return bool(link and identity(link) in entries())
    except (OSError, ValueError):
        return False


def save(items):
    with tempfile.NamedTemporaryFile(dir=FILE.parent, mode="w", delete=False) as f:
        json.dump(items, f)
    os.replace(f.name, FILE)


def label(item):
    return f"{item['kind']} · {item['name']}  ({item['device']} / {item['router']})"


def add(link):
    if not link or link != current():
        raise ValueError("网络已改变，未添加")
    items = entries()
    if identity(link) not in items:
        save(items + [identity(link)])


def dismiss_campus(link):
    if not allowed(link) or link["kind"] != "Wi-Fi":
        return False
    try:
        return subprocess.check_output([APP, "--dismiss-campus"], input=json.dumps(link),
                                       text=True, timeout=2, stderr=subprocess.DEVNULL).strip() == "closed"
    except (OSError, subprocess.SubprocessError):
        return False

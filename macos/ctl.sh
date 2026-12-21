#!/bin/bash
# 当前用户的 LaunchAgent。启动后随登录运行，停止时一并取消登录启动。
set -eu
umask 077
cd "$HOME/.netmaster"
label=io.github.bo-qian.NetMaster
domain="gui/$UID"
plist="$HOME/Library/LaunchAgents/$label.plist"
python="$PWD/.venv/bin/python3"
loaded() { launchctl print "$domain/$label" >/dev/null 2>&1; }

case "${1:-menu}" in
    menu) exec "$python" netmaster_tui.py ;;
    start|restart)
        "$python" netmaster_daemon.py validate
        if loaded; then
            if [[ $1 = start ]]; then exec ./ctl.sh status; fi
            launchctl bootout "$domain/$label"
        fi
        mkdir -p "${plist%/*}"
        "$python" - "$plist" <<'PY'
import os, plistlib, sys
from pathlib import Path
job = plistlib.loads(Path("netmaster.plist").read_bytes())
job["ProgramArguments"] = [sys.executable, str(Path.cwd() / "netmaster_daemon.py")]
path = Path(sys.argv[1])
tmp = path.with_suffix(".tmp")
tmp.write_bytes(plistlib.dumps(job))
os.replace(tmp, path)
PY
        launchctl bootstrap "$domain" "$plist" || { rm -f "$plist"; exit 1; }
        echo "守护已加载，登录后自动启动"
        ;;
    stop)
        if loaded; then launchctl bootout "$domain/$label"; fi
        rm -f "$plist"
        echo "守护已停止，已取消登录启动"
        ;;
    status)
        if info=$(launchctl print "$domain/$label" 2>/dev/null); then
            if grep -q '^[[:space:]]*state = running$' <<< "$info"; then
                echo "守护运行中"
            else
                echo "守护已加载，进程未运行"
            fi
        else
            echo "守护已停止"
        fi
        if [[ -f "$plist" ]]; then echo "登录启动已启用"; else echo "登录启动已关闭"; fi
        ;;
    logs) touch logs/netmaster.log; exec tail -n 10 -F logs/netmaster.log ;;
    check|test) exec "$python" netmaster_daemon.py "$1" ;;
    configure) shift; exec "$python" capture_payload.py "$@" ;;
    *) echo "用法: $0 {menu|start|stop|restart|status|logs|check|test|configure}" >&2; exit 2 ;;
esac

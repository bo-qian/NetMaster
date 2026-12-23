#!/bin/bash
# 当前会话和登录启动可以独立控制。
set -eu
umask 077
cd "$HOME/.netmaster"
label=io.github.bo-qian.NetMaster
domain="gui/$UID"
plist="$HOME/Library/LaunchAgents/$label.plist"
python="$PWD/python.sh"
loaded() { launchctl print "$domain/$label" >/dev/null 2>&1; }

case "${1:-menu}" in
    version|--version|-V)
        info="$HOME/Applications/NetMaster.app/Contents/Info.plist"
        /usr/libexec/PlistBuddy -c 'Print :NetMasterVersion' "$info" 2>/dev/null ||
            /usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$info" ;;
    update) exec /bin/bash "$PWD/bootstrap.sh" update ;;
    uninstall) exec "$PWD/uninstall.sh" ;;
    menu) exec "$python" netmaster_tui.py ;;
    pause)
        if loaded; then launchctl bootout "$domain/$label"; fi
        echo "守护已暂停，登录启动设置不变"
        ;;
    disable)
        rm -f "$plist"
        echo "登录启动已关闭"
        ;;
    start|restart|resume|reload|enable)
        "$python" netmaster_daemon.py validate
        if [[ $1 = resume || $1 = reload ]] && [[ ! -f "$plist" ]]; then
            plist="$PWD/session.plist"
        fi
        if [[ $1 != enable ]] && loaded; then
            if [[ $1 = start || $1 = resume ]]; then exec ./ctl.sh status; fi
            launchctl bootout "$domain/$label"
        fi
        mkdir -p "${plist%/*}"
        "$python" - "$plist" <<'PY'
import os, plistlib, sys
from pathlib import Path
job = plistlib.loads(Path("netmaster.plist").read_bytes())
daemon = Path.home() / "Applications/NetMaster.app/Contents/MacOS/NetMaster"
job["ProgramArguments"] = [str(daemon), "run"]
path = Path(sys.argv[1])
tmp = path.with_suffix(".tmp")
tmp.write_bytes(plistlib.dumps(job))
os.replace(tmp, path)
PY
        if [[ $1 = enable ]]; then echo "已开启登录启动"; exit 0; fi
        rm -f .ready
        launchctl bootstrap "$domain" "$plist"
        stable=0
        for ((i=0;i<60;i++)); do
            pid=$(launchctl print "$domain/$label" 2>/dev/null | awk '$1=="pid" {print $3;exit}')
            if [[ -n $pid && -f .ready && $(cat .ready) == "$pid" ]]; then
                stable=$((stable+1))
                if (( stable >= 8 )); then break; fi
            else
                stable=0
            fi
            sleep 0.25
        done
        if ((stable < 8)); then
            echo "守护未通过启动检查，请查看运行日志。" >&2
            launchctl bootout "$domain/$label" 2>/dev/null || true
            exit 1
        fi
        if [[ $plist = "$PWD/session.plist" ]]; then echo "守护运行中，登录启动关闭"; exit 0; fi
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
    logs) touch logs/netmaster.log; tail -n 10 -F logs/netmaster.log | "$python" netmaster_tui.py --format-log ;;
    check|test) exec "$python" netmaster_daemon.py "$1" ;;
    configure) shift; exec "$python" capture_payload.py "$@" ;;
    *) echo "用法: $0 {menu|version|update|uninstall|start|stop|restart|pause|resume|reload|enable|disable|status|logs|check|test|configure}" >&2; exit 2 ;;
esac

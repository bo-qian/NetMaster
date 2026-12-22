#!/bin/bash
set -eu
dir="$HOME/.netmaster"
[[ ! -L "$dir" && -x "$dir/ctl.sh" ]] || { echo "未找到 macOS 安装"; exit 1; }
echo "停止守护并移除程序和命令入口。默认保留登录配置、旧版浏览器资料和日志。"
read -r -p "输入 yes 卸载，输入 purge 同时清除上述数据，其他输入取消: " answer
case "$answer" in yes|purge) ;; *) echo "已取消"; exit 0 ;; esac
"$dir/ctl.sh" stop
python3 - "$HOME/.bash_profile" "${ZDOTDIR:-$HOME}/.zshrc" <<'PY'
from pathlib import Path
import sys
for name in sys.argv[1:]:
    path = Path(name)
    if path.is_file():
        lines = path.read_bytes().splitlines(keepends=True)
        kept = [line for line in lines if not (line.startswith(b'alias netmaster=') and
                line.rstrip().endswith(b'# NetMaster macOS'))]
        if lines != kept:
            path.write_bytes(b''.join(kept))
PY
cd "$dir"
if [[ $answer = purge && -f daemon_config.json ]]; then
    .venv/bin/python3 -B - <<'END'
import netmaster_daemon as nm
try:
    cfg = nm.read_config()
except ValueError:
    cfg = {}
from capture_payload import account_keys
for key in account_keys(cfg):
    nm.vault.item(key, delete=True)
END
fi
rm -f session.plist NetworkEvents "NetMaster Helper" NetMasterLogin netmaster geckodriver netmaster_tui.py vault.py netmaster_daemon.py capture_payload.py ctl.sh \
    daemon_config.example.json netmaster.plist .login.lock uninstall.sh
rm -rf .venv __pycache__ NetMaster.app "NetMaster Helper.app"
if [[ $answer = purge ]]; then
    rm -f .auth-rejected daemon_config.json logs/netmaster.log logs/netmaster.log.1 logs/debug.log logs/debug.log.1 logs/today.json
    rm -rf firefox-profile
    rmdir logs 2>/dev/null || true
fi
cd "$HOME"
rmdir "$dir" 2>/dev/null || true
echo "卸载完成，重新打开终端生效。"

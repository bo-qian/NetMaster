#!/bin/bash
set -eu
dir="$HOME/.netmaster"
[[ ! -L "$dir" && -x "$dir/ctl.sh" ]] || { echo "未找到 macOS 安装"; exit 1; }
echo "停止守护并移除程序和命令入口。默认保留登录配置、Firefox 独立资料和日志。"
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
rm -f netmaster geckodriver netmaster_tui.py netmaster_daemon.py capture_payload.py ctl.sh \
    daemon_config.example.json netmaster.plist .login.lock uninstall.sh
rm -rf .venv __pycache__
if [[ $answer = purge ]]; then
    rm -f daemon_config.json logs/netmaster.log logs/netmaster.log.1
    rm -rf firefox-profile
    rmdir logs 2>/dev/null || true
fi
cd "$HOME"
rmdir "$dir" 2>/dev/null || true
echo "卸载完成，重新打开终端生效。"

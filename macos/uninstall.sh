#!/bin/bash
set -eu
dir="$HOME/.netmaster"
[[ ! -L "$dir" && -x "$dir/ctl.sh" ]] || { echo "未找到 macOS 安装"; exit 1; }
echo "停止守护并移除程序和命令入口。默认保留登录配置、旧版浏览器资料和日志。"
if [[ ${1:-} = --keep-data ]]; then
    answer=yes
else
    read -r -p "输入 yes 卸载，输入 purge 同时清除上述数据，其他输入取消: " answer
fi
case "$answer" in yes|purge) ;; *) echo "已取消"; exit 0 ;; esac
cd "$dir"
if [[ $answer = purge && -f daemon_config.json ]]; then
    if [[ ! -x "$HOME/Applications/NetMaster.app/Contents/Resources/runtime/bin/python3" && ! -x .venv/bin/python3 ]]; then
        echo "缺少运行环境，无法核实钥匙串清理。请重新安装后执行 purge，或使用 yes 保留数据。" >&2
        exit 1
    fi
    ./python.sh - <<'END'
import netmaster_daemon as nm
try:
    cfg = nm.read_config()
except ValueError:
    if not nm.is_template():
        raise SystemExit("配置已损坏，无法核实钥匙串条目。已保留配置，请修复后重试。")
    cfg = {}
from capture_payload import account_keys
for key in account_keys(cfg):
    nm.vault.item(key, delete=True)
END
fi
"$dir/ctl.sh" stop
for rc in "$HOME/.bash_profile" "${ZDOTDIR:-$HOME}/.zshrc"; do
    if [[ -f "$rc" && ! -L "$rc" ]] && grep -q '^alias netmaster=.*# NetMaster macOS$' "$rc"; then
        sed -i '' '/^alias netmaster=.*# NetMaster macOS$/d' "$rc"
    fi
done
app="$HOME/Applications/NetMaster.app"
if [[ -d "$app" && ! -L "$app" && $(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$app/Contents/Info.plist" 2>/dev/null) == io.github.bo-qian.NetMaster.daemon ]]; then
    rm -rf "$app"
fi
rm -f .guided .ready bootstrap.sh python.sh session.plist NetworkEvents "NetMaster Helper" NetMasterLogin netmaster geckodriver netmaster_tui.py trusted.py vault.py netmaster_daemon.py capture_payload.py ctl.sh \
    daemon_config.example.json netmaster.plist .login.lock uninstall.sh
rm -rf .venv __pycache__ NetMaster.app "NetMaster Helper.app"
if [[ $answer = purge ]]; then
    rm -f trusted.json logs/netmaster.log.[0-9]* logs/debug.log.[0-9]* .auth-rejected daemon_config.json logs/netmaster.log logs/netmaster.log.1 logs/debug.log logs/debug.log.1 logs/today.json
    rm -rf firefox-profile
    rmdir logs 2>/dev/null || true
fi
cd "$HOME"
rmdir "$dir" 2>/dev/null || true
echo "卸载完成，重新打开终端生效。"

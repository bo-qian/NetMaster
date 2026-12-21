#!/bin/bash
set -eu
umask 077
[[ $(uname -s) = Darwin ]] || { echo "此安装程序用于 macOS"; exit 1; }
case "${1:-}" in
    ""|--firefox|--no-firefox) ;;
    *) echo "用法: ./install.sh [--firefox|--no-firefox]"; exit 2 ;;
esac
cd "$(dirname "$0")"
dir="$HOME/.netmaster"
[[ ! -L "$dir" ]] || { echo "安装目录不能是符号链接"; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || {
    echo "请先安装 Python 3.9 或更高版本"; exit 1;
}
mkdir -p "$dir/logs"
chmod 700 "$dir" "$dir/logs"
if [[ ! -x "$dir/.venv/bin/python3" ]]; then
    python3 -m venv "$dir/.venv"
fi

# 复用原启动项名称，升级时只恢复此前正在使用的守护。
label=io.github.bo-qian.NetMaster
resume=no
if launchctl print "gui/$UID/$label" >/dev/null 2>&1; then
    launchctl bootout "gui/$UID/$label"
    resume=yes
fi
rm -f "$HOME/Library/LaunchAgents/$label.plist"
for file in netmaster_daemon.py netmaster_tui.py capture_payload.py netmaster.plist daemon_config.example.json; do
    install -m 600 "$file" "$dir/$file"
done
for file in netmaster ctl.sh uninstall.sh; do install -m 700 "$file" "$dir/$file"; done
if [[ ! -e "$dir/daemon_config.json" ]]; then
    install -m 600 daemon_config.example.json "$dir/daemon_config.json"
fi
chmod 600 "$dir/daemon_config.json"
case "${SHELL:-/bin/zsh}" in
    */bash) rc="$HOME/.bash_profile" ;;
    */zsh) rc="${ZDOTDIR:-$HOME}/.zshrc" ;;
    *) rc= ;;
esac
line='alias netmaster="\"$HOME/.netmaster/netmaster\"" # NetMaster macOS'
if [[ -n $rc ]] && ! grep -Fqx "$line" "$rc" 2>/dev/null; then
    printf '\n%s\n' "$line" >> "$rc"
fi
if [[ "$resume" = yes ]]; then "$dir/ctl.sh" start; fi
if [[ ${1:-} = --firefox || ( -z ${1:-} && ! -x "$dir/geckodriver" &&
    ( -x /Applications/Firefox.app/Contents/MacOS/firefox || -x "$HOME/Applications/Firefox.app/Contents/MacOS/firefox" ) ) ]]; then
    "$dir/.venv/bin/python3" -m pip install --disable-pip-version-check 'selenium>=4.26,<5'
    "$dir/.venv/bin/python3" "$dir/capture_payload.py" --prepare
fi
echo '安装完成。运行 ~/.netmaster/netmaster 或在新开 zsh / bash 终端输入 netmaster。'

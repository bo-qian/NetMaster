#!/bin/bash
set -eu
umask 077
[[ $(uname -s) = Darwin ]] || { echo "此安装程序用于 macOS"; exit 1; }
if [[ $# -ne 0 ]]; then echo "用法: ./install.sh"; exit 2; fi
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

# 编译失败时不触碰原程序和正在运行的守护。
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
xcrun swiftc Login.swift -o "$build/NetMasterLogin"
bash build_apps.sh "$build" "$dir/.venv/bin/python3"
# 在临时目录验证启动器，不读取真实配置或凭据。
ln -s "$dir/.venv" "$build/.venv"
printf 'import http.client, ctypes, sys; assert sys.prefix.endswith(".venv") and sys.argv[1] == "validate"\n' > "$build/netmaster_daemon.py"
"$build/NetMaster.app/Contents/MacOS/NetMaster" validate

# 复用原启动项名称，升级时只恢复此前正在使用的守护。
label=io.github.bo-qian.NetMaster
resume=no
if launchctl print "gui/$UID/$label" >/dev/null 2>&1; then
    launchctl bootout "gui/$UID/$label"
    resume=yes
fi
install -m 700 "$build/NetMasterLogin" "$dir/NetMasterLogin"
for app in NetMaster.app "NetMaster Helper.app"; do
    ditto "$build/$app" "$dir/$app"
done
for file in netmaster_daemon.py vault.py netmaster_tui.py capture_payload.py netmaster.plist daemon_config.example.json; do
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
if [[ "$resume" = yes ]]; then
    "$dir/ctl.sh" resume
elif [[ -f "$HOME/Library/LaunchAgents/$label.plist" ]]; then
    "$dir/ctl.sh" enable
fi
echo '安装完成。运行 ~/.netmaster/netmaster 或在新开 zsh / bash 终端输入 netmaster。'

#!/bin/bash
set -eu
umask 077
[[ $(uname -s) = Darwin ]] || { echo "此安装程序用于 macOS"; exit 1; }
if [[ $# -ne 0 ]]; then echo "用法: ./install.sh"; exit 2; fi
cd "$(dirname "$0")"
dir="$HOME/.netmaster"
[[ ! -L "$dir" ]] || { echo "安装目录不能是符号链接"; exit 1; }
app="$HOME/Applications/NetMaster.app"
mkdir -p "$HOME/Applications"
if [[ -L "$app" || -e "$app" ]]; then
    [[ ! -L "$app" && $(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$app/Contents/Info.plist" 2>/dev/null) == io.github.bo-qian.NetMaster.daemon ]] || {
        echo "目标位置已有其他应用，未覆盖 $app" >&2; exit 1;
    }
fi
mkdir -p "$dir/logs"
chmod 700 "$dir" "$dir/logs"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
if [[ -x ../runtime/bin/python3 && -f ../../Info.plist ]]; then
    # Stage the entire bundle before replacing an installed copy.
    ditto ../../.. "$build/NetMaster.app"
    cd "$build/NetMaster.app/Contents/Resources/setup"
else
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || {
        echo "请先安装 Python 3.9 或更高版本"; exit 1;
    }
    if [[ ! -x "$dir/.venv/bin/python3" ]]; then
        python3 -m venv "$dir/.venv"
    fi
    bash build_apps.sh "$build" "$dir/.venv/bin/python3"
    ln -s "$dir/.venv" "$build/.venv"
fi
codesign --verify --deep --strict "$build/NetMaster.app"
cp runtime_validate.py "$build/netmaster_daemon.py"
"$build/NetMaster.app/Contents/MacOS/NetMaster" validate

# Keep old code and launch settings until the new service has started.
data_files=(netmaster_daemon.py trusted.py vault.py netmaster_tui.py capture_payload.py netmaster.plist daemon_config.example.json)
executables=(netmaster ctl.sh uninstall.sh python.sh bootstrap.sh)
mkdir "$build/old"
for file in "${data_files[@]}" "${executables[@]}" session.plist; do
    if [[ -f "$dir/$file" ]]; then cp -p "$dir/$file" "$build/old/"; fi
done
# 复用原启动项名称，升级时只恢复此前正在使用的守护。
label=io.github.bo-qian.NetMaster
plist="$HOME/Library/LaunchAgents/$label.plist"
if [[ -f "$plist" ]]; then cp -p "$plist" "$build/agent.plist"; fi
resume=no
if launchctl print "gui/$UID/$label" >/dev/null 2>&1; then
    launchctl bootout "gui/$UID/$label"
    # bootout can return before the old job disappears. A premature resume
    # would see it as loaded and skip bootstrapping the replacement.
    for ((i=0; i<100; ++i)); do
        if ! launchctl print "gui/$UID/$label" >/dev/null 2>&1; then break; fi
        sleep 0.1
    done
    if launchctl print "gui/$UID/$label" >/dev/null 2>&1; then
        echo "旧守护仍在退出，未覆盖安装。请稍后重试。" >&2
        exit 1
    fi
    resume=yes
fi
rollback() {
    local status=$?
    trap - EXIT
    set +e
    if [[ $resume = yes ]]; then
        for ((i=0; i<100; ++i)); do
            launchctl print "gui/$UID/$label" >/dev/null 2>&1 || break
            sleep 0.1
        done
    fi
    echo "安装中断，正在恢复旧版程序。" >&2
    if [[ -d "$build/previous.app" || -f "$build/new-install" ]]; then
        rm -rf "$app"
        if [[ -d "$build/previous.app" ]]; then
            mv "$build/previous.app" "$app" || { echo "旧版保留在 $build" >&2; exit 1; }
        fi
    fi
    for file in "${data_files[@]}" "${executables[@]}" session.plist; do
        if [[ -f "$build/old/$file" ]]; then
            cp -p "$build/old/$file" "$dir/$file"
        else
            rm -f "$dir/$file"
        fi
    done
    if [[ -f "$build/agent.plist" ]]; then cp -p "$build/agent.plist" "$plist"; fi
    if [[ $resume = yes ]]; then
        if [[ ! -f "$plist" ]]; then plist="$dir/session.plist"; fi
        launchctl bootstrap "gui/$UID" "$plist" || { echo "旧守护启动失败，备份保留于 $build" >&2; exit 1; }
    fi
    rm -rf "$build"
    exit "$status"
}
trap rollback EXIT
if [[ -d "$app" ]]; then mv "$app" "$build/previous.app"; else touch "$build/new-install"; fi
ditto "$build/NetMaster.app" "$app"
codesign --verify --strict --deep "$app"
for file in "${data_files[@]}"; do install -m 600 "$file" "$dir/$file"; done
for file in "${executables[@]}"; do install -m 700 "$file" "$dir/$file"; done
if [[ ! -e "$dir/daemon_config.json" ]]; then
    install -m 600 daemon_config.example.json "$dir/daemon_config.json"
fi
chmod 600 "$dir/daemon_config.json"
if [[ "$resume" = yes ]]; then
    "$dir/ctl.sh" resume
elif [[ -f "$HOME/Library/LaunchAgents/$label.plist" ]]; then
    "$dir/ctl.sh" enable
fi
trap 'rm -rf "$build"' EXIT
case "${SHELL:-/bin/zsh}" in
    */bash) rc="$HOME/.bash_profile" ;;
    */zsh) rc="${ZDOTDIR:-$HOME}/.zshrc" ;;
    *) rc= ;;
esac
line='alias netmaster="\"$HOME/.netmaster/netmaster\"" # NetMaster macOS'
if [[ -n $rc ]] && ! grep -Fqx "$line" "$rc" 2>/dev/null; then
    printf '\n%s\n' "$line" >> "$rc"
fi
# Remove the private legacy launchers only after the new entry point is ready.
rm -rf "$dir/NetMaster.app" "$dir/NetMaster Helper.app"
rm -f "$dir/NetMaster Helper" "$dir/NetworkEvents" "$dir/NetMasterLogin"
echo '安装完成。运行 ~/.netmaster/netmaster 或在新开 zsh / bash 终端输入 netmaster。'

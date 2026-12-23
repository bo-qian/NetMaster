#!/bin/bash
# Exercise a mounted release in a disposable HOME. No real LaunchAgents or credentials.
set -euo pipefail
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
mkdir "$d/mount" "$d/bin" "$d/home"
hdiutil attach -readonly -nobrowse -mountpoint "$d/mount" "$1" >/dev/null
trap 'hdiutil detach "$d/mount" >/dev/null && rm -rf "$d"' EXIT
export HOME="$d/home" ZDOTDIR="$d/home" PATH="$d/bin:$PATH" SHELL=/bin/zsh
printf '#!/bin/bash\n[[ $1 = print ]] && exit 1\nexit 3\n' > "$d/bin/launchctl"
chmod +x "$d/bin/launchctl"
app="$HOME/Applications/NetMaster.app"
setup="$d/mount/NetMaster.app/Contents/Resources/setup/install.sh"
dir="$HOME/.netmaster"
/bin/bash "$setup"
codesign --verify --deep --strict "$app"
"$dir/netmaster" version
[[ ! -e "$dir/.venv" ]]
"$dir/python.sh" -c 'import sys,ctypes,ssl; assert "NetMaster.app" in sys.prefix'
echo '{"mode":"safari","check_interval":20,"max_log_days":7}' > "$dir/daemon_config.json"
cp "$dir/daemon_config.json" "$d/expected"
echo fixture > "$dir/logs/sample"
mkdir -p "$HOME/Library/LaunchAgents"
touch "$HOME/Library/LaunchAgents/io.github.bo-qian.NetMaster.plist"
/bin/bash "$setup"
cmp "$d/expected" "$dir/daemon_config.json"
[[ $(grep -c '# NetMaster macOS' "$HOME/.zshrc") = 1 ]]
grep -q 'NetMaster.app/Contents/MacOS/NetMaster' "$HOME/Library/LaunchAgents/io.github.bo-qian.NetMaster.plist"
# Fail the service validation step after replacement and require rollback.
cp "$HOME/Library/LaunchAgents/io.github.bo-qian.NetMaster.plist" "$d/before.plist"
echo '# previous installation' >> "$dir/ctl.sh"
cp "$dir/ctl.sh" "$d/before.sh"
printf 'invalid json' > "$dir/daemon_config.json"
if /bin/bash "$setup" >"$d/failure.log" 2>&1; then exit 1; fi
grep -q '恢复旧版' "$d/failure.log"
cmp "$dir/ctl.sh" "$d/before.sh"
cmp "$d/before.plist" "$HOME/Library/LaunchAgents/io.github.bo-qian.NetMaster.plist"
codesign --verify --deep --strict "$app"
cp "$d/expected" "$dir/daemon_config.json"
printf 'broken' > "$dir/daemon_config.json"
if echo purge | "$dir/netmaster" uninstall; then exit 1; fi
[[ -f "$dir/daemon_config.json" && -d "$app" ]]
cp "$d/expected" "$dir/daemon_config.json"
mv "$app" "$d/trashed.app"
echo yes | "$dir/netmaster" uninstall
cmp "$d/expected" "$dir/daemon_config.json"
[[ ! -e "$app" && -f "$dir/logs/sample" && ! -s "$HOME/.zshrc" ]]
echo "Package lifecycle OK"

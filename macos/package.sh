#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export NETMASTER_VERSION=${1:?用法: ./package.sh 版本号 输出目录}
[[ $NETMASTER_VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+(-beta\.[1-9][0-9]?)?$ ]] || exit 2
out=${2:?请指定输出目录}
mkdir -p "$out"
out=$(cd "$out" && pwd)
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
arch=$(uname -m)
name="NetMaster-macOS-$arch.dmg"
[[ ! -e "$out/$name" ]] || { echo "目标已存在，请使用新目录"; exit 1; }
bash build_apps.sh "$build" "$(command -v python3)" portable
cp runtime_validate.py "$build/netmaster_daemon.py"
"$build/NetMaster.app/Contents/MacOS/NetMaster" validate
mkdir "$build/volume"
mv "$build/NetMaster.app" "$build/volume/"
cat > "$build/volume/安装说明.txt" <<'TXT'
双击 NetMaster，选择「安装并打开」。应用安装到 ~/Applications，无需拖动或管理员权限。
首次打开时先确认可信网络，再添加账号。升级后如钥匙串请求许可，请核对请求方。
此包使用临时签名，未经过 Apple 公证。如系统阻止打开，可使用仓库的源码安装方式。
更新命令为 netmaster update，卸载命令为 netmaster uninstall。
TXT
hdiutil create -quiet -volname "NetMaster $NETMASTER_VERSION" -srcfolder "$build/volume" -format UDZO -fs HFS+ "$out/$name"
cd "$out"
hdiutil verify -quiet "$name"
shasum -a 256 "$name" > "$name.sha256"
cat "$name.sha256"

#!/bin/bash
# Download the newest stable macOS release, verify it, then open its installer.
set -euo pipefail
umask 077
[[ $(uname -s) == Darwin ]] || { echo "仅支持 macOS" >&2; exit 1; }
arch=$(uname -m)
if [[ $(sysctl -n hw.optional.arm64 2>/dev/null || true) == 1 ]]; then arch=arm64; fi
case "$arch" in arm64|x86_64) ;; *) exit 1 ;; esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
download() {
    curl --connect-timeout 12 --max-time 180 --retry-max-time 240 --proto '=https' --proto-redir '=https' -fsSL --retry 2 "$1" -o "$2" || {
        echo "无法下载 GitHub 资源，请检查网络或稍后重试。原安装未变。" >&2; exit 1;
    }
}
echo "正在查询 NetMaster 的 macOS 版本…"
download 'https://api.github.com/repos/bo-qian/NetMaster/releases?per_page=100' "$work/releases.json"
asset="NetMaster-macOS-$arch.dmg"
current=0.0.0
if [[ ${1:-} = update ]]; then current=$("$HOME/.netmaster/ctl.sh" version); fi
cat > "$work/select.js" <<'JS'
ObjC.import('Foundation')
function run(args) {
    const data = $.NSData.dataWithContentsOfFile(args[0])
    const releases = JSON.parse(ObjC.unwrap($.NSString.alloc.initWithDataEncoding(data, $.NSUTF8StringEncoding)))
    const beta = args[2].includes("-beta.") || args[3] === "--beta"
    function parts(v) {
        const split = v.split("-beta.")
        return split[0].split(".").map(Number).concat(Number(split[1] || 100))
    }
    function compare(a,b) {
        const x=parts(a), y=parts(b)
        return x[0]-y[0] || x[1]-y[1] || x[2]-y[2] || x[3]-y[3]
    }
    const versions = releases.filter(r => !r.draft &&
        /^macos-v\d+\.\d+\.\d+(-beta\.[1-9]\d?)?$/.test(r.tag_name) &&
        (beta || (!r.prerelease && !r.tag_name.includes("-beta."))))
    versions.sort((a,b) => compare(b.tag_name.slice(7),a.tag_name.slice(7)))
    for (const release of versions) {
        if (args[3] === "update" && compare(release.tag_name.slice(7),args[2]) <= 0) return "same"
        const asset = release.assets.find(a => a.name === args[1])
        if (asset && /^sha256:[a-f0-9]{64}$/.test(asset.digest)) return release.tag_name+" "+asset.digest.slice(7)
    }
    return "none"
}
JS
read -r tag digest <<< "$(/usr/bin/osascript -l JavaScript "$work/select.js" "$work/releases.json" "$asset" "$current" "${1:-stable}")"
if [[ $tag == none ]]; then echo "暂无适合本机和当前更新通道的 macOS 安装包。可使用仓库的 macos/install.sh 源码安装。"; exit 1; fi
version=${tag#macos-v}
if [[ $tag == same ]]; then echo "当前版本 ${current}，无需更新。"; exit 0; fi
echo "正在下载 NetMaster $version ($arch)…"
download "https://github.com/bo-qian/NetMaster/releases/download/$tag/$asset" "$work/$asset"
[[ $(shasum -a 256 "$work/$asset" | cut -d' ' -f1) == "$digest" ]] || { echo "校验失败，已取消安装。" >&2; exit 1; }
mkdir "$work/mount"
hdiutil attach -readonly -nobrowse -mountpoint "$work/mount" "$work/$asset" >/dev/null
trap 'hdiutil detach "$work/mount" >/dev/null && rm -rf "$work"' EXIT
app="$work/mount/NetMaster.app"
codesign --verify --strict --deep "$app"
[[ $(/usr/libexec/PlistBuddy -c 'Print :NetMasterVersion' "$app/Contents/Info.plist") == "$version" ]]
echo "校验通过，正在安装…"
/bin/bash "$app/Contents/Resources/setup/install.sh" </dev/null

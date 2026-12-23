#!/bin/bash
# Build-time downloads only. Pin the release, CPU and exact archive digests.
set -euo pipefail
dest=${1:?missing runtime directory}
case "$(uname -m)" in
 arm64) cpu=aarch64; hash=608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255 ;;
 x86_64) cpu=x86_64; hash=c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995 ;;
 *) exit 1 ;;
esac
cache=${NETMASTER_CACHE:-"$HOME/Library/Caches/NetMaster/build"}
mkdir -p "$cache" "$dest"
fetch() {
    local path="$cache/$1" url="$2" digest="$3"
    if [[ ! -f "$path" ]]; then
        curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 "$url" -o "$path.part"
        mv "$path.part" "$path"
    fi
    [[ $(shasum -a 256 "$path" | cut -d' ' -f1) == "$digest" ]] || { echo "校验失败 $path" >&2; exit 1; }
}
release=20261215
name="cpython-3.12.16%2B$release-$cpu-apple-darwin-install_only_stripped.tar.gz"
fetch "$name" "https://github.com/astral-sh/python-build-standalone/releases/download/$release/$name" "$hash"
fetch "licenses-$release.tar.gz" "https://codeload.github.com/astral-sh/python-build-standalone/tar.gz/refs/tags/$release" 05b0f102c23732e11ebeab2a65e5e16c378cd786eaf59c4337772ec15f023fb0
tar xf "$cache/$name" -C "$dest" --strip-components 1 python/bin/python3.12 python/lib/libpython3.12.dylib python/lib/python3.12
mkdir -p "$dest/licenses"
tar xf "$cache/licenses-$release.tar.gz" -C "$dest/licenses" --strip-components 1 "python-build-standalone-$release/LICENSE*"
cd "$dest"
ln -s python3.12 bin/python3
rm -rf lib/python3.12/{site-packages,tkinter,idlelib,ensurepip} lib/python3.12/lib-dynload/_tkinter*.so
find lib -name '*.so' -exec codesign -f -s - {} \;
codesign -f -s - lib/libpython3.12.dylib
codesign -f -s - bin/python3.12
bin/python3 -IB -c 'import http.client, ssl, ctypes, termios, plistlib'

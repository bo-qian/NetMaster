#!/bin/bash
# Local release API and download fixtures. The installed files come from the real DMG.
set -euo pipefail
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
export VERSION=${2:-0.0.0}
export HOME="$d/home" ZDOTDIR="$d/home" SHELL=/bin/zsh PATH="$d/bin:$PATH" ASSET="$1"
mkdir -p "$HOME" "$d/bin"
printf '#!/bin/bash\nexit 1\n' > "$d/bin/launchctl"
cat > "$d/bin/curl" <<'FAKE'
#!/bin/bash
output=${!#}
case "$output" in
*.json) echo '[{"tag_name":"macos-v'"$VERSION"'","assets":[{"name":"NetMaster-macOS-'"$(uname -m)"'.dmg","digest":"sha256:'"${DIGEST:-$(shasum -a 256 "$ASSET"|cut -d" " -f1)}"'"}]}]' > "$output";;
*) cp "$ASSET" "$output";;
esac
FAKE
chmod +x "$d/bin/"*
if DIGEST=$(printf '%064d' 0) ./bootstrap.sh --beta; then exit 2; fi
test ! -e "$HOME/.netmaster"
if [[ $VERSION == *-beta.* ]]; then
    if ./bootstrap.sh; then exit 3; fi
    test ! -e "$HOME/.netmaster"
fi
./bootstrap.sh --beta
"$HOME/.netmaster/netmaster" update | grep '无需更新'
/usr/libexec/PlistBuddy -c 'Set :NetMasterVersion 0.0.0' "$HOME/Applications/NetMaster.app/Contents/Info.plist"
if [[ $VERSION = *-beta.* ]]; then
    /usr/libexec/PlistBuddy -c 'Set :NetMasterVersion 0.0.0-beta.1' "$HOME/Applications/NetMaster.app/Contents/Info.plist"
fi
if [[ $VERSION != 0.0.0 ]]; then
    "$HOME/.netmaster/netmaster" update
    [[ $("$HOME/.netmaster/netmaster" version) = "$VERSION" ]]
fi
echo yes | "$HOME/.netmaster/netmaster" uninstall

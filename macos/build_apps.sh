#!/bin/bash
# Called by install.sh in the macos source directory.
set -eu
out=${1:?missing build directory}
python=${2:?missing virtual environment}
icons="$out/NetMaster.iconset"
mkdir "$icons"
for size in 16 32 128 256 512; do
    for scale in 1 2; do
        suffix=""
        if [[ $scale == 2 ]]; then suffix="@2x"; fi
        sips -Z "$((size * scale))" ../assets/branding/netmaster-icon.png \
            --out "$icons/icon_${size}x${size}${suffix}.png" >/dev/null
    done
done
iconutil -c icns "$icons" -o "$out/NetMaster.icns"
for name in NetMaster "NetMaster Helper"; do
    app="$out/$name.app"
    contents="$app/Contents"
    mkdir -p "$contents/MacOS" "$contents/Resources"
    cp "$out/NetMaster.icns" "$contents/Resources/"
    "$python" - "$name" "$contents/Info.plist" <<'PY'
import ctypes as c
import os, plistlib, sys

name, path = sys.argv[1:]
main = name == "NetMaster"
info = dict(CFBundleName=name, CFBundleDisplayName=name, CFBundleExecutable=name,
            CFBundleIdentifier="io.github.bo-qian.NetMaster." + ("daemon" if main else "helper"),
            CFBundlePackageType="APPL", CFBundleIconFile="NetMaster.icns", LSUIElement=True)
if main:
    # Resolve the library actually loaded by the venv, including relocated CLT installs.
    class DlInfo(c.Structure):
        _fields_ = [("filename", c.c_char_p), ("base", c.c_void_p),
                    ("symbol", c.c_char_p), ("address", c.c_void_p)]
    data = DlInfo()
    if not c.CDLL(None).dladdr(c.pythonapi.Py_BytesMain, c.byref(data)):
        raise SystemExit("无法定位 Python 动态库")
    info["NetMasterPythonLibrary"] = os.fsdecode(data.filename)
with open(path, "wb") as f:
    plistlib.dump(info, f)
PY
    if [[ $name == NetMaster ]]; then
        xcrun clang -fobjc-arc -framework AppKit Daemon.m -o "$contents/MacOS/$name"
    else
        xcrun swiftc NetworkEvents.swift -o "$contents/MacOS/$name"
    fi
    codesign --force --sign - "$app"
    codesign --verify --strict "$app"
done

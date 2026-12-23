#!/bin/bash
# Called by install.sh in the macos source directory.
set -eu
export MACOSX_DEPLOYMENT_TARGET=13.0
export NETMASTER_VERSION=${NETMASTER_VERSION:-$(cat VERSION)}
out=${1:?missing build directory}
python=${2:?missing virtual environment}
app="$out/NetMaster.app"
contents="$app/Contents"
mkdir -p "$contents/MacOS" "$contents/Resources"
if [[ ${3:-} = portable ]]; then
    bash bundle_runtime.sh "$contents/Resources/runtime"
    mkdir "$contents/Resources/setup"
    cp install.sh runtime_validate.py netmaster_daemon.py trusted.py vault.py netmaster_tui.py capture_payload.py netmaster.plist daemon_config.example.json netmaster ctl.sh uninstall.sh python.sh bootstrap.sh "$contents/Resources/setup/"
    cp ../LICENSE "$contents/Resources/LICENSE"
fi
cp NetMaster.icns "$contents/Resources/"
printf '%s\n' '#!/bin/bash' 'exec "$HOME/.netmaster/netmaster"' > "$contents/Resources/NetMaster.command"
chmod 700 "$contents/Resources/NetMaster.command"
"$python" - "$contents/Info.plist" "${3:-source}" "${NETMASTER_VERSION:-0.0.0}" <<'PY'
import ctypes as c
import os, plistlib, sys

name = "NetMaster"
path, mode, version = sys.argv[1:]
info = dict(CFBundleShortVersionString=version.split("-")[0], CFBundleVersion=version.replace("-beta.", "b"),
            LSMinimumSystemVersion="13.0", NetMasterVersion=version,
            CFBundleName=name, CFBundleDisplayName=name, CFBundleExecutable=name,
            CFBundleIdentifier="io.github.bo-qian.NetMaster.daemon",
            CFBundlePackageType="APPL", CFBundleIconFile="NetMaster.icns", LSUIElement=True)
info["NSLocationUsageDescription"] = "读取 Wi-Fi 名称，用于核对可信校园网、显示连接通知和识别认证窗口。"
info["NSLocationWhenInUseUsageDescription"] = info["NSLocationUsageDescription"]
if mode == "portable":
    info["NetMasterPythonLibrary"] = "bundled"
else:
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
xcrun swiftc -target "$(uname -m)-apple-macosx13.0" Login.swift -o "$contents/MacOS/NetMasterLogin"
codesign --force --sign - "$contents/MacOS/NetMasterLogin"
xcrun clang -mmacosx-version-min=13.0 -fobjc-arc -c Daemon.m -o "$out/Daemon.o"
xcrun swiftc -target "$(uname -m)-apple-macosx13.0" -import-objc-header Daemon.h NetworkEvents.swift Connection.swift "$out/Daemon.o" -o "$contents/MacOS/NetMaster"
for binary in "$contents"/MacOS/*; do
    [[ $(otool -l "$binary" | awk '/minos/{print $2; exit}') = 13.0 ]] || exit 1
done
codesign --force --sign - "$app"
codesign --verify --strict "$app"

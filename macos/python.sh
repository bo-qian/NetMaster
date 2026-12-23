#!/bin/bash
set -eu
runtime="$HOME/Applications/NetMaster.app/Contents/Resources/runtime/bin/python3"
if [[ ! -x "$runtime" ]]; then runtime="$HOME/.netmaster/.venv/bin/python3"; fi
exec "$runtime" -B -E -s "$@"

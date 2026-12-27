#!/usr/bin/env bash
set -eu
root="$(cd "$(dirname "$0")" && pwd)"
export OMNI_KIT_ROOT="${OMNI_KIT_ROOT:-$HOME/kit-app-template/_build/linux-x86_64/release}"
exec python3 -B "$root/web/server.py" "$@"

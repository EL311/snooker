#!/usr/bin/env bash
set -eu
root="$(cd "$(dirname "$0")" && pwd)"
exec python3 -B "$root/web/server.py" "$@"

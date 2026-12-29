#!/usr/bin/env bash
set -euo pipefail
adapter="$(cd "$(dirname "$0")/../.." && pwd)"
exec python3 -B "$adapter/../../packaging/build.py" "$adapter" "$@"

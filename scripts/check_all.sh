#!/usr/bin/env bash
# "main always runs": Python tests, then the web builds that exist.
set -euo pipefail

cd "$(dirname "$0")/.."

if [ -x .venv/bin/pytest ]; then
    PATH="$PWD/.venv/bin:$PATH"
fi

pytest -q

for app in web host/web; do
    if [ -f "$app/package.json" ]; then
        npm --prefix "$app" run build
    fi
done

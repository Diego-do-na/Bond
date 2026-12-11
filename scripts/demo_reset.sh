#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
rm -f "$ROOT_DIR/bond.db"
rm -rf "$ROOT_DIR/outbox"
printf '%s\n' "Se borraron bond.db y outbox/."

#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f .env ]]; then
    cp .env.example .env
    printf '%s\n' "No existe .env: copié .env.example. La demo correrá en modo dry, sin claves." >&2
fi

if [[ ! -x .venv/bin/python ]]; then
    printf '%s\n' "No encuentro .venv/bin/python. Ejecuta primero: make install" >&2
    exit 1
fi
PYTHON_BIN="$ROOT_DIR/.venv/bin/python"

if [[ ! -f data/synthetic/expected.json ]]; then
    printf '%s\n' "Generando datos sintéticos..."
    "$PYTHON_BIN" scripts/gen_synthetic.py --months 6 --seed 42 --out data/synthetic/ --start 2026-06
fi

if ! command -v npm >/dev/null 2>&1; then
    printf '%s\n' "No encuentro npm. Instala Node.js 20 para correr la demo web." >&2
    exit 1
fi
if [[ ! -x web/node_modules/.bin/vite ]]; then
    printf '%s\n' "Faltan las dependencias web. Ejecuta: npm ci --prefix web" >&2
    exit 1
fi
if ! command -v curl >/dev/null 2>&1; then
    printf '%s\n' "No encuentro curl, necesario para comprobar que la demo inició." >&2
    exit 1
fi

# Bandeja: la API vigila esta carpeta; en el video se suelta aquí data/demo_drop/2026-11.csv.
export BOND_WATCH_DIR="${BOND_WATCH_DIR:-$ROOT_DIR/bandeja}"
mkdir -p "$BOND_WATCH_DIR"

API_PID=""
WEB_PID=""

cleanup() {
    trap - EXIT INT TERM
    [[ -z "$API_PID" ]] || kill -TERM "$API_PID" 2>/dev/null || true
    [[ -z "$WEB_PID" ]] || kill -TERM "$WEB_PID" 2>/dev/null || true
    [[ -z "$API_PID" ]] || wait "$API_PID" 2>/dev/null || true
    [[ -z "$WEB_PID" ]] || wait "$WEB_PID" 2>/dev/null || true
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"$PYTHON_BIN" -m uvicorn bond.api.app:create_app --factory --host 127.0.0.1 --port 8000 &
API_PID=$!
npm --prefix web run dev -- --host 127.0.0.1 --port 5173 --strictPort &
WEB_PID=$!

wait_for_url() {
    local url="$1"
    local pid="$2"
    local service="$3"
    local attempt=0

    while (( attempt < 30 )); do
        if curl --silent --fail --max-time 1 "$url" >/dev/null 2>&1; then
            return 0
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            printf 'No inició %s; revisa el error mostrado arriba.\n' "$service" >&2
            return 1
        fi
        sleep 1
        ((attempt += 1))
    done

    printf 'Tiempo de espera agotado al iniciar %s.\n' "$service" >&2
    return 1
}

wait_for_url "http://127.0.0.1:8000/openapi.json" "$API_PID" "Bond API"
wait_for_url "http://127.0.0.1:5173/" "$WEB_PID" "la web"

if command -v open >/dev/null 2>&1; then
    open "http://localhost:5173" >/dev/null 2>&1 || printf '%s\n' "No pude abrir el navegador automáticamente." >&2
elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "http://localhost:5173" >/dev/null 2>&1 &
else
    "$PYTHON_BIN" -c 'import sys, webbrowser; sys.exit(0 if webbrowser.open(sys.argv[1]) else 1)' \
        "http://localhost:5173" || printf '%s\n' "No pude abrir el navegador automáticamente." >&2
fi

printf '%s\n' "Demo lista en http://localhost:5173. Presiona Ctrl+C para detenerla."
printf 'Bandeja vigilada: %s\n' "$BOND_WATCH_DIR"
while kill -0 "$API_PID" 2>/dev/null && kill -0 "$WEB_PID" 2>/dev/null; do
    sleep 1
done

printf '%s\n' "Un servicio de la demo se detuvo; cerrando el restante." >&2
exit 1

#!/usr/bin/env bash

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -euo pipefail

echo "=========================================="
echo "RAG Workbench service start"
echo "=========================================="
echo

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
API_DIR="$PROJECT_ROOT/api"
WEB_DIR="$PROJECT_ROOT/web"
RUN_DIR="$PROJECT_ROOT/scripts/run"
LOG_DIR="${RAGWB_LOG_DIR:-$PROJECT_ROOT/logs}"

mkdir -p "$RUN_DIR" "$LOG_DIR"

if ! command -v uv >/dev/null 2>&1; then
    echo "uv is not installed. Run ./scripts/setup/install.sh first."
    exit 1
fi

if ! command -v npm >/dev/null 2>&1; then
    echo "npm is not installed. Install Node.js and run ./scripts/setup/install.sh first."
    exit 1
fi

if [ ! -x "$API_DIR/.venv/bin/python" ]; then
    echo "Missing API virtual environment: $API_DIR/.venv"
    echo "Run ./scripts/setup/install.sh first."
    exit 1
fi

if [ ! -d "$WEB_DIR/node_modules" ]; then
    echo "Missing Web dependencies: $WEB_DIR/node_modules"
    echo "Run ./scripts/setup/install.sh first."
    exit 1
fi

if [ -f "$RUN_DIR/api.pid" ] || [ -f "$RUN_DIR/web.pid" ]; then
    echo "Service pid files already exist in $RUN_DIR."
    echo "Run ./scripts/stop/stop.sh first if the services are stale."
    exit 1
fi

start_with_process_group() {
    local name="$1"
    local workdir="$2"
    local pid_file="$3"
    local out_log="$4"
    local err_log="$5"
    shift 5

    echo "Starting $name ..."
    if command -v setsid >/dev/null 2>&1; then
        (
            cd "$workdir"
            setsid "$@" >"$out_log" 2>"$err_log" &
            echo $! >"$pid_file"
        )
    else
        (
            cd "$workdir"
            "$@" >"$out_log" 2>"$err_log" &
            echo $! >"$pid_file"
        )
    fi
}

start_with_process_group \
    "API on http://localhost:8080" \
    "$API_DIR" \
    "$RUN_DIR/api.pid" \
    "$LOG_DIR/api.out.log" \
    "$LOG_DIR/api.err.log" \
    uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload

start_with_process_group \
    "Web on http://localhost:9999" \
    "$WEB_DIR" \
    "$RUN_DIR/web.pid" \
    "$LOG_DIR/web.out.log" \
    "$LOG_DIR/web.err.log" \
    npm run dev -- --host 0.0.0.0 --port 9999

echo
echo "Services started."
echo "  Web:  http://localhost:9999"
echo "  API:  http://localhost:8080"
echo "  Docs: http://localhost:8080/docs"
echo
echo "Logs:"
echo "  $LOG_DIR/api.out.log"
echo "  $LOG_DIR/api.err.log"
echo "  $LOG_DIR/web.out.log"
echo "  $LOG_DIR/web.err.log"
echo
echo "Stop services with:"
echo "  ./scripts/stop/stop.sh"
echo

#!/usr/bin/env bash

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -euo pipefail

echo "=========================================="
echo "RAG Workbench service stop"
echo "=========================================="
echo

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
RUN_DIR="$PROJECT_ROOT/scripts/run"

stop_service() {
    local name="$1"
    local pid_file="$RUN_DIR/$name.pid"

    if [ ! -f "$pid_file" ]; then
        echo "$name is not running: missing $pid_file"
        return 0
    fi

    local pid
    pid="$(tr -d '[:space:]' <"$pid_file")"
    if [ -z "$pid" ]; then
        echo "$name pid file is empty. Removing it."
        rm -f "$pid_file"
        return 0
    fi

    if ! kill -0 "$pid" >/dev/null 2>&1; then
        echo "$name process $pid is not running. Removing stale pid file."
        rm -f "$pid_file"
        return 0
    fi

    echo "Stopping $name process group: $pid"
    if ! kill -TERM "-$pid" >/dev/null 2>&1; then
        kill -TERM "$pid" >/dev/null 2>&1 || true
    fi

    for _ in 1 2 3 4 5; do
        if ! kill -0 "$pid" >/dev/null 2>&1; then
            rm -f "$pid_file"
            echo "$name stopped."
            return 0
        fi
        sleep 1
    done

    echo "$name did not stop after TERM. Sending KILL."
    if ! kill -KILL "-$pid" >/dev/null 2>&1; then
        kill -KILL "$pid" >/dev/null 2>&1 || true
    fi
    rm -f "$pid_file"
    echo "$name stopped."
}

stop_service api
stop_service web

stop_project_processes() {
    local root="$PROJECT_ROOT"

    ps -eo pid=,args= | while read -r pid args; do
        case "$args" in
            *"$root"*uvicorn*|*"$root"*vite*|*"$root"*"npm run dev"*)
                if [ "$pid" != "$$" ] && kill -0 "$pid" >/dev/null 2>&1; then
                    echo "Stopping project process: $pid"
                    kill -TERM "$pid" >/dev/null 2>&1 || true
                fi
                ;;
        esac
    done

    sleep 1

    ps -eo pid=,args= | while read -r pid args; do
        case "$args" in
            *"$root"*uvicorn*|*"$root"*vite*|*"$root"*"npm run dev"*)
                if [ "$pid" != "$$" ] && kill -0 "$pid" >/dev/null 2>&1; then
                    echo "Project process $pid did not stop after TERM. Sending KILL."
                    kill -KILL "$pid" >/dev/null 2>&1 || true
                fi
                ;;
        esac
    done
}

stop_port() {
    local name="$1"
    local port="$2"
    local pids=""

    if command -v lsof >/dev/null 2>&1; then
        pids="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
    elif command -v fuser >/dev/null 2>&1; then
        pids="$(fuser "$port"/tcp 2>/dev/null || true)"
    elif command -v ss >/dev/null 2>&1; then
        pids="$(ss -ltnp "sport = :$port" 2>/dev/null | sed -n 's/.*pid=\([0-9][0-9]*\).*/\1/p' | sort -u)"
    fi

    if [ -z "$pids" ]; then
        return 0
    fi

    for pid in $pids; do
        if kill -0 "$pid" >/dev/null 2>&1; then
            echo "Stopping $name listener on port $port: $pid"
            kill -TERM "$pid" >/dev/null 2>&1 || true
        fi
    done

    sleep 1

    for pid in $pids; do
        if kill -0 "$pid" >/dev/null 2>&1; then
            echo "$name listener $pid did not stop after TERM. Sending KILL."
            kill -KILL "$pid" >/dev/null 2>&1 || true
        fi
    done
}

stop_project_processes
stop_port api 8080
stop_port web 9999

echo
echo "Stop completed."
echo

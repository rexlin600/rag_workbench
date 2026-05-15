#!/bin/bash

# RAG Workbench 启动服务脚本
# 支持 Linux 和 macOS

export LANG=C.UTF-8
export LC_ALL=C.UTF-8

echo "=========================================="
echo "RAG Workbench 启动服务"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

resolve_data_dir() {
    if [ -n "${RAGWB_DATA_DIR:-}" ]; then
        printf '%s\n' "$RAGWB_DATA_DIR"
        return
    fi

    case "$(uname -s)" in
        Darwin) printf '%s\n' "$HOME/Library/Application Support/RAG Workbench" ;;
        Linux) printf '%s\n' "${XDG_DATA_HOME:-$HOME/.local/share}/rag-workbench" ;;
        *) printf '%s\n' "$HOME/.local/share/rag-workbench" ;;
    esac
}

resolve_cache_dir() {
    if [ -n "${RAGWB_CACHE_DIR:-}" ]; then
        printf '%s\n' "$RAGWB_CACHE_DIR"
        return
    fi

    case "$(uname -s)" in
        Darwin) printf '%s\n' "$HOME/Library/Caches/RAG Workbench" ;;
        Linux) printf '%s\n' "${XDG_CACHE_HOME:-$HOME/.cache}/rag-workbench" ;;
        *) printf '%s\n' "$HOME/.cache/rag-workbench" ;;
    esac
}

resolve_log_dir() {
    if [ -n "${RAGWB_LOG_DIR:-}" ]; then
        printf '%s\n' "$RAGWB_LOG_DIR"
        return
    fi

    case "$(uname -s)" in
        Darwin) printf '%s\n' "$HOME/Library/Logs/RAG Workbench" ;;
        Linux) printf '%s\n' "${XDG_STATE_HOME:-$HOME/.local/state}/rag-workbench" ;;
        *) printf '%s\n' "$HOME/.local/state/rag-workbench" ;;
    esac
}

DATA_DIR="$(resolve_data_dir)"
CACHE_DIR="$(resolve_cache_dir)"
LOG_ROOT="$(resolve_log_dir)"
SCRIPT_LOG_DIR="$LOG_ROOT/scripts"
mkdir -p "$SCRIPT_LOG_DIR"

cd "$PROJECT_ROOT"

API_PID_FILE="$PROJECT_ROOT/scripts/.api.pid"
WEB_PID_FILE="$PROJECT_ROOT/scripts/.web.pid"

# 检查服务是否已在运行
if [ -f "$API_PID_FILE" ]; then
    API_PID=$(cat "$API_PID_FILE")
    if ps -p "$API_PID" > /dev/null 2>&1; then
        echo "API 服务已在运行 (PID: $API_PID)"
        echo "如需重启，请先运行 ./scripts/stop.sh"
        exit 1
    else
        rm -f "$API_PID_FILE"
    fi
fi

if [ -f "$WEB_PID_FILE" ]; then
    WEB_PID=$(cat "$WEB_PID_FILE")
    if ps -p "$WEB_PID" > /dev/null 2>&1; then
        echo "Web 服务已在运行 (PID: $WEB_PID)"
        echo "如需重启，请先运行 ./scripts/stop.sh"
        exit 1
    else
        rm -f "$WEB_PID_FILE"
    fi
fi

echo "启动 API 服务..."
if [ ! -f "$PROJECT_ROOT/api/.env" ]; then
    if [ -f "$PROJECT_ROOT/api/.env.example" ]; then
        cp "$PROJECT_ROOT/api/.env.example" "$PROJECT_ROOT/api/.env"
        echo "已创建 api/.env，请编辑后重新运行"
        exit 1
    else
        echo "未找到 api/.env.example"
        exit 1
    fi
fi

API_DEBUG="$(grep -E '^DEBUG=' "$PROJECT_ROOT/api/.env" | tail -n 1 | cut -d '=' -f 2- | tr -d '\r' | tr '[:upper:]' '[:lower:]')"
API_RELOAD_ARGS=()
if [ "$API_DEBUG" = "true" ]; then
    API_RELOAD_ARGS=(--reload --timeout-graceful-shutdown 3)
fi

echo "运行时目录:"
echo "  data:  $DATA_DIR"
echo "  cache: $CACHE_DIR"
echo "  log:   $LOG_ROOT"

cd "$PROJECT_ROOT/api"
uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 "${API_RELOAD_ARGS[@]}" > "$SCRIPT_LOG_DIR/api.log" 2>&1 &
API_PID=$!
echo $API_PID > "$API_PID_FILE"

echo "等待 API 服务就绪..."
WAIT_COUNT=0
while [ $WAIT_COUNT -lt 60 ]; do
    if lsof -i :8080 >/dev/null 2>&1 || netstat -an 2>/dev/null | grep :8080 | grep LISTEN >/dev/null 2>&1; then
        break
    fi
    sleep 1
    WAIT_COUNT=$((WAIT_COUNT + 1))
done

if [ $WAIT_COUNT -ge 60 ]; then
    echo "API 服务启动超时"
    exit 1
fi

echo "API 服务已启动 (PID: $API_PID)"
echo "  文档地址: http://localhost:8080/docs"

echo ""
echo "启动 Web 服务..."
cd "$PROJECT_ROOT/web"
npm run dev > "$SCRIPT_LOG_DIR/web.log" 2>&1 &
WEB_PID=$!
echo $WEB_PID > "$WEB_PID_FILE"

echo "等待 Web 服务就绪..."
WAIT_COUNT=0
while [ $WAIT_COUNT -lt 30 ]; do
    if lsof -i :9999 >/dev/null 2>&1 || netstat -an 2>/dev/null | grep :9999 | grep LISTEN >/dev/null 2>&1; then
        break
    fi
    sleep 1
    WAIT_COUNT=$((WAIT_COUNT + 1))
done

if [ $WAIT_COUNT -ge 30 ]; then
    echo "Web 服务启动超时"
    exit 1
fi

echo "Web 服务已启动 (PID: $WEB_PID)"
echo "  访问地址: http://localhost:9999"

echo ""
echo "=========================================="
echo "所有服务已启动！"
echo "=========================================="
echo ""
echo "API 服务: http://localhost:8080/docs"
echo "Web 界面: http://localhost:9999"
echo "日志目录: $SCRIPT_LOG_DIR"
echo ""
echo "停止服务请运行: ./scripts/stop.sh"
echo ""

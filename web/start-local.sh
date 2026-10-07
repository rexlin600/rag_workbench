#!/usr/bin/env bash
# RAG Workbench 前端本地启动（只起 Vite）
# 用法: ./start-local.sh
# 后端请另开终端: src/rag_workbench/start-local.sh
#
# 可选:
#   SKIP_SYNC=1          跳过 install.sh
#   FRONTEND_PORT        覆盖 src/rag_workbench/.env 的 FRONTEND_PORT

set -euo pipefail

export LANG="${LANG:-C.UTF-8}"
export LC_ALL="${LC_ALL:-C.UTF-8}"

WEB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$WEB_DIR/.." && pwd)"
INSTALL_SH="$ROOT_DIR/scripts/install.sh"
DEFAULT_FRONTEND_PORT=9999

export FORCE_COLOR="${FORCE_COLOR:-1}"
export LOG_COLOR="${LOG_COLOR:-1}"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[✗]${NC} $*"; }

FRONTEND_PID=""

# 递归杀掉整棵进程树（FRONTEND_PID 是子 shell，npm/vite 是孙进程）
kill_tree() {
    local pid="$1" child
    for child in $(pgrep -P "$pid" 2>/dev/null); do
        kill_tree "$child"
    done
    kill "$pid" 2>/dev/null || true
}

cleanup() {
    trap - INT TERM EXIT
    echo ""
    echo "正在停止前端..."
    if [[ -n "${FRONTEND_PID}" ]] && kill -0 "${FRONTEND_PID}" 2>/dev/null; then
        kill_tree "${FRONTEND_PID}"
    fi
    pkill -P $$ 2>/dev/null || true
    wait 2>/dev/null || true
    info "已停止"
}

read_dotenv() {
    local file="$1" key="$2" default="$3"
    local line value=""
    if [[ -f "$file" ]]; then
        line="$(grep -E "^[[:space:]]*${key}=" "$file" | grep -v '^[[:space:]]*#' | tail -n1 || true)"
        if [[ -n "$line" ]]; then
            value="${line#*=}"
            value="${value%%$'\r'}"
            value="${value%\"}"
            value="${value#\"}"
            value="${value%\'}"
            value="${value#\'}"
            value="${value#"${value%%[![:space:]]*}"}"
            value="${value%"${value##*[![:space:]]}"}"
        fi
    fi
    echo "${value:-$default}"
}

port_is_open() {
    local port="$1"
    if command -v python3 >/dev/null 2>&1; then
        python3 - "$port" <<'PY'
import socket, sys
port = int(sys.argv[1])
try:
    with socket.create_connection(("127.0.0.1", port), timeout=0.3):
        raise SystemExit(0)
except OSError:
    raise SystemExit(1)
PY
    else
        # 无 python3 时回退到 bash 内建 /dev/tcp 探测
        (exec 3<> "/dev/tcp/127.0.0.1/${port}") 2>/dev/null
    fi
}

wait_for_port() {
    local port="$1" name="$2" tries="${3:-40}"
    local i
    for ((i = 1; i <= tries; i++)); do
        if port_is_open "$port"; then
            return 0
        fi
        sleep 0.25
    done
    error "${name} 未在端口 ${port} 就绪"
    return 1
}

echo "=========================================="
echo "  RAG Workbench — 前端"
echo "=========================================="
echo ""

if [[ "${SKIP_SYNC:-0}" != "1" ]]; then
    if [[ ! -f "$INSTALL_SH" ]]; then
        error "缺少 $INSTALL_SH"
        exit 1
    fi
    "$INSTALL_SH" ensure-frontend
    echo ""
else
    warn "SKIP_SYNC=1，跳过依赖安装"
    echo ""
fi

if [[ ! -f "$WEB_DIR/package.json" ]]; then
    error "缺少前端工程: $WEB_DIR/package.json"
    exit 1
fi

FRONTEND_PORT="${FRONTEND_PORT:-$(read_dotenv "$ROOT_DIR/src/rag_workbench/.env" FRONTEND_PORT "$DEFAULT_FRONTEND_PORT")}"

trap cleanup INT TERM EXIT

# 预检: 端口已被占用时直接报错，避免 --strictPort 下 vite 静默失败
if port_is_open "$FRONTEND_PORT"; then
    error "端口 ${FRONTEND_PORT} 已被占用 (PID: $(lsof -ti tcp:"$FRONTEND_PORT" -sTCP:LISTEN 2>/dev/null | tr '\n' ' '))"
    error "可执行 lsof -ti tcp:${FRONTEND_PORT} | xargs kill 清理后重试"
    exit 1
fi

echo "── 启动前端 ──────────────────────────────"
echo "工作目录: $WEB_DIR"
echo "按 Ctrl+C 停止"
echo "------------------------------------------"
echo ""

(
    cd "$WEB_DIR"
    npm run dev -- --host 127.0.0.1 --port "$FRONTEND_PORT" --strictPort
) &
FRONTEND_PID=$!

if ! wait_for_port "$FRONTEND_PORT" "前端"; then
    error "前端启动失败，请检查上方日志"
    exit 1
fi
info "前端已启动  http://127.0.0.1:${FRONTEND_PORT}"
echo ""
echo "=========================================="
echo "  打开页面: http://127.0.0.1:${FRONTEND_PORT}"
echo "  后端请另开终端: $ROOT_DIR/src/rag_workbench/start-local.sh"
echo "=========================================="
echo ""

wait

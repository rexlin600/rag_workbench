#!/usr/bin/env bash
# RAG Workbench 后端本地启动（API + 评测 worker + 文档加工 worker）
# 用法: ./start-local.sh
# 前端请另开终端: web/start-local.sh
#
# 可选:
#   SKIP_SYNC=1          跳过 install.sh
#   HOST / PORT          覆盖监听地址与端口
#   WORKERS=N            N>1 时以多 worker 无热重载启动（稳定模式）；
#                        默认 1 = 单 worker + --reload
#   SKIP_WORKERS=1       不启动评测 / 文档加工 worker（调试用）
#   START_EVAL_WORKER=1  启动评测 worker（默认不启动；前端评测分析目录/页面
#                        随 worker 存活探测自动显隐，无需改前端配置）

set -euo pipefail

export LANG="${LANG:-C.UTF-8}"
export LC_ALL="${LC_ALL:-C.UTF-8}"

BACKEND_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # backend/
REPO_DIR="$(cd "$BACKEND_DIR/.." && pwd)"                     # 仓库根
ROOT_DIR="$BACKEND_DIR"
INSTALL_SH="$ROOT_DIR/scripts/install.sh"
DEFAULT_BACKEND_PORT=18080

export FORCE_COLOR="${FORCE_COLOR:-1}"
export LOG_COLOR="${LOG_COLOR:-1}"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[✗]${NC} $*"; }

BACKEND_PID=""
EVAL_WORKER_PID=""
GRAPH_WORKER_PID=""

cleanup() {
    trap - INT TERM EXIT
    echo ""
    echo "正在停止后端..."
    for pid in "${EVAL_WORKER_PID}" "${GRAPH_WORKER_PID}" "${BACKEND_PID}"; do
        if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null || true
        fi
    done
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
    local py="${VENV_PYTHON:-}"
    if [[ -z "$py" || ! -x "$py" ]]; then
        py="$(command -v python3 || command -v python || true)"
    fi
    [[ -z "$py" ]] && return 1
    "$py" - "$port" <<'PY'
import socket, sys
port = int(sys.argv[1])
try:
    with socket.create_connection(("127.0.0.1", port), timeout=0.3):
        raise SystemExit(0)
except OSError:
    raise SystemExit(1)
PY
}

wait_for_port() {
    local port="$1" name="$2" tries="${3:-40}"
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
echo "  RAG Workbench — 后端"
echo "=========================================="
echo ""

if [[ "${SKIP_SYNC:-0}" != "1" ]]; then
    if [[ ! -f "$INSTALL_SH" ]]; then
        error "缺少 $INSTALL_SH"
        exit 1
    fi
    "$INSTALL_SH" ensure-backend
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
    echo ""
else
    warn "SKIP_SYNC=1，跳过依赖安装"
    echo ""
fi

VENV_PYTHON="$ROOT_DIR/.venv/bin/python"
if [[ ! -x "$VENV_PYTHON" ]]; then
    error "未找到虚拟环境 Python: $VENV_PYTHON"
    echo "请先执行: $ROOT_DIR/scripts/install.sh"
    exit 1
fi

info "使用虚拟环境: $VENV_PYTHON"
echo ""

HOST="${HOST:-$(read_dotenv "$ROOT_DIR/.env" HOST 0.0.0.0)}"
PORT="${PORT:-$(read_dotenv "$ROOT_DIR/.env" PORT "$DEFAULT_BACKEND_PORT")}"
WORKERS="${WORKERS:-1}"

if [[ ! -f "$ROOT_DIR/server/main.py" ]]; then
    error "缺少 $ROOT_DIR/server/main.py"
    exit 1
fi

export PYTHONPATH="$ROOT_DIR${PYTHONPATH:+:$PYTHONPATH}"

trap cleanup INT TERM EXIT

# uvicorn 的 --reload 与 --workers 互斥：dev 默认单 worker 热重载
UVICORN_ARGS=(--host "$HOST" --port "$PORT" --timeout-graceful-shutdown 3 --app-dir "$ROOT_DIR")
if [[ "$WORKERS" -gt 1 ]]; then
    UVICORN_ARGS+=(--workers "$WORKERS")
    warn "WORKERS=$WORKERS 稳定模式：无热重载"
else
    UVICORN_ARGS+=(--reload)
fi

# ── 数据库迁移前置：单点执行一次，API / worker 不再并发抢迁移锁 ──
# 迁移失败立即中止（schema 未就绪时进程起了也没意义）；成功后设置
# RAGWB_SCHEMA_READY=1，后续进程 init_db 走只读快速路径（见 database.init_db）。
echo "── 数据库迁移前置 ────────────────────────"
if ! (cd "$ROOT_DIR" && PYTHONUNBUFFERED=1 "$VENV_PYTHON" -m foundation.migrate); then
    error "数据库迁移失败，中止启动（详见上方日志）"
    exit 1
fi
export RAGWB_SCHEMA_READY=1
info "数据库迁移完成（后续进程走快速路径，不抢迁移锁）"
echo ""

echo "── 启动后端 ──────────────────────────────"
echo "工作目录: $ROOT_DIR"
echo "按 Ctrl+C 停止"
echo "------------------------------------------"
echo ""

(
    cd "$ROOT_DIR"
    PYTHONUNBUFFERED=1 "$VENV_PYTHON" -m uvicorn server.main:app "${UVICORN_ARGS[@]}"
) &
BACKEND_PID=$!

if ! wait_for_port "$PORT" "后端 API"; then
    error "后端启动失败，请检查上方日志、.env 以及 PostgreSQL / Redis"
    exit 1
fi
info "后端已启动  http://127.0.0.1:${PORT}/docs （Scalar）"
echo ""

if [[ "${SKIP_WORKERS:-0}" != "1" ]]; then
    if [[ "${START_EVAL_WORKER:-0}" == "1" ]]; then
        (
            cd "$ROOT_DIR"
            PYTHONUNBUFFERED=1 "$VENV_PYTHON" -m eval_runner
        ) &
        EVAL_WORKER_PID=$!
        info "评测 worker 已启动（PID ${EVAL_WORKER_PID}）"
    else
        # 默认不启动：前端评测分析目录/页面随 worker 存活探测自动隐藏
        info "评测 worker 未启动（START_EVAL_WORKER=1 开启，前端评测分析入口随之自动出现）"
    fi

    (
        cd "$ROOT_DIR"
        PYTHONUNBUFFERED=1 "$VENV_PYTHON" -m ingest
    ) &
    GRAPH_WORKER_PID=$!
    info "图谱构建 worker 已启动（PID ${GRAPH_WORKER_PID}）"
    echo ""
fi

echo "=========================================="
echo "  API 文档 (Scalar): http://127.0.0.1:${PORT}/docs"
echo "  前端请另开终端: $REPO_DIR/web/start-local.sh"
echo "=========================================="
echo ""

wait

#!/usr/bin/env bash
# RAG Workbench 后端本地启动（API + 评测 worker）
# 用法: ./start-local.sh
# 前端请另开终端: web/start-local.sh
#
# 可选:
#   SKIP_SYNC=1          跳过 install.sh
#   HOST / PORT          覆盖监听地址与端口
#   WORKERS=N            N>1 时以多 worker 无热重载启动（稳定模式，
#                        验证并发隔离与真实体验）；默认 1 = 单 worker + --reload
#   SKIP_EVAL_WORKER=1   不启动评测 worker（调试用）

set -euo pipefail

export LANG="${LANG:-C.UTF-8}"
export LC_ALL="${LC_ALL:-C.UTF-8}"

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SRC_DIR/../.." && pwd)"
INSTALL_SH="$ROOT_DIR/scripts/install.sh"
# .env 未设 PORT 时的兜底；实际端口以 src/rag_workbench/.env 为准
DEFAULT_BACKEND_PORT=8080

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
WORKER_PID=""

cleanup() {
    trap - INT TERM EXIT
    echo ""
    echo "正在停止后端..."
    if [[ -n "${WORKER_PID}" ]] && kill -0 "${WORKER_PID}" 2>/dev/null; then
        kill "${WORKER_PID}" 2>/dev/null || true
    fi
    if [[ -n "${BACKEND_PID}" ]] && kill -0 "${BACKEND_PID}" 2>/dev/null; then
        kill "${BACKEND_PID}" 2>/dev/null || true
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
    # 不用裸 python：交互 shell 常有 alias/pyenv，搬迁后的 activate 也可能污染 PATH
    local py="${VENV_PYTHON:-}"
    if [[ -z "$py" || ! -x "$py" ]]; then
        py="$(command -v python3 || command -v python || true)"
    fi
    if [[ -z "$py" ]]; then
        return 1
    fi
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
echo "  RAG Workbench — 后端"
echo "=========================================="
echo ""

if [[ "${SKIP_SYNC:-0}" != "1" ]]; then
    if [[ ! -f "$INSTALL_SH" ]]; then
        error "缺少 $INSTALL_SH"
        exit 1
    fi
    SKIP_FRONTEND=1 "$INSTALL_SH" ensure
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
    echo ""
else
    warn "SKIP_SYNC=1，跳过依赖安装"
    echo ""
fi

VENV_PYTHON="$SRC_DIR/.venv/bin/python"
if [[ ! -x "$VENV_PYTHON" ]]; then
    error "未找到虚拟环境 Python: $VENV_PYTHON"
    echo "请先执行: $ROOT_DIR/scripts/install.sh"
    exit 1
fi

# 项目目录搬迁后，旧 .venv 的 activate / 脚本 shebang 仍指向原路径，
# source activate 会把失效 PATH 插到最前，导致落到系统/pyenv Python。
# 因此这里不用 activate，始终用当前目录下的解释器。
if grep -q "VIRTUAL_ENV=.*" "$SRC_DIR/.venv/bin/activate" 2>/dev/null \
    && ! grep -Fq "VIRTUAL_ENV='$SRC_DIR/.venv'" "$SRC_DIR/.venv/bin/activate" 2>/dev/null; then
    warn "检测到 .venv 路径已过期（项目可能曾搬迁），正在重建虚拟环境..."
    rm -rf "$SRC_DIR/.venv"
    SKIP_FRONTEND=1 "$INSTALL_SH" ensure
    if [[ ! -x "$VENV_PYTHON" ]]; then
        error "重建虚拟环境失败: $VENV_PYTHON"
        exit 1
    fi
    echo ""
fi

info "使用虚拟环境: $VENV_PYTHON"
echo ""

HOST="${HOST:-$(read_dotenv "$SRC_DIR/.env" HOST 0.0.0.0)}"
PORT="${PORT:-$(read_dotenv "$SRC_DIR/.env" PORT "$DEFAULT_BACKEND_PORT")}"
WORKERS="${WORKERS:-1}"

if [[ ! -f "$SRC_DIR/main.py" ]]; then
    error "缺少 $SRC_DIR/main.py"
    exit 1
fi

export PYTHONPATH="$(cd "$SRC_DIR/.." && pwd)${PYTHONPATH:+:$PYTHONPATH}"

trap cleanup INT TERM EXIT

# uvicorn 的 --reload 与 --workers 互斥：dev 默认单 worker 热重载；
# WORKERS>1 走稳定模式（无热重载），验证多 worker 隔离
UVICORN_ARGS=(--host "$HOST" --port "$PORT" --timeout-graceful-shutdown 3 --app-dir "$(cd "$SRC_DIR/.." && pwd)")
if [[ "$WORKERS" -gt 1 ]]; then
    UVICORN_ARGS+=(--workers "$WORKERS")
    warn "WORKERS=$WORKERS 稳定模式：无热重载"
else
    UVICORN_ARGS+=(--reload)
fi

echo "── 启动后端 ──────────────────────────────"
echo "工作目录: $SRC_DIR"
echo "按 Ctrl+C 停止"
echo "------------------------------------------"
echo ""

(
    cd "$SRC_DIR"
    PYTHONUNBUFFERED=1 "$VENV_PYTHON" -m uvicorn rag_workbench.main:app "${UVICORN_ARGS[@]}"
) &
BACKEND_PID=$!

if ! wait_for_port "$PORT" "后端 API"; then
    error "后端启动失败，请检查上方日志、.env 以及 PostgreSQL / Redis"
    exit 1
fi
info "后端已启动  http://127.0.0.1:${PORT}/docs （Scalar）"
echo ""

if [[ "${SKIP_EVAL_WORKER:-0}" != "1" ]]; then
    (
        cd "$SRC_DIR"
        PYTHONUNBUFFERED=1 "$VENV_PYTHON" -m rag_workbench.eval_worker
    ) &
    WORKER_PID=$!
    info "后台 worker 已启动（评测 + 图谱构建，PID ${WORKER_PID}，日志见 runtime/logs/eval_worker.log）"
    echo ""
fi
echo "=========================================="
echo "  API 文档 (Scalar): http://127.0.0.1:${PORT}/docs"
echo "  前端请另开终端: $ROOT_DIR/web/start-local.sh"
echo "=========================================="
echo ""

wait

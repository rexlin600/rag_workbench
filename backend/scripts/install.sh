#!/usr/bin/env bash
# RAG Workbench 依赖安装/卸载脚本
# 用法:
#   ./scripts/install.sh           完整安装（默认）
#   ./scripts/install.sh install   同上
#   ./scripts/install.sh ensure    同步后端 + 前端依赖
#   ./scripts/install.sh ensure-backend   只同步后端依赖
#   ./scripts/install.sh ensure-frontend  只同步前端依赖
#   ./scripts/install.sh clean     删除 .venv 和 node_modules
#
# 可选环境变量:
#   SKIP_FRONTEND=1     只处理后端
#   FORCE_NPM=1         ensure 模式下仍强制 npm ci
#   UV_DEFAULT_INDEX    覆盖默认 PyPI 源（默认清华 tuna）

set -euo pipefail

export LANG="${LANG:-C.UTF-8}"
export LC_ALL="${LC_ALL:-C.UTF-8}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # backend/scripts/
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"                  # backend/
ROOT_DIR="$(cd "$BACKEND_DIR/.." && pwd)"                    # 仓库根
SRC_DIR="$BACKEND_DIR"                                       # pyproject/.venv/.env 所在
WEB_DIR="$ROOT_DIR/web"

export UV_DEFAULT_INDEX="${UV_DEFAULT_INDEX:-https://pypi.tuna.tsinghua.edu.cn/simple}"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[✗]${NC} $*"; }

detect_os() {
    local os arch
    os="$(uname -s 2>/dev/null || echo unknown)"
    arch="$(uname -m 2>/dev/null || echo unknown)"
    info "运行环境: ${os} / ${arch}"
    echo "  torch / onnxruntime 等平台依赖由 uv 按 pyproject.toml 的标记自动选择"
    echo "  PyPI 源: ${UV_DEFAULT_INDEX}"
    case "$os" in
        Darwin|Linux) ;;
        MINGW*|MSYS*|CYGWIN*)
            warn "当前脚本按 Unix 环境编写，Windows 请在 WSL / Git Bash 下运行"
            ;;
        *)
            warn "未识别的操作系统，将按通用路径继续安装"
            ;;
    esac
}

ensure_uv() {
    if command -v uv >/dev/null 2>&1; then
        info "uv $(uv --version 2>/dev/null | head -1)"
        return
    fi
    warn "uv 未安装，正在安装..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
    if ! command -v uv >/dev/null 2>&1; then
        error "uv 安装失败，请手动安装: https://docs.astral.sh/uv/"
        exit 1
    fi
    info "uv $(uv --version 2>/dev/null | head -1)"
}

ensure_node() {
    if ! command -v node >/dev/null 2>&1; then
        error "Node.js 未安装"
        echo "  macOS:   brew install node"
        echo "  Ubuntu:  sudo apt-get install nodejs npm"
        echo "  其他:    https://nodejs.org/"
        exit 1
    fi
    if ! command -v npm >/dev/null 2>&1; then
        error "npm 未安装"
        exit 1
    fi
    info "Node.js $(node -v) / npm $(npm -v)"
}

ensure_env_file() {
    local dest="$1" example="$2" label="$3"
    if [[ -f "$dest" ]]; then
        info "${label} .env 已存在"
    else
        if [[ -f "$example" ]]; then
            cp "$example" "$dest"
            warn "已从 .env.example 生成 ${label} .env，请按需填写"
        else
            warn "${label} 缺少 .env 与 .env.example，跳过"
            return
        fi
    fi
    ensure_master_key "$dest"
}

# MASTER_KEY（凭据 AES-256-GCM 根密钥）：.env 缺失/为空时生成一次写入（用户决策 #8：
# 简化管理——不做双活轮换；密文与密钥同机同文件，泄露面等同 .env 本身）
ensure_master_key() {
    local env_file="$1"
    if grep -qE '^MASTER_KEY=.+' "$env_file" 2>/dev/null; then
        return
    fi
    local generated
    generated="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))' 2>/dev/null || openssl rand -base64 48 | tr -d '\n')"
    if [[ -z "$generated" ]]; then
        warn "无法生成 MASTER_KEY（缺 python3/openssl），请手动填写 $env_file"
        return
    fi
    if grep -qE '^MASTER_KEY=' "$env_file" 2>/dev/null; then
        if [[ "$(uname)" == "Darwin" ]]; then
            sed -i '' "s|^MASTER_KEY=.*|MASTER_KEY=${generated}|" "$env_file"
        else
            sed -i "s|^MASTER_KEY=.*|MASTER_KEY=${generated}|" "$env_file"
        fi
    else
        printf '\n# 凭据加密根密钥（install 自动生成；轮换会使既有密文不可解）\nMASTER_KEY=%s\n' "$generated" >> "$env_file"
    fi
    info "已生成 MASTER_KEY 写入 $env_file"
}

install_backend() {
    local mode="$1"
    echo "── Step 1: 后端依赖 ──────────────────────"
    echo ""
    if [[ ! -f "$SRC_DIR/pyproject.toml" ]]; then
        error "缺少 $SRC_DIR/pyproject.toml"
        exit 1
    fi
    (
        cd "$SRC_DIR"
        echo "安装核心依赖 + 开发依赖（源: ${UV_DEFAULT_INDEX}）..."
        if [[ "$mode" == "ensure" ]]; then
            uv sync --dev --frozen --default-index "$UV_DEFAULT_INDEX"
        else
            uv sync --dev --default-index "$UV_DEFAULT_INDEX"
        fi
    )
    echo ""
    info "后端依赖安装完成"
    echo ""
}

install_frontend() {
    local mode="$1"
    echo "── Step 2: 前端依赖 ──────────────────────"
    echo ""
    if [[ ! -f "$WEB_DIR/package.json" ]]; then
        warn "尚未合并前端（缺少 $WEB_DIR/package.json），跳过 npm"
        echo ""
        return
    fi

    local node_major
    node_major="$(node -e "console.log(process.versions.node.split('.')[0])")"
    if [[ "$node_major" -lt 16 ]]; then
        warn "Node.js $(node -v) 版本过低，建议 >= 16"
    fi

    if [[ "$mode" == "ensure" && "${FORCE_NPM:-0}" != "1" && -d "$WEB_DIR/node_modules" ]]; then
        info "node_modules 已存在，跳过 npm（FORCE_NPM=1 可强制重装）"
        echo ""
        return
    fi

    (
        cd "$WEB_DIR"
        if [[ -f package-lock.json ]]; then
            echo "检测到 lockfile，使用 npm ci..."
            if ! npm ci --no-audit; then
                warn "npm ci 失败，回退 npm install..."
                npm install --no-audit
            fi
        else
            npm install --no-audit
        fi
    )
    echo ""
    info "前端依赖安装完成"
    echo ""
}

cmd_install() {
    local mode="${1:-full}"
    local scope="${2:-all}"
    local do_backend=0
    local do_frontend=0

    case "$scope" in
        all)
            do_backend=1
            if [[ "${SKIP_FRONTEND:-0}" != "1" ]]; then
                do_frontend=1
            fi
            ;;
        backend) do_backend=1 ;;
        frontend) do_frontend=1 ;;
        *)
            error "未知依赖范围: $scope"
            exit 1
            ;;
    esac

    echo "=========================================="
    case "$scope" in
        backend)  echo "  RAG Workbench — 后端依赖" ;;
        frontend) echo "  RAG Workbench — 前端依赖" ;;
        *)
            if [[ "$mode" == "ensure" ]]; then
                echo "  RAG Workbench — 同步依赖"
            else
                echo "  RAG Workbench — 依赖安装"
            fi
            ;;
    esac
    echo "=========================================="
    echo ""

    if [[ "$do_backend" == "1" ]]; then
        detect_os
        echo ""
        ensure_uv
        echo ""
        ensure_env_file "$SRC_DIR/.env" "$SRC_DIR/.env.example" "后端"
        echo ""
    fi
    if [[ "$do_frontend" == "1" && -f "$WEB_DIR/package.json" ]]; then
        ensure_node
        echo ""
    fi

    if [[ "$do_backend" == "1" ]]; then
        install_backend "$mode"
    fi
    if [[ "$do_frontend" == "1" ]]; then
        install_frontend "$mode"
    elif [[ "$scope" == "all" && "${SKIP_FRONTEND:-0}" == "1" ]]; then
        warn "SKIP_FRONTEND=1，跳过前端依赖"
        echo ""
    fi

    echo "=========================================="
    echo "  RAG Workbench 依赖就绪"
    echo "=========================================="
    echo ""
    if [[ "$mode" != "ensure" ]]; then
        echo "后续步骤："
        echo "  1. 空库初始化:"
        echo "     createdb rag_workbench"
        echo "     psql -d rag_workbench -f backend/sql/schema.sql"
        echo "     psql -d rag_workbench -f backend/sql/init.sql"
        echo "     （已有旧库时同样：schema.sql 会重建业务表，再跑 init.sql 写入目录种子）"
        echo "  2. 启动后端: backend/start-local.sh"
        echo "  3. 启动前端: web/start-local.sh"
        echo ""
    fi
}

cmd_clean() {
    echo "=========================================="
    echo "  RAG Workbench — 清理依赖"
    echo "=========================================="
    echo ""

    if [[ -d "$SRC_DIR/.venv" ]]; then
        echo "删除 .venv..."
        rm -rf "$SRC_DIR/.venv"
        info "后端 .venv 已删除"
    else
        info "后端 .venv 不存在，跳过"
    fi

    if [[ -d "$WEB_DIR/node_modules" ]]; then
        echo "删除 node_modules..."
        rm -rf "$WEB_DIR/node_modules"
        info "前端 node_modules 已删除"
    else
        info "前端 node_modules 不存在，跳过"
    fi

    echo ""
    echo "=========================================="
    echo "  清理完成"
    echo "=========================================="
    echo ""
    echo "重新安装: ./scripts/install.sh"
    echo ""
}

case "${1:-install}" in
    install) cmd_install full all ;;
    ensure) cmd_install ensure all ;;
    ensure-backend) cmd_install ensure backend ;;
    ensure-frontend) cmd_install ensure frontend ;;
    clean|uninstall) cmd_clean ;;
    *)
        echo "用法: $0 {install|ensure|ensure-backend|ensure-frontend|clean}"
        echo ""
        echo "  install   完整安装后端 + 前端依赖（默认）"
        echo "  ensure    同步后端 + 前端依赖"
        echo "  ensure-backend   只同步后端依赖"
        echo "  ensure-frontend  只同步前端依赖"
        echo "  clean     删除 .venv 和 node_modules"
        exit 1
        ;;
esac

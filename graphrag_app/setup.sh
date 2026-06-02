#!/bin/bash
# GraphragApp 依赖安装/卸载脚本
# 用途：安装或卸载后端（Python）和前端（Node.js）依赖

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC_DIR="$SCRIPT_DIR/src/graphrag_app"
WEB_DIR="$SCRIPT_DIR/web"

# ── 颜色 ──────────────────────────────────────────────
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[✗]${NC} $*"; }

# ── 安装 ──────────────────────────────────────────────

cmd_install() {
    echo "=========================================="
    echo "  GraphragApp — 依赖安装"
    echo "=========================================="
    echo ""

    # ── 检查工具 ─────────────────────────────────────
    if ! command -v uv >/dev/null 2>&1; then
        warn "uv 未安装，正在安装..."
        curl -LsSf https://astral.sh/uv/install.sh | sh
        export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
        if ! command -v uv >/dev/null 2>&1; then
            error "uv 安装失败，请手动安装: https://docs.astral.sh/uv/"
            exit 1
        fi
    fi
    info "uv $(uv --version 2>/dev/null | head -1)"

    if ! command -v node >/dev/null 2>&1; then
        error "Node.js 未安装"
        echo "  macOS:   brew install node"
        echo "  Ubuntu:  sudo apt-get install nodejs npm"
        exit 1
    fi

    if ! command -v npm >/dev/null 2>&1; then
        error "npm 未安装"
        exit 1
    fi
    info "Node.js $(node -v) / npm $(npm -v)"
    echo ""

    # ── 检查 .env ────────────────────────────────────
    if [ ! -f "$SRC_DIR/.env" ]; then
        if [ -f "$SRC_DIR/.env.example" ]; then
            cp "$SRC_DIR/.env.example" "$SRC_DIR/.env"
            warn ".env 已从 .env.example 复制，请配置以下变量："
            echo "  - DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME"
            echo "  - REDIS_HOST, REDIS_PORT"
            echo "  - JWT_SECRET_KEY（必填）"
            echo "  - LLM / Embedding / Rerank 相关 API Key"
        else
            warn ".env.example 不存在，跳过"
        fi
    else
        info ".env 已存在"
    fi
    echo ""

    # ── 安装后端依赖 ─────────────────────────────────
    echo "── Step 1: 后端依赖 ──────────────────────"
    echo ""
    cd "$SRC_DIR"

    if [ ! -f "pyproject.toml" ]; then
        error "缺少 pyproject.toml"
        exit 1
    fi

    echo "安装核心依赖 + 开发依赖..."
    uv sync --extra dev

    # 可选依赖
    for extra in torch eval; do
        echo "安装可选依赖 [$extra]..."
        if uv sync --extra "$extra" 2>/dev/null; then
            info "[$extra] 已安装"
        else
            warn "[$extra] 安装失败，如不需要可忽略"
        fi
    done

    echo ""
    info "后端依赖安装完成"
    echo ""

    # ── 安装前端依赖 ─────────────────────────────────
    echo "── Step 2: 前端依赖 ──────────────────────"
    echo ""
    cd "$WEB_DIR"

    if [ ! -f "package.json" ]; then
        error "缺少 package.json"
        exit 1
    fi

    NODE_MAJOR=$(node -e "console.log(process.versions.node.split('.')[0])")
    if [ "$NODE_MAJOR" -lt 16 ]; then
        warn "Node.js $(node -v) 版本过低，建议 >= 16"
    fi

    if [ -f "package-lock.json" ]; then
        echo "检测到 lockfile，使用 npm ci..."
        if ! npm ci --no-audit 2>/dev/null; then
            warn "npm ci 失败，回退 npm install..."
            npm install --no-audit
        fi
    else
        npm install --no-audit
    fi

    echo ""
    info "前端依赖安装完成"
    echo ""

    # ── 完成 ─────────────────────────────────────────
    echo "=========================================="
    echo "  GraphragApp 依赖安装完成"
    echo "=========================================="
    echo ""
    echo "后续步骤："
    echo "  1. 初始化数据库:"
    echo "     createdb graphrag_app"
    echo "     psql -d graphrag_app -f sql/init.sql"
    echo "  2. 启动后端: cd src/graphrag_app && uv run uvicorn main:app --port 8080 --reload"
    echo "  3. 启动前端: cd web && npm run dev"
    echo ""
}

# ── 卸载 ──────────────────────────────────────────────

cmd_clean() {
    echo "=========================================="
    echo "  GraphragApp — 清理依赖"
    echo "=========================================="
    echo ""

    # 后端
    if [ -d "$SRC_DIR/.venv" ]; then
        echo "删除 .venv..."
        rm -rf "$SRC_DIR/.venv"
        info "后端 .venv 已删除"
    else
        info "后端 .venv 不存在，跳过"
    fi

    # 前端
    if [ -d "$WEB_DIR/node_modules" ]; then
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
    echo "重新安装: ./setup.sh install"
    echo ""
}

# ── 入口 ──────────────────────────────────────────────

case "${1:-install}" in
    install) cmd_install ;;
    clean|uninstall) cmd_clean ;;
    *)
        echo "用法: $0 {install|clean}"
        echo ""
        echo "  install   安装后端 + 前端依赖（默认）"
        echo "  clean     删除 .venv 和 node_modules"
        exit 1
        ;;
esac

#!/bin/bash

clear
echo ""
echo "=========================================="
echo "  RAG Workbench 环境检查"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
API_DIR="$PROJECT_ROOT/api"
VENV_PYTHON="$API_DIR/.venv/bin/python"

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
LOG_DIR="$(resolve_log_dir)"

# ==========================================
# 1. Python 虚拟环境
# ==========================================
echo "[1/5] Python 虚拟环境"
echo "------------------------------------------------"
if [ -f "$VENV_PYTHON" ]; then
    PYTHON_VERSION=$("$VENV_PYTHON" --version 2>&1)
    echo "  状态: √ 正常"
    echo "  版本: $PYTHON_VERSION"
    echo "  路径: $VENV_PYTHON"
else
    echo "  状态: × 不存在"
    echo "  提示: 请运行 scripts/setup/install.sh"
    exit 1
fi
echo ""

# ==========================================
# 2. PyTorch 环境
# ==========================================
echo "[2/5] PyTorch 环境"
echo "------------------------------------------------"
if "$VENV_PYTHON" -c "import torch" 2>/dev/null; then
    echo "  状态: √ 已安装"
    echo ""
    $VENV_PYTHON -c "import torch; print('  版本:       ', torch.__version__)" 2>/dev/null
    $VENV_PYTHON -c "import torch; print('  CUDA:       ', torch.cuda.is_available())" 2>/dev/null
    $VENV_PYTHON -c "import torch; print('  CUDA 版本:  ', torch.version.cuda if torch.cuda.is_available() else 'N/A')" 2>/dev/null
    $VENV_PYTHON -c "import torch; print('  GPU 数量:   ', torch.cuda.device_count() if torch.cuda.is_available() else 0)" 2>/dev/null
else
    echo "  状态: × 未安装"
fi
echo ""

# ==========================================
# 3. 核心依赖清单
# ==========================================
echo "[3/5] 已安装包清单"
echo "------------------------------------------------"
echo "  正在获取包列表..."
echo ""

# 获取所有已安装的包并按字母排序，同时显示总数
$VENV_PYTHON -c "import pkg_resources; installed = sorted([(d.project_name, d.version) for d in pkg_resources.working_set], key=lambda x: x[0]); [print(f'  {name:<30} {version}') for name, version in installed]; print(f'  =================================================='); print(f'  总计: {len(installed)} 个包')" 2>/dev/null

echo ""

# ==========================================
# 4. 缺失依赖
# ==========================================
echo "[4/5] 缺失依赖检查"
echo "------------------------------------------------"
MISSING=""
for pkg in fastapi uvicorn sqlmodel aiomysql pymilvus torch numpy; do
    if ! "$VENV_PYTHON" -c "import $pkg" 2>/dev/null; then
        MISSING="$MISSING $pkg"
    fi
done
if [ -n "$MISSING" ]; then
    echo "  状态: × 缺少依赖"
    echo "  缺失:$MISSING"
else
    echo "  状态: √ 完整"
fi
echo ""

# ==========================================
# 5. 其他环境
# ==========================================
echo "[5/5] 其他环境"
echo "------------------------------------------------"

# Node.js
if command -v node &>/dev/null; then
    NODE_VER=$(node --version 2>&1)
    echo "  Node.js: √ $NODE_VER"
else
    echo "  Node.js: × 未安装"
fi

# npm
if command -v npm &>/dev/null; then
    NPM_VER=$(npm --version 2>&1)
    echo "  npm:     √ $NPM_VER"
else
    echo "  npm:     × 未安装"
fi

# Web 依赖
if [ -d "$PROJECT_ROOT/web/node_modules" ]; then
    echo "  Web依赖: √ 已安装"
else
    echo "  Web依赖: × 未安装"
fi

# 配置文件
if [ -f "$API_DIR/.env" ]; then
echo "  .env:    √ 已配置"
else
    echo "  .env:    × 未配置"
fi
echo "  Data目录:  $DATA_DIR"
echo "  Cache目录: $CACHE_DIR"
echo "  Log目录:   $LOG_DIR"
echo ""

echo "=========================================="
echo ""
echo "快捷操作:"
echo "  安装依赖   scripts/setup/install.sh"
echo "  启动服务   scripts/start/start.sh"
echo "  停止服务   scripts/stop/stop.sh"
echo ""

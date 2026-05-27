#!/bin/bash
# lite_graphrag_app 依赖安装脚本
# 用途：安装后端（Python）和前端（Node.js）的所有依赖

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -euo pipefail

echo "=========================================="
echo "  RAG Workbench - lite_graphrag_app 依赖安装"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "📍 项目根目录: $PROJECT_ROOT"
echo ""

# 检查并安装必要工具
echo "🔍 检查必要工具..."
echo ""

if ! command -v uv >/dev/null 2>&1; then
    echo "⚠️  uv 未安装，正在安装 uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
fi
echo "✅ uv 已就绪"
echo ""

if ! command -v npm >/dev/null 2>&1; then
    echo "❌ npm 未安装，请先安装 Node.js："
    echo "   macOS: brew install node"
    echo "   Ubuntu: apt-get install nodejs npm"
    exit 1
fi
echo "✅ npm 已就绪"
echo ""

# 检查并配置 .env 文件
echo "📝 检查环境配置文件..."
cd "$PROJECT_ROOT/api"
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo "⚠️  .env 文件已从 .env.example 复制"
        echo "   请编辑 .env 文件，配置必要的环境变量："
        echo "   - DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME（与 lite_platform 共用）"
        echo "   - REDIS_HOST, REDIS_PORT（与 lite_platform 共用）"
        echo "   - JWT_SECRET_KEY（必须与 lite_platform 保持一致）"
        echo "   - CAPABILITY_CLIENT_ID, CAPABILITY_CLIENT_SECRET"
        echo "   - PLATFORM_BASE_URL（指向 lite_platform 服务地址）"
        echo ""
        read -p "按 Enter 继续（请确保已配置 .env 文件）..."
    else
        echo "❌ .env.example 文件不存在，无法创建 .env"
        exit 1
    fi
else
    echo "✅ .env 文件已存在"
fi
echo ""

# 安装后端依赖
echo "=========================================="
echo "  Step 1: 安装后端（Python）依赖"
echo "=========================================="
echo ""

cd "$PROJECT_ROOT/api"
if [ ! -f "pyproject.toml" ]; then
    echo "❌ 缺少 pyproject.toml 文件"
    exit 1
fi

echo "📦 正在安装 Python 依赖..."
echo "   - 核心依赖"
echo "   - 开发依赖（测试、代码检查）"
echo "   - 本地 Tokenizer 模型（可选）"
echo "   - 评估依赖（可选）"
echo ""

# 安装核心依赖和开发依赖
uv sync --extra dev

# 安装本地 Tokenizer 模型（可选，但常用）
echo "📦 正在安装本地 Tokenizer 模型（可选依赖）..."
if uv sync --extra torch; then
    echo "✅ 本地 Tokenizer 模型已安装"
else
    echo "⚠️  本地 Tokenizer 模型安装失败，将使用 tiktoken 估算"
fi

# 安装评估依赖（可选）
echo "📦 正在安装评估依赖（可选依赖）..."
if uv sync --extra eval; then
    echo "✅ 评估依赖已安装"
else
    echo "⚠️  评估依赖安装失败，如不使用评估功能可忽略"
fi

echo ""
echo "✅ 后端依赖安装完成"
echo ""

# 安装前端依赖
echo "=========================================="
echo "  Step 2: 安装前端（Node.js）依赖"
echo "=========================================="
echo ""

cd "$PROJECT_ROOT/web"
if [ ! -f "package.json" ]; then
    echo "❌ 缺少 package.json 文件"
    exit 1
fi

# 检查 Node.js 版本
NODE_MAJOR=$(node -e "console.log(process.versions.node.split('.')[0])")
if [ "$NODE_MAJOR" -lt 16 ]; then
    echo "⚠️  Node.js $(node -v) 版本过低，建议使用 >= 16"
    echo "   可能导致依赖安装失败或运行时错误"
fi

if [ -f "package-lock.json" ]; then
    echo "📦 检测到 lockfile，使用 npm ci 进行精确安装..."
    if ! npm ci --no-audit --registry=https://registry.npmjs.org; then
        echo "⚠️  npm ci 失败，回退到 npm install..."
        npm install --no-audit --registry=https://registry.npmjs.org

        # 检查 lockfile 是否被修改
        if ! git diff --quiet package-lock.json 2>/dev/null; then
            echo "⚠️  package-lock.json 被 npm install 修改"
            echo "   这通常意味着 npm 版本与生成 lockfile 的版本不同"
        fi
    fi
else
    echo "📦 未检测到 lockfile，使用 npm install..."
    npm install --no-audit --registry=https://registry.npmjs.org
fi

echo "✅ 前端依赖安装完成"
echo ""

echo "=========================================="
echo "  ✅ lite_graphrag_app 依赖安装完成！"
echo "=========================================="
echo ""
echo "📋 后续步骤："
echo "   1. 确保 lite_platform 已启动: cd ../../lite_platform/setup && ./start.sh"
echo "   2. 初始化数据库: psql -U postgres -d rag_workbench -f ../sql/init.sql"
echo "   3. 启动后端服务: ./start.sh"
echo "   4. 启动前端服务: cd ../web && npm run dev"
echo ""

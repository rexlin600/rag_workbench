#!/bin/bash
# lite_graphrag_app 一键启动脚本（含前端）
# 用途：同时启动后端和前端服务

set -e

echo "=========================================="
echo "  启动 lite_graphrag_app 全栈服务"
echo "=========================================="
echo ""

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
API_DIR="$SCRIPT_DIR/api"
WEB_DIR="$SCRIPT_DIR/web"

# 检查后端环境
if [ ! -f "$API_DIR/.env" ]; then
    echo "❌ 后端 .env 文件不存在，请先运行："
    echo "   cd $SCRIPT_DIR/setup && ./setup.sh"
    exit 1
fi

# 启动后端
echo "🚀 启动后端服务..."
cd "$API_DIR"
uv run uvicorn main:app \
    --host 0.0.0.0 \
    --port 8080 \
    --reload \
    --timeout-graceful-shutdown 3 &
BACKEND_PID=$!

echo "   后端进程 PID: $BACKEND_PID"
echo ""

# 等待后端启动
sleep 3

# 启动前端
if [ -d "$WEB_DIR" ] && [ -f "$WEB_DIR/package.json" ]; then
    echo "🚀 启动前端服务..."
    cd "$WEB_DIR"

    # 检查 node_modules
    if [ ! -d "node_modules" ]; then
        echo "📦 安装前端依赖..."
        npm install
    fi

    npm run dev &
    FRONTEND_PID=$!

    echo "   前端进程 PID: $FRONTEND_PID"
    echo ""
else
    echo "⚠️  前端目录不存在或不完整"
    echo "   仅启动后端服务"
fi

echo "=========================================="
echo "  ✅ lite_graphrag_app 全栈服务已启动！"
echo "=========================================="
echo ""
echo "🌐 访问地址："
echo "   后端 API: http://localhost:8080"
echo "   API Docs: http://localhost:8080/docs"
if [ -n "$FRONTEND_PID" ]; then
    echo "   前端页面: http://localhost:5175"
fi
echo ""
echo "📝 进程 ID："
echo "   后端: $BACKEND_PID"
if [ -n "$FRONTEND_PID" ]; then
    echo "   前端: $FRONTEND_PID"
fi
echo ""
echo "🛑 停止服务："
echo "   ./setup/stop.sh"
echo ""

# 等待任意键退出
read -p "按 Enter 停止所有服务..."

echo ""
echo "🛑 停止服务..."

if [ -n "$BACKEND_PID" ]; then
    kill $BACKEND_PID 2>/dev/null || true
fi

if [ -n "$FRONTEND_PID" ]; then
    kill $FRONTEND_PID 2>/dev/null || true
fi

echo "✅ 所有服务已停止"

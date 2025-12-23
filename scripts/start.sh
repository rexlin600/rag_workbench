#!/bin/bash

# RAG Workbench 一键启动服务脚本
# 支持 Linux 和 macOS

set -e  # 遇到错误立即退出

echo "=========================================="
echo "RAG Workbench 服务启动脚本"
echo "=========================================="
echo ""

# 获取脚本所在目录的父目录（项目根目录）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

cd "$PROJECT_ROOT"

# PID 文件路径
API_PID_FILE="$PROJECT_ROOT/scripts/.api.pid"
WEB_PID_FILE="$PROJECT_ROOT/scripts/.web.pid"

# 检查服务是否已经在运行
if [ -f "$API_PID_FILE" ]; then
    API_PID=$(cat "$API_PID_FILE")
    if ps -p "$API_PID" > /dev/null 2>&1; then
        echo "⚠️  API 服务已经在运行 (PID: $API_PID)"
        echo "   如需重启，请先运行 ./scripts/stop.sh"
        exit 1
    else
        rm -f "$API_PID_FILE"
    fi
fi

if [ -f "$WEB_PID_FILE" ]; then
    WEB_PID=$(cat "$WEB_PID_FILE")
    if ps -p "$WEB_PID" > /dev/null 2>&1; then
        echo "⚠️  Web 服务已经在运行 (PID: $WEB_PID)"
        echo "   如需重启，请先运行 ./scripts/stop.sh"
        exit 1
    else
        rm -f "$WEB_PID_FILE"
    fi
fi

# 启动 API 服务
echo "=========================================="
echo "启动 API 服务..."
echo "=========================================="
cd "$PROJECT_ROOT/api"

# 检查 .env 文件
if [ ! -f ".env" ]; then
    echo "⚠️  未找到 .env 文件，正在从 .env.example 复制..."
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo "✅ 已创建 .env 文件，请编辑后重新运行"
        exit 1
    else
        echo "❌ 未找到 .env.example 文件"
        exit 1
    fi
fi

echo "正在启动 API 服务 (端口: 4000)..."
uv run uvicorn src.main:app --host 0.0.0.0 --port 4000 --reload > "$PROJECT_ROOT/scripts/.api.log" 2>&1 &
API_PID=$!
echo $API_PID > "$API_PID_FILE"
echo "✅ API 服务已启动 (PID: $API_PID)"
echo "   API 文档: http://localhost:4000/docs"

# 等待 API 服务启动
sleep 2

# 启动 Web 服务
echo ""
echo "=========================================="
echo "启动 Web 服务..."
echo "=========================================="
cd "$PROJECT_ROOT/web"

echo "正在启动 Web 服务 (端口: 3000)..."
npm run dev > "$PROJECT_ROOT/scripts/.web.log" 2>&1 &
WEB_PID=$!
echo $WEB_PID > "$WEB_PID_FILE"
echo "✅ Web 服务已启动 (PID: $WEB_PID)"
echo "   Web 界面: http://localhost:3000"

# 等待 Web 服务启动
sleep 2

echo ""
echo "=========================================="
echo "✅ 所有服务已启动！"
echo "=========================================="
echo ""
echo "服务信息："
echo "  API 服务: http://localhost:4000"
echo "  API 文档: http://localhost:4000/docs"
echo "  Web 界面: http://localhost:3000"
echo ""
echo "日志文件："
echo "  API 日志: $PROJECT_ROOT/scripts/.api.log"
echo "  Web 日志: $PROJECT_ROOT/scripts/.web.log"
echo ""
echo "停止服务："
echo "  运行 ./scripts/stop.sh"
echo ""


#!/bin/bash

# RAG Workbench 一键启动服务脚本
# 支持 Linux 和 macOS

# 设置 UTF-8 编码
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

set -e  # 遇到错误立即退出

echo "=========================================="
echo "RAG Workbench 服务启动脚本"
echo "=========================================="
echo ""

# 获取脚本所在目录的父目录（项目根目录）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 脚本在 scripts/start/ 下，需要往上两级到达项目根目录
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "📁 切换到项目根目录: $PROJECT_ROOT"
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

# 检查 .env 文件
if [ ! -f "$PROJECT_ROOT/api/.env" ]; then
    echo "⚠️  未找到 api/.env 文件，正在从 .env.example 复制..."
    if [ -f "$PROJECT_ROOT/api/.env.example" ]; then
        cp "$PROJECT_ROOT/api/.env.example" "$PROJECT_ROOT/api/.env"
        echo "✅ 已创建 api/.env 文件，请编辑后重新运行"
        exit 1
    else
        echo "❌ 未找到 api/.env.example 文件"
        exit 1
    fi
fi

echo "📁 切换到 API 目录: $PROJECT_ROOT/api"
cd "$PROJECT_ROOT/api"

echo "正在启动 API 服务 (端口: 4000)..."
uv run uvicorn src.main:app --host 0.0.0.0 --port 4000 --reload > "$PROJECT_ROOT/scripts/.api.log" 2>&1 &
API_PID=$!
echo $API_PID > "$API_PID_FILE"

echo "⏳ 等待 API 服务就绪 (检查端口 4000)..."
WAIT_COUNT=0
while [ $WAIT_COUNT -lt 60 ]; do
    if lsof -i :4000 >/dev/null 2>&1 || netstat -an 2>/dev/null | grep :4000 | grep LISTEN >/dev/null 2>&1; then
        break
    fi
    sleep 1
    WAIT_COUNT=$((WAIT_COUNT + 1))
    echo -n "."
done
echo ""

if [ $WAIT_COUNT -ge 60 ]; then
    echo "❌ API 服务启动超时"
    exit 1
fi

echo "✅ API 服务已启动 (PID: $API_PID)"
echo "   API 文档: http://localhost:4000/docs"

# 启动 Web 服务
echo ""
echo "=========================================="
echo "启动 Web 服务..."
echo "=========================================="
echo "📁 切换到 Web 目录: $PROJECT_ROOT/web"
cd "$PROJECT_ROOT/web"

echo "正在启动 Web 服务 (端口: 5173)..."
npm run dev > "$PROJECT_ROOT/scripts/.web.log" 2>&1 &
WEB_PID=$!
echo $WEB_PID > "$WEB_PID_FILE"

echo "⏳ 等待 Web 服务就绪 (检查端口 5173)..."
WAIT_COUNT=0
while [ $WAIT_COUNT -lt 30 ]; do
    if lsof -i :5173 >/dev/null 2>&1 || netstat -an 2>/dev/null | grep :5173 | grep LISTEN >/dev/null 2>&1; then
        break
    fi
    sleep 1
    WAIT_COUNT=$((WAIT_COUNT + 1))
    echo -n "."
done
echo ""

if [ $WAIT_COUNT -ge 30 ]; then
    echo "❌ Web 服务启动超时"
    exit 1
fi

echo "✅ Web 服务已启动 (PID: $WEB_PID)"
echo "   Web 界面: http://localhost:5173"

echo ""
echo "=========================================="
echo "✅ 所有服务已启动！"
echo "=========================================="
echo ""
echo "服务信息："
echo "  API 服务: http://localhost:4000"
echo "  API 文档: http://localhost:4000/docs"
echo "  Web 界面: http://localhost:5173"
echo ""
echo "日志文件："
echo "  API 日志: $PROJECT_ROOT/scripts/.api.log"
echo "  Web 日志: $PROJECT_ROOT/scripts/.web.log"
echo ""
echo "停止服务："
echo "  运行 ./scripts/stop.sh"
echo ""


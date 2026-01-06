#!/bin/bash

# RAG Workbench 一键停止服务脚本
# 支持 Linux 和 macOS

# 设置 UTF-8 编码
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

echo "=========================================="
echo "RAG Workbench 服务停止脚本"
echo "=========================================="
echo ""

# 获取脚本所在目录的父目录（项目根目录）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 脚本在 scripts/stop/ 下，需要往上两级到达项目根目录
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "📁 项目根目录: $PROJECT_ROOT"

# PID 文件路径
API_PID_FILE="$PROJECT_ROOT/scripts/.api.pid"
WEB_PID_FILE="$PROJECT_ROOT/scripts/.web.pid"

# 停止 API 服务
if [ -f "$API_PID_FILE" ]; then
    API_PID=$(cat "$API_PID_FILE")
    if ps -p "$API_PID" > /dev/null 2>&1; then
        echo "正在停止 API 服务 (PID: $API_PID)..."
        kill "$API_PID" 2>/dev/null || true
        sleep 1
        # 如果进程还在运行，强制杀死
        if ps -p "$API_PID" > /dev/null 2>&1; then
            kill -9 "$API_PID" 2>/dev/null || true
        fi
        rm -f "$API_PID_FILE"
        echo "✅ API 服务已停止"
    else
        echo "⚠️  API 服务未运行"
        rm -f "$API_PID_FILE"
    fi
else
    echo "⚠️  未找到 API 服务 PID 文件"
    # 尝试通过端口查找并杀死进程
    API_PID=$(lsof -ti:4000 2>/dev/null || true)
    if [ -n "$API_PID" ]; then
        echo "发现端口 4000 上的进程 (PID: $API_PID)，正在停止..."
        kill "$API_PID" 2>/dev/null || true
        sleep 1
        if ps -p "$API_PID" > /dev/null 2>&1; then
            kill -9 "$API_PID" 2>/dev/null || true
        fi
        echo "✅ API 服务已停止"
    fi
fi

# 停止 Web 服务
if [ -f "$WEB_PID_FILE" ]; then
    WEB_PID=$(cat "$WEB_PID_FILE")
    if ps -p "$WEB_PID" > /dev/null 2>&1; then
        echo "正在停止 Web 服务 (PID: $WEB_PID)..."
        kill "$WEB_PID" 2>/dev/null || true
        sleep 1
        # 如果进程还在运行，强制杀死
        if ps -p "$WEB_PID" > /dev/null 2>&1; then
            kill -9 "$WEB_PID" 2>/dev/null || true
        fi
        rm -f "$WEB_PID_FILE"
        echo "✅ Web 服务已停止"
    else
        echo "⚠️  Web 服务未运行"
        rm -f "$WEB_PID_FILE"
    fi
else
    echo "⚠️  未找到 Web 服务 PID 文件"
    # 尝试通过端口查找并杀死进程
    WEB_PID=$(lsof -ti:5173 2>/dev/null || true)
    if [ -n "$WEB_PID" ]; then
        echo "发现端口 5173 上的进程 (PID: $WEB_PID)，正在停止..."
        kill "$WEB_PID" 2>/dev/null || true
        sleep 1
        if ps -p "$WEB_PID" > /dev/null 2>&1; then
            kill -9 "$WEB_PID" 2>/dev/null || true
        fi
        echo "✅ Web 服务已停止"
    fi
fi

echo ""
echo "=========================================="
echo "✅ 所有服务已停止"
echo "=========================================="
echo ""


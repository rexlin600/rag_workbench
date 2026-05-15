#!/bin/bash

# RAG Workbench 停止服务脚本
# 支持 Linux 和 macOS

export LANG=C.UTF-8
export LC_ALL=C.UTF-8

echo "=========================================="
echo "RAG Workbench 停止服务"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

API_PID_FILE="$PROJECT_ROOT/scripts/.api.pid"
WEB_PID_FILE="$PROJECT_ROOT/scripts/.web.pid"

# 停止 API 服务
if [ -f "$API_PID_FILE" ]; then
    API_PID=$(cat "$API_PID_FILE")
    if ps -p "$API_PID" > /dev/null 2>&1; then
        echo "停止 API 服务 (PID: $API_PID)..."
        pkill -TERM -P "$API_PID" 2>/dev/null || true
        kill "$API_PID" 2>/dev/null || true
        sleep 1
        if ps -p "$API_PID" > /dev/null 2>&1; then
            pkill -KILL -P "$API_PID" 2>/dev/null || true
            kill -9 "$API_PID" 2>/dev/null || true
        fi
        rm -f "$API_PID_FILE"
        echo "API 服务已停止"
    else
        echo "API 服务未运行"
        rm -f "$API_PID_FILE"
    fi
else
    echo "未找到 API 服务 PID 文件"
    API_PID=$(lsof -ti:8080 2>/dev/null || true)
    if [ -n "$API_PID" ]; then
        echo "发现 API 服务进程 (PID: $API_PID)，正在停止..."
        pkill -TERM -P "$API_PID" 2>/dev/null || true
        kill "$API_PID" 2>/dev/null || true
        sleep 1
        if ps -p "$API_PID" > /dev/null 2>&1; then
            pkill -KILL -P "$API_PID" 2>/dev/null || true
            kill -9 "$API_PID" 2>/dev/null || true
        fi
        echo "API 服务已停止"
    fi
fi

# 停止 Web 服务
if [ -f "$WEB_PID_FILE" ]; then
    WEB_PID=$(cat "$WEB_PID_FILE")
    if ps -p "$WEB_PID" > /dev/null 2>&1; then
        echo "停止 Web 服务 (PID: $WEB_PID)..."
        pkill -TERM -P "$WEB_PID" 2>/dev/null || true
        kill "$WEB_PID" 2>/dev/null || true
        sleep 1
        if ps -p "$WEB_PID" > /dev/null 2>&1; then
            pkill -KILL -P "$WEB_PID" 2>/dev/null || true
            kill -9 "$WEB_PID" 2>/dev/null || true
        fi
        rm -f "$WEB_PID_FILE"
        echo "Web 服务已停止"
    else
        echo "Web 服务未运行"
        rm -f "$WEB_PID_FILE"
    fi
else
    echo "未找到 Web 服务 PID 文件"
    WEB_PID=$(lsof -ti:9999 2>/dev/null || true)
    if [ -n "$WEB_PID" ]; then
        echo "发现 Web 服务进程 (PID: $WEB_PID)，正在停止..."
        pkill -TERM -P "$WEB_PID" 2>/dev/null || true
        kill "$WEB_PID" 2>/dev/null || true
        sleep 1
        if ps -p "$WEB_PID" > /dev/null 2>&1; then
            pkill -KILL -P "$WEB_PID" 2>/dev/null || true
            kill -9 "$WEB_PID" 2>/dev/null || true
        fi
        echo "Web 服务已停止"
    fi
fi

echo ""
echo "=========================================="
echo "所有服务已停止"
echo "=========================================="
echo ""

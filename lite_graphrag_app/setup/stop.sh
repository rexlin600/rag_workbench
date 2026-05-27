#!/bin/bash
# lite_graphrag_app 停止脚本
# 用途：停止后端服务

echo "=========================================="
echo "  停止 lite_graphrag_app 后端服务"
echo "=========================================="
echo ""

# 查找并停止 uvicorn 进程
PID=$(ps aux | grep "[u]vicorn.*main:app.*8080" | awk '{print $2}')

if [ -n "$PID" ]; then
    echo "🛑 停止服务进程 (PID: $PID)..."
    kill "$PID"
    sleep 2

    # 检查是否还在运行
    if ps -p "$PID" > /dev/null; then
        echo "⚠️  进程仍在运行，强制停止..."
        kill -9 "$PID"
    fi

    echo "✅ 服务已停止"
else
    echo "ℹ️  未找到运行中的服务"
fi

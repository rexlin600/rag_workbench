#!/bin/bash
# lite_graphrag_app 全栈停止脚本

echo "=========================================="
echo "  停止 lite_graphrag_app 全栈服务"
echo "=========================================="
echo ""

# 停止后端
BACKEND_PID=$(ps aux | grep "[u]vicorn.*main:app.*8080" | awk '{print $2}')
if [ -n "$BACKEND_PID" ]; then
    echo "🛑 停止后端服务 (PID: $BACKEND_PID)..."
    kill "$BACKEND_PID" 2>/dev/null || true
    echo "✅ 后端已停止"
else
    echo "ℹ️  后端未运行"
fi

# 停止前端
FRONTEND_PID=$(ps aux | grep "[n]pm run dev.*5175" | awk '{print $2}')
if [ -n "$FRONTEND_PID" ]; then
    echo "🛑 停止前端服务 (PID: $FRONTEND_PID)..."
    kill "$FRONTEND_PID" 2>/dev/null || true
    echo "✅ 前端已停止"
else
    echo "ℹ️  前端未运行"
fi

echo ""
echo "✅ 所有服务已停止"

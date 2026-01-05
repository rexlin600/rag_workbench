#!/bin/bash

# ChromaDB 停止脚本
# 支持 Linux 和 macOS

echo "=========================================="
echo "  停止 ChromaDB 服务"
echo "=========================================="
echo ""

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 停止 Docker Compose
echo "🛑 停止 ChromaDB 容器..."
cd "$SCRIPT_DIR"
docker-compose down

if [ $? -ne 0 ]; then
    echo "❌ ChromaDB 停止失败"
    exit 1
fi

echo ""
echo "=========================================="
echo "✅ ChromaDB 已停止"
echo "=========================================="
echo ""

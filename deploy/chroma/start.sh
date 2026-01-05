#!/bin/bash

# ChromaDB 启动脚本
# 支持 Linux 和 macOS

set -e  # 遇到错误立即退出

echo "=========================================="
echo "  启动 ChromaDB 服务"
echo "=========================================="
echo ""

# 获取脚本所在目录的父目录（项目根目录）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 脚本在 deploy/docker/chroma/ 下，需要往上三级到达项目根目录
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"

echo "📁 项目根目录: $PROJECT_ROOT"
echo ""

# 确保数据目录存在
if [ ! -d "$PROJECT_ROOT/db/chroma" ]; then
    echo "📂 创建数据目录: $PROJECT_ROOT/db/chroma"
    mkdir -p "$PROJECT_ROOT/db/chroma"
fi

# 启动 Docker Compose
echo "🚀 启动 ChromaDB 容器..."
cd "$SCRIPT_DIR"
docker-compose up -d

if [ $? -ne 0 ]; then
    echo "❌ ChromaDB 启动失败"
    exit 1
fi

echo ""
echo "=========================================="
echo "✅ ChromaDB 已启动"
echo "=========================================="
echo ""
echo "服务信息："
echo "  ChromaDB API: http://localhost:8000"
echo "  API 文档: http://localhost:8000/docs"
echo "  健康检查: http://localhost:8000/api/v1/heartbeat"
echo ""
echo "查看日志: docker logs -f rag_workbench_chroma"
echo "停止服务: 运行 ./stop.sh"
echo ""

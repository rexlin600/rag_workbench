#!/bin/bash

# Chroma 启动脚本

echo "正在启动 Chroma 向量数据库..."

# 检查 Docker 是否运行
if ! docker info > /dev/null 2>&1; then
    echo "错误: Docker 未运行，请先启动 Docker"
    exit 1
fi

# 获取脚本所在目录
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

# 进入脚本目录
cd "$SCRIPT_DIR" || exit 1

# 启动服务
docker-compose up -d

# 检查启动状态
if [ $? -eq 0 ]; then
    echo "✅ Chroma 向量数据库启动成功！"
    echo ""
    echo "访问信息："
    echo "  - Chroma HTTP API: http://localhost:8000"
    echo ""
    echo "查看日志: docker-compose logs -f chroma"
    echo "停止服务: ./stop.sh 或 docker-compose down"
else
    echo "❌ Chroma 启动失败，请检查错误信息"
    exit 1
fi

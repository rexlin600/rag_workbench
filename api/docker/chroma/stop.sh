#!/bin/bash

# Chroma 停止脚本

echo "正在停止 Chroma 向量数据库..."

# 获取脚本所在目录
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

# 进入脚本目录
cd "$SCRIPT_DIR" || exit 1

# 停止服务
docker-compose down

if [ $? -eq 0 ]; then
    echo "✅ Chroma 向量数据库已停止"
else
    echo "❌ 停止失败，请检查错误信息"
    exit 1
fi

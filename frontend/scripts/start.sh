#!/bin/bash

# 启动前端开发服务器脚本 - 永久解决 ESLint 缓存权限问题

echo "🚀 启动前端开发服务器..."

cd "$(dirname "$0")"

# 设置专用的 ESLint 缓存目录（避免权限问题）
export ESLINT_CACHE_DIR=/tmp/eslint-cache-rag-workbench
export DISABLE_ESLINT_PLUGIN=false

# 确保缓存目录存在且有权限
mkdir -p "$ESLINT_CACHE_DIR"
chmod -R 777 "$ESLINT_CACHE_DIR" 2>/dev/null || true

# 删除 node_modules/.cache（如果存在，避免使用）
if [ -d "node_modules/.cache" ]; then
    rm -rf node_modules/.cache 2>/dev/null || true
fi

echo "✅ 环境变量已设置"
echo "ESLINT_CACHE_DIR=$ESLINT_CACHE_DIR"
echo ""
echo "🌟 启动开发服务器..."
npm start

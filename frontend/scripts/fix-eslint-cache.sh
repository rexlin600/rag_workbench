#!/bin/bash

# 永久修复 ESLint 缓存权限问题的脚本

echo "🔧 修复 ESLint 缓存权限问题..."

cd "$(dirname "$0")"

# 1. 删除有问题的缓存目录
echo "🗑️  删除 node_modules/.cache..."
rm -rf node_modules/.cache 2>/dev/null || true

# 2. 创建专用缓存目录
CACHE_DIR="/tmp/eslint-cache-rag-workbench"
echo "📁 创建专用缓存目录: $CACHE_DIR"
mkdir -p "$CACHE_DIR"
chmod -R 777 "$CACHE_DIR"

# 3. 创建 .env.local 文件
echo "📝 创建 .env.local 文件..."
cat > .env.local << EOF
ESLINT_CACHE_DIR=$CACHE_DIR
FAST_REFRESH=true
WDS_SOCKET_HOST=localhost
WDS_SOCKET_PORT=3000
EOF

echo "✅ 修复完成！"
echo ""
echo "现在可以运行:"
echo "  npm start"
echo "或"
echo "  ./start.sh"
echo ""
echo "ESLint 缓存将使用: $CACHE_DIR"

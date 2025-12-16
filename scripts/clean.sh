#!/bin/bash

# RAG Workbench 清理脚本

echo "🧹 清理项目..."

cd "$(dirname "$0")/.."

# 清理 Python 缓存
echo "清理 Python 缓存..."
find backend -type d -name __pycache__ -exec rm -r {} + 2>/dev/null || true
find backend -type f -name "*.pyc" -delete 2>/dev/null || true

# 清理前端构建文件
echo "清理前端构建文件..."
rm -rf frontend/build 2>/dev/null || true
rm -rf frontend/node_modules/.cache 2>/dev/null || true

# 清理临时文件
echo "清理临时文件..."
rm -rf data/temp/* 2>/dev/null || true

echo "✅ 清理完成！"


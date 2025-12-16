#!/bin/bash

# 修复权限问题的脚本

echo "🔧 修复 node_modules 权限问题..."

cd "$(dirname "$0")"

# 方法1: 删除 node_modules 并重新安装（推荐）
echo "📦 方案1: 删除并重新安装依赖..."
read -p "是否删除 node_modules 并重新安装? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "🗑️  删除 node_modules..."
    rm -rf node_modules package-lock.json
    
    echo "📥 重新安装依赖..."
    npm install
    
    echo "✅ 完成！现在可以运行 npm start"
    exit 0
fi

# 方法2: 创建缓存目录在临时目录
echo "📁 方案2: 设置缓存目录到临时目录..."
mkdir -p /tmp/eslint-cache
chmod -R 777 /tmp/eslint-cache

echo "✅ 缓存目录已创建在 /tmp/eslint-cache"
echo "现在可以运行: ESLINT_CACHE_DIR=/tmp/eslint-cache npm start"

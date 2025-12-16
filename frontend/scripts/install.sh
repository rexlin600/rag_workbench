#!/bin/bash

# RAG Workbench Frontend 安装脚本

echo "🚀 开始安装前端依赖..."

# 设置国内镜像源
echo "📦 设置 npm 镜像源为淘宝镜像..."
npm config set registry https://registry.npmmirror.com

# 清理缓存
echo "🧹 清理 npm 缓存..."
npm cache clean --force

# 删除 node_modules 和 package-lock.json（如果存在）
if [ -d "node_modules" ]; then
    echo "🗑️  删除旧的 node_modules..."
    rm -rf node_modules
fi

if [ -f "package-lock.json" ]; then
    echo "🗑️  删除旧的 package-lock.json..."
    rm -f package-lock.json
fi

# 安装依赖
echo "📥 开始安装依赖（这可能需要几分钟）..."
npm install

if [ $? -eq 0 ]; then
    echo "✅ 依赖安装成功！"
    echo ""
    echo "现在可以运行以下命令启动开发服务器："
    echo "  npm start"
else
    echo "❌ 依赖安装失败，请检查网络连接或重试"
    exit 1
fi

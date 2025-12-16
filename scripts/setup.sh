#!/bin/bash

# RAG Workbench 项目初始化脚本

echo "🚀 初始化 RAG Workbench 项目..."

cd "$(dirname "$0")/.."

# 创建必要的目录
echo "📁 创建必要的目录..."
mkdir -p data/{01_load_documents,02_chunk_documents,03_embedding_documents,04_vector_collections,temp}
mkdir -p docs/{api,development,deployment}

# 复制环境变量示例文件
if [ ! -f .env ]; then
    echo "📝 创建 .env 文件..."
    cp .env.example .env
fi

if [ ! -f backend/.env ]; then
    echo "📝 创建 backend/.env 文件..."
    cp backend/.env.example backend/.env
fi

if [ ! -f frontend/.env.local ]; then
    echo "📝 创建 frontend/.env.local 文件..."
    cp frontend/.env.example frontend/.env.local
fi

echo "✅ 项目初始化完成！"
echo ""
echo "下一步："
echo "1. 编辑 .env 文件配置环境变量"
echo "2. 安装后端依赖: cd backend && pip install -r requirements.txt"
echo "3. 安装前端依赖: cd frontend && npm install"
echo "4. 启动后端: cd backend && python main.py"
echo "5. 启动前端: cd frontend && npm start"


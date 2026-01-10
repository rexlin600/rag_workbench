#!/bin/bash

# RAG Workbench 依赖卸载脚本
# 支持 Linux 和 macOS

export LANG=C.UTF-8
export LC_ALL=C.UTF-8

echo "=========================================="
echo "RAG Workbench 依赖卸载"
echo "=========================================="
echo ""
echo "将删除以下内容："
echo "  - Python 虚拟环境 (api/.venv)"
echo "  - 依赖锁文件 (api/uv.lock)"
echo "  - Web 依赖 (web/node_modules)"
echo "  - npm 锁文件 (web/package-lock.json)"
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

read -p "确认卸载？(输入 Y 继续): " confirm
if [[ "$confirm" != "Y" && "$confirm" != "y" ]]; then
    echo "已取消卸载"
    exit 0
fi

echo ""
echo "开始卸载..."
echo ""

cd "$PROJECT_ROOT/api"
if [ -d ".venv" ]; then
    echo "删除 api/.venv..."
    rm -rf .venv
    echo "已删除 api/.venv"
else
    echo "api/.venv 不存在，跳过"
fi

if [ -f "uv.lock" ]; then
    echo "删除 api/uv.lock..."
    rm -f uv.lock
    echo "已删除 api/uv.lock"
else
    echo "api/uv.lock 不存在，跳过"
fi

cd "$PROJECT_ROOT/web"
if [ -d "node_modules" ]; then
    echo "删除 web/node_modules..."
    rm -rf node_modules
    echo "已删除 web/node_modules"
else
    echo "web/node_modules 不存在，跳过"
fi

if [ -f "package-lock.json" ]; then
    echo "删除 web/package-lock.json..."
    rm -f package-lock.json
    echo "已删除 web/package-lock.json"
else
    echo "web/package-lock.json 不存在，跳过"
fi

echo ""
echo "=========================================="
echo "卸载完成！"
echo "=========================================="
echo ""
echo "重新安装请运行: ./scripts/setup/install.sh"
echo ""

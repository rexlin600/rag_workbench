#!/usr/bin/env bash
# RAG Workbench 前端本地启动（React 19 + Vite 7）
# 用法: ./start-local.sh  （FRONTEND_PORT 由 backend/.env 派生，默认 9999）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d node_modules ]; then
  echo "[web] 安装依赖..."
  npm install --no-audit --no-fund
fi

echo "[web] 启动 Vite dev server（API 代理至 backend/.env 的 PORT）..."
exec npm run dev

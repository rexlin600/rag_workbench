#!/bin/bash
# Milvus Docker 停止脚本 (Linux/macOS)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "========================================"
echo "RAG Workbench - Milvus 停止脚本"
echo "========================================"
echo

cd "$SCRIPT_DIR"

echo "[1/2] 停止 Milvus 服务..."
docker-compose -f docker-compose.yml down

echo "[✓] Milvus 服务已停止"

echo
echo "如需删除数据，请运行:"
echo "cd $SCRIPT_DIR && docker-compose down -v"
echo "然后手动删除: ../../../data/db/milvus/"
echo

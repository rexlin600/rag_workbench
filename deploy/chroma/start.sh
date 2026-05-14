#!/bin/bash

# ChromaDB 启动脚本
# 支持 Linux 和 macOS

set -e  # 遇到错误立即退出

echo "=========================================="
echo "  启动 ChromaDB 服务"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

resolve_data_dir() {
    if [ -n "${RAGWB_DATA_DIR:-}" ]; then
        printf '%s\n' "$RAGWB_DATA_DIR"
        return
    fi

    case "$(uname -s)" in
        Darwin) printf '%s\n' "$HOME/Library/Application Support/RAG Workbench" ;;
        Linux) printf '%s\n' "${XDG_DATA_HOME:-$HOME/.local/share}/rag-workbench" ;;
        *) printf '%s\n' "$HOME/.local/share/rag-workbench" ;;
    esac
}

if [ -z "${CHROMA_DATA_DIR:-}" ]; then
    CHROMA_DATA_DIR="$(resolve_data_dir)/db/chroma"
    export CHROMA_DATA_DIR
fi

echo "📁 Chroma 数据目录: $CHROMA_DATA_DIR"
echo ""
mkdir -p "$CHROMA_DATA_DIR"

# 启动 Docker Compose
echo "🚀 启动 ChromaDB 容器..."
cd "$SCRIPT_DIR"
docker-compose up -d

if [ $? -ne 0 ]; then
    echo "❌ ChromaDB 启动失败"
    exit 1
fi

echo ""
echo "=========================================="
echo "✅ ChromaDB 已启动"
echo "=========================================="
echo ""
echo "服务信息："
echo "  ChromaDB API: http://localhost:8000"
echo "  API 文档: http://localhost:8000/docs"
echo "  健康检查: http://localhost:8000/api/v1/heartbeat"
echo "  数据目录: $CHROMA_DATA_DIR"
echo ""
echo "查看日志: docker logs -f rag_workbench_chroma"
echo "停止服务: 运行 ./stop.sh"
echo ""

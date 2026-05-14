#!/bin/bash
# Milvus Docker 部署启动脚本 (Linux/macOS)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
API_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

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

if [ -z "${MILVUS_DATA_DIR:-}" ]; then
    MILVUS_DATA_DIR="$(resolve_data_dir)/db/milvus"
    export MILVUS_DATA_DIR
fi
mkdir -p "$MILVUS_DATA_DIR"

echo "========================================"
echo "RAG Workbench - Milvus 启动脚本"
echo "========================================"
echo

cd "$SCRIPT_DIR"

echo "[1/3] 检查 Docker 是否运行..."
if ! docker info >/dev/null 2>&1; then
    echo "[错误] Docker 未运行，请先启动 Docker"
    exit 1
fi
echo "[✓] Docker 正在运行"

echo
echo "[2/3] 启动 Milvus 服务..."
docker-compose -f docker-compose.yml up -d

echo "[✓] Milvus 服务已启动"

echo
echo "[3/3] 等待服务就绪..."
sleep 5

echo
echo "========================================"
echo "服务启动成功！"
echo "========================================"
echo
echo "Milvus gRPC:     localhost:19530"
echo "Attu 管理界面:   http://localhost:3001"
echo
echo "数据目录:        $MILVUS_DATA_DIR"
echo
echo "查看日志: cd $SCRIPT_DIR && docker-compose logs -f"
echo "停止服务: cd $SCRIPT_DIR && docker-compose down"
echo

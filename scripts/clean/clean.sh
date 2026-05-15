#!/bin/bash

# RAG Workbench 临时文件清理脚本
# 支持 Linux 和 macOS

export LANG=C.UTF-8
export LC_ALL=C.UTF-8

echo "=========================================="
echo "RAG Workbench 临时文件清理"
echo "=========================================="
echo ""
echo "仅清理运行时 temp 目录下的临时文件。"
echo "不会删除 tokenizer 缓存、日志或持久数据。"
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

resolve_cache_dir() {
    if [ -n "${RAGWB_CACHE_DIR:-}" ]; then
        printf '%s\n' "$RAGWB_CACHE_DIR"
        return
    fi

    case "$(uname -s)" in
        Darwin) printf '%s\n' "$HOME/Library/Caches/RAG Workbench" ;;
        Linux) printf '%s\n' "${XDG_CACHE_HOME:-$HOME/.cache}/rag-workbench" ;;
        *) printf '%s\n' "$HOME/.cache/rag-workbench" ;;
    esac
}

CACHE_DIR="$(resolve_cache_dir)"
TEMP_DIR="$CACHE_DIR/temp"

echo "项目根目录: $PROJECT_ROOT"
echo "缓存目录: $CACHE_DIR"
echo "临时目录: $TEMP_DIR"
echo ""

SUBDIRS=(
    "original_document"
    "loaded_document"
    "chunked_document"
    "embedded_document"
    "vector_store_logs"
)

# 检查 temp 目录是否存在
if [ ! -d "$TEMP_DIR" ]; then
    echo "错误: temp 目录不存在: $TEMP_DIR"
    exit 1
fi

cleaned_files=0
cleaned_size=0

for subdir in "${SUBDIRS[@]}"; do
    target_dir="$TEMP_DIR/$subdir"

    if [ ! -d "$target_dir" ]; then
        echo "[跳过] $subdir/ - 目录不存在"
        continue
    fi

    file_count=$(find "$target_dir" -type f | wc -l | tr -d ' ')

    if [ "$file_count" -eq 0 ]; then
        echo "[OK] $subdir/ - 已是空的"
        continue
    fi

    # 计算目录大小（KB）
    if [[ "$OSTYPE" == "darwin"* ]]; then
        dir_size=$(du -sk "$target_dir" | cut -f1)
    else
        dir_size=$(du -sb "$target_dir" | cut -f1)
        dir_size=$((dir_size / 1024))
    fi

    echo "[清理] $subdir/ - 文件数: $file_count, 大小: ${dir_size}KB"

    # 清理文件
    find "$target_dir" -type f -delete
    find "$target_dir" -mindepth 1 -type d -empty -delete

    cleaned_files=$((cleaned_files + file_count))
    cleaned_size=$((cleaned_size + dir_size))

    echo "[完成] $subdir/"
done

echo ""
echo "=========================================="
echo "清理完成！"
echo "=========================================="
echo ""
echo "清理文件数: $cleaned_files"
echo "释放空间: ${cleaned_size}KB (约 $((cleaned_size / 1024))MB)"
echo ""

echo "验证目录结构:"
for subdir in "${SUBDIRS[@]}"; do
    target_dir="$TEMP_DIR/$subdir"
    if [ -d "$target_dir" ]; then
        echo "  [OK] $subdir/"
    else
        echo "  [错误] $subdir/ - 目录不存在"
    fi
done

echo ""
echo "仅 temp 下的临时文件已清理，目录结构保持完整"
echo ""

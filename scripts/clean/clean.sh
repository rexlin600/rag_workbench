#!/bin/bash

# RAG Workbench - 临时文件清理脚本
# 功能：清理 api/temp 下各个目录的内容，但保留目录结构

# 设置 UTF-8 编码
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 获取脚本所在目录的父目录（项目根目录）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 脚本在 scripts/clean/ 下，需要往上两级到达项目根目录
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TEMP_DIR="$PROJECT_ROOT/data/temp"

echo -e "${BLUE}📁 项目根目录: $PROJECT_ROOT${NC}"

# 要清理的子目录列表
SUBDIRS=(
    "original_document"
    "loaded_document"
    "chunked_document"
    "embedded_document"
    "vector_store_logs"
)

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}  RAG Workbench - 临时文件清理工具${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

# 检查 temp 目录是否存在
if [ ! -d "$TEMP_DIR" ]; then
    echo -e "${RED}错误: temp 目录不存在: $TEMP_DIR${NC}"
    exit 1
fi

echo -e "${YELLOW}临时文件目录: $TEMP_DIR${NC}"
echo ""

# 统计信息
total_files=0
total_size=0
cleaned_files=0
cleaned_size=0

# 遍历每个子目录
for subdir in "${SUBDIRS[@]}"; do
    target_dir="$TEMP_DIR/$subdir"

    # 检查子目录是否存在
    if [ ! -d "$target_dir" ]; then
        echo -e "${YELLOW}⚠ 跳过不存在的目录: $subdir${NC}"
        continue
    fi

    # 统计文件数量和大小
    file_count=$(find "$target_dir" -type f | wc -l | tr -d ' ')

    if [ "$file_count" -eq 0 ]; then
        echo -e "${GREEN}✓ $subdir/ - 已经是空的${NC}"
        continue
    fi

    # 计算目录大小（KB）
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        dir_size=$(du -sk "$target_dir" | cut -f1)
    else
        # Linux
        dir_size=$(du -sb "$target_dir" | cut -f1)
        dir_size=$((dir_size / 1024))
    fi

    total_files=$((total_files + file_count))
    total_size=$((total_size + dir_size))

    echo -e "${YELLOW}→ 清理 $subdir/ - 文件数: $file_count, 大小: ${dir_size}KB${NC}"

    # 清理文件（保留目录）
    # 使用 find 删除所有文件，但不删除目录
    find "$target_dir" -type f -delete

    # 删除空目录（除了顶层目录本身）
    find "$target_dir" -mindepth 1 -type d -empty -delete

    cleaned_files=$((cleaned_files + file_count))
    cleaned_size=$((cleaned_size + dir_size))

    echo -e "${GREEN}✓ 已清理 $subdir/${NC}"
done

echo ""
echo -e "${BLUE}========================================${NC}"
echo -e "${GREEN}清理完成！${NC}"
echo -e "${BLUE}========================================${NC}"
echo -e "清理统计:"
echo -e "  - 清理文件数: ${GREEN}$cleaned_files${NC}"
echo -e "  - 释放空间: ${GREEN}${cleaned_size}KB${NC} (约 $((cleaned_size / 1024))MB)"
echo ""

# 验证目录结构是否完整
echo -e "${BLUE}验证目录结构:${NC}"
for subdir in "${SUBDIRS[@]}"; do
    target_dir="$TEMP_DIR/$subdir"
    if [ -d "$target_dir" ]; then
        echo -e "  ${GREEN}✓${NC} $subdir/"
    else
        echo -e "  ${RED}✗${NC} $subdir/ - 目录不存在"
    fi
done

echo ""
echo -e "${GREEN}所有临时文件已清理，目录结构保持完整。${NC}"

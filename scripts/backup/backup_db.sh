#!/bin/bash

# RAG Workbench 数据库备份脚本
# 支持 Linux 和 macOS

# 设置 UTF-8 编码
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

set -e  # 遇到错误立即退出

echo "=========================================="
echo "RAG Workbench 数据库备份"
echo "=========================================="
echo ""

# 获取脚本所在目录的父目录（项目根目录）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 脚本在 scripts/backup/ 下，需要往上两级到达项目根目录
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "📁 项目根目录: $PROJECT_ROOT"
echo ""

# 配置文件路径
ENV_FILE="$PROJECT_ROOT/api/.env"
OUTPUT_FILE="$PROJECT_ROOT/api/sql/rag_workbench.sql"

# 检查 .env 文件是否存在
if [ ! -f "$ENV_FILE" ]; then
    echo "❌ 未找到配置文件: $ENV_FILE"
    echo "   请确保 api/.env 文件存在"
    exit 1
fi

echo "📄 读取数据库配置..."

# 读取 .env 文件中的数据库配置
# 过滤掉注释和空行，提取配置项
eval "$(grep -v '^#' "$ENV_FILE" | grep -v '^$' | grep '^DB_' | sed 's/^/export /')"

# 检查必要的配置项是否存在
if [ -z "$DB_HOST" ] || [ -z "$DB_PORT" ] || [ -z "$DB_USER" ] || [ -z "$DB_NAME" ]; then
    echo "❌ .env 文件中缺少必要的数据库配置项"
    echo "   需要的配置项: DB_HOST, DB_PORT, DB_USER, DB_NAME, DB_PASSWORD"
    exit 1
fi

echo "   主机: $DB_HOST"
echo "   端口: $DB_PORT"
echo "   用户: $DB_USER"
echo "   数据库: $DB_NAME"
echo ""

# 检查 mysqldump 命令是否存在
if ! command -v mysqldump &> /dev/null; then
    echo "❌ 未找到 mysqldump 命令"
    echo "   请确保已安装 MySQL 客户端工具"
    echo ""
    echo "   macOS 安装方式:"
    echo "   brew install mysql-client"
    echo ""
    echo "   Ubuntu/Debian 安装方式:"
    echo "   sudo apt-get install mysql-client"
    echo ""
    echo "   Windows 安装方式:"
    echo "   下载 MySQL Community Server: https://dev.mysql.com/downloads/mysql/"
    exit 1
fi

# 确保 sql 目录存在
SQL_DIR="$(dirname "$OUTPUT_FILE")"
if [ ! -d "$SQL_DIR" ]; then
    echo "📁 创建 SQL 目录: $SQL_DIR"
    mkdir -p "$SQL_DIR"
fi

# 执行备份
echo "=========================================="
echo "开始备份数据库..."
echo "=========================================="

# 使用 mysqldump 备份数据库
# 参数说明:
# -h: 主机
# -P: 端口
# -u: 用户名
# -p*: 密码
# --databases: 备份指定数据库（包含 CREATE DATABASE 和 USE 语句）
# --add-drop-database: 在创建数据库前添加 DROP DATABASE 语句
# --add-drop-table: 在创建表前添加 DROP TABLE 语句
# --single-transaction: 使用单个事务，保证数据一致性（适用于 InnoDB）
# --quick: 不缓冲查询，直接输出到磁盘（适用于大表）
# --lock-tables: 锁定表（仅适用于 MyISAM，与 --single-transaction 互斥，这里不使用）
# --set-charset: 添加 SET NAMES 语句
# --default-character-set: 设置默认字符集

if mysqldump \
    -h"$DB_HOST" \
    -P"$DB_PORT" \
    -u"$DB_USER" \
    -p"$DB_PASSWORD" \
    --databases "$DB_NAME" \
    --add-drop-database \
    --add-drop-table \
    --single-transaction \
    --quick \
    --set-charset \
    --default-character-set=utf8mb4 \
    --routines \
    --events \
    > "$OUTPUT_FILE" 2>/dev/null; then

    # 检查备份文件是否生成
    if [ -f "$OUTPUT_FILE" ] && [ -s "$OUTPUT_FILE" ]; then
        FILE_SIZE=$(du -h "$OUTPUT_FILE" | cut -f1)
        echo "✅ 数据库备份成功！"
        echo "   输出文件: $OUTPUT_FILE"
        echo "   文件大小: $FILE_SIZE"
        echo ""
        echo "💡 提示：可以使用以下命令恢复数据库："
        echo "   mysql -h$DB_HOST -P$DB_PORT -u$DB_USER -p < $OUTPUT_FILE"
    else
        echo "❌ 备份文件未生成或为空"
        exit 1
    fi
else
    # 如果 mysqldump 失败，显示详细错误信息
    echo "❌ 数据库备份失败"
    echo ""
    echo "请检查："
    echo "   1. 数据库配置是否正确"
    echo "   2. MySQL 服务是否运行"
    echo "   3. 用户权限是否足够"
    echo "   4. 数据库是否存在"
    echo ""
    echo "测试连接命令："
    echo "   mysql -h$DB_HOST -P$DB_PORT -u$DB_USER -p$DB_PASSWORD -e \"SHOW DATABASES;\""
    exit 1
fi

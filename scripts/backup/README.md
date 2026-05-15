# 数据库备份脚本

用于备份 RAG Workbench 的 PostgreSQL 数据库到 `api/sql/rag_workbench_backup.sql`。

## 功能特性

- 自动从 `api/.env` 读取数据库连接配置
- 使用 `pg_dump` 导出数据库结构和数据
- 支持 Windows、macOS、Linux
- 默认覆盖输出 `api/sql/rag_workbench_backup.sql`
- 失败时输出错误日志并清理不完整备份文件

## 使用方法

### macOS / Linux

```bash
./scripts/backup/backup_db.sh
```

或：

```bash
bash scripts/backup/backup_db.sh
```

### Windows

```cmd
scripts\backup\backup_db.bat
```

## 前置要求

### PostgreSQL 客户端工具

脚本依赖 `pg_dump`。

macOS：

```bash
brew install postgresql
```

Ubuntu / Debian：

```bash
sudo apt-get install postgresql-client
```

Windows：

- 安装 PostgreSQL，确保 `pg_dump.exe` 可用
- 或将 PostgreSQL `bin` 目录加入 `PATH`

备注：

- `backup_db.sh` 会自动兼容常见的 Postgres.app 安装路径
- `backup_db.bat` 会尝试查找常见的 PostgreSQL 安装目录

### 配置文件

确保 `api/.env` 存在，并至少包含以下配置：

```env
DB_HOST=localhost
DB_PORT=5432
DB_USER=postgres
DB_PASSWORD=your_password
DB_NAME=rag_workbench
```

## 输出说明

备份成功后会生成：

- 文件路径：`api/sql/rag_workbench_backup.sql`
- 文件内容：可用于恢复的 PostgreSQL 纯文本 SQL

脚本失败时会短暂生成错误文件：

- `api/sql/rag_workbench_backup.sql.err`

成功后该错误文件会被删除。

## 恢复数据库

macOS / Linux：

```bash
PGPASSWORD=你的密码 psql -h localhost -p 5432 -U postgres -d rag_workbench < api/sql/rag_workbench_backup.sql
```

Windows CMD：

```cmd
set PGPASSWORD=你的密码
psql -h localhost -p 5432 -U postgres -d rag_workbench < api\sql\rag_workbench_backup.sql
```

## 故障排查

### 未找到 `pg_dump`

先确认 PostgreSQL 客户端工具已安装，并且 `pg_dump` 在 `PATH` 中：

```bash
pg_dump --version
```

### `.env` 配置不完整

脚本会校验以下字段：

- `DB_HOST`
- `DB_PORT`
- `DB_USER`
- `DB_PASSWORD`
- `DB_NAME`

缺少任一字段都会直接退出。

### Windows `.env` 解析问题

Windows 批处理对包含特殊字符的值兼容性较差。如果 `DB_PASSWORD` 含有 `&`、`|`、`<`、`>` 等字符，优先使用 Git Bash 执行 `backup_db.sh`。

## 注意事项

1. 每次备份都会覆盖 `api/sql/rag_workbench_backup.sql`。
2. `api/sql/` 属于仓库内备份输出目录，不是运行态缓存目录。
3. 大库备份耗时可能较长，建议在低峰期执行。

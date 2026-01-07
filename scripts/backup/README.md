# 数据库备份脚本

用于备份 RAG Workbench 的 MySQL 数据库到 `api/sql/rag_workbench.sql`。

## 功能特性

- ✅ 自动从 `api/.env` 读取数据库配置
- ✅ 备份所有数据库表和数据
- ✅ 包含存储过程和事件
- ✅ 使用事务保证数据一致性
- ✅ 跨平台支持（Windows/macOS/Linux）
- ✅ 备份文件直接替换 `api/sql/rag_workbench.sql`

## 使用方法

### macOS / Linux

```bash
# 方式 1: 使用相对路径
./scripts/backup/backup_db.sh

# 方式 2: 使用 bash 命令
bash scripts/backup/backup_db.sh
```

### Windows

**方式 1: 使用 PowerShell（推荐）**
```powershell
# 允许执行脚本（首次运行需要）
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# 执行备份
powershell -File scripts\backup\backup_db.ps1
```

**方式 2: 使用 Git Bash**
```bash
./scripts/backup/backup_db.sh
```

**方式 3: 使用命令提示符 (CMD)**
```cmd
scripts\backup\backup_db.bat
```

## 前置要求

### MySQL 客户端工具

脚本需要 `mysqldump` 命令，如果未安装会提示安装方法。

**macOS 安装:**
```bash
brew install mysql-client
```

**Ubuntu/Debian 安装:**
```bash
sudo apt-get install mysql-client
```

**Windows 安装:**

方式 1 - 使用 Scoop（推荐）:
```cmd
scoop install mysql
```

方式 2 - 手动安装:
1. 下载 [MySQL Community Server](https://dev.mysql.com/downloads/mysql/)
2. 安装后将 `bin` 目录添加到系统 PATH 环境变量

### 配置文件

确保 `api/.env` 文件存在，包含以下数据库配置：

```env
# 数据库主机地址
DB_HOST=localhost
# 数据库端口
DB_PORT=3306
# 数据库用户名
DB_USER=root
# 数据库密码
DB_PASSWORD=your_password
# 数据库名称
DB_NAME=rag_workbench
# 数据库字符集
DB_CHARSET=utf8mb4
```

## 输出说明

备份成功后会生成：
- **文件路径**: `api/sql/rag_workbench.sql`
- **文件内容**: 完整的数据库结构和数据（包括 CREATE DATABASE、DROP TABLE 等）

## 恢复数据库

如果需要从备份文件恢复数据库：

```bash
# macOS / Linux
mysql -h localhost -P 3306 -u root -p < api/sql/rag_workbench.sql

# Windows (CMD)
mysql -h localhost -P 3306 -u root -p < api\sql\rag_workbench.sql

# Windows (PowerShell)
Get-Content api\sql\rag_workbench.sql | mysql -h localhost -P 3306 -u root -p
```

## 故障排查

### 备份失败

1. **检查 MySQL 服务是否运行**
   ```bash
   # macOS / Linux
   sudo systemctl status mysql  # Debian/Ubuntu
   brew services list           # macOS Homebrew

   # Windows
   netstat -an | findstr 3306
   ```

2. **测试数据库连接**
   ```bash
   mysql -h localhost -P 3306 -u root -p -e "SHOW DATABASES;"
   ```

3. **检查用户权限**
   确保用户有以下权限：
   - SELECT
   - LOCK TABLES
   - SHOW VIEW
   - EVENT
   - TRIGGER

### Windows 批处理脚本问题

Windows 批处理可能无法正确解析 `.env` 文件中的复杂配置。如果遇到问题：

1. 确保密码中不包含特殊字符（如 `&`, `|`, `<`, `>` 等）
2. 或者使用 Git Bash 运行 `.sh` 脚本（更可靠）

## 备份内容

脚本会备份以下内容：

- ✅ 所有数据库表结构（包含 DROP TABLE）
- ✅ 所有表数据
- ✅ 存储过程（Routines）
- ✅ 事件（Events）
- ✅ 字符集设置（utf8mb4）
- ✅ 使用单事务保证一致性（InnoDB）

## 注意事项

1. **备份文件会覆盖**: 每次备份都会替换 `api/sql/rag_workbench.sql`，如需保留历史备份请手动重命名
2. **大数据库备份**: 如果数据库很大，备份可能需要几分钟时间
3. **生产环境**: 建议在低峰期执行备份，避免影响业务

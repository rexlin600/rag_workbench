# Scripts 脚本目录

此目录包含 RAG Workbench 项目的便捷脚本，用于自动化常见任务。

## 目录结构

```
scripts/
├── install.sh        # Linux 和 macOS 安装依赖（便捷入口）
├── start.sh          # Linux 和 macOS 启动服务（便捷入口）
├── stop.sh           # Linux 和 macOS 停止服务（便捷入口）
├── clean.sh          # Linux 和 macOS 清理临时文件（便捷入口）
├── setup/            # 安装脚本
│   └── install.sh        # 实际的安装脚本
├── start/            # 启动脚本
│   └── start.sh          # 实际的启动脚本
├── stop/             # 停止脚本
│   └── stop.sh           # 实际的停止脚本
├── clean/            # 清理脚本
│   └── clean.sh          # 实际的清理脚本
└── README.md         # 本文件
```

## 使用方法

### Linux / macOS 用户（推荐）

从项目根目录直接运行：

```bash
# 安装依赖
./scripts/install.sh

# 启动服务
./scripts/start.sh

# 停止服务
./scripts/stop.sh

# 清理临时文件
./scripts/clean.sh
```

### Windows 用户

#### 安装依赖

```cmd
scripts\setup\install.bat
```

此脚本会：
- 检查并安装 uv（如未安装）
- 检查 npm 是否已安装
- 安装 API 依赖（使用 uv sync）
- 安装 Web 依赖（使用 npm install）

#### 启动服务

```cmd
scripts\start\start.bat
```

此脚本会：
- 检查并创建 .env 文件（如不存在）
- 启动 API 服务（端口 4000）
- 启动 Web 服务（端口 5173）
- 保存进程 PID 到文件

#### 停止服务

```cmd
scripts\stop\stop.bat
```

此脚本会：
- 停止 API 服务
- 停止 Web 服务
- 清理 PID 文件

#### 清理临时文件

```cmd
scripts\clean\clean.bat
```

此脚本会：
- 清理 `api/temp/` 下的临时文件
- 保留目录结构
- 显示清理统计信息

### Linux / macOS 用户

#### 安装依赖

```bash
./scripts/install.sh
# 或直接运行子目录脚本
./scripts/setup/install.sh
```

#### 启动服务

```bash
./scripts/start.sh
# 或直接运行子目录脚本
./scripts/start/start.sh
```

#### 停止服务

```bash
./scripts/stop.sh
# 或直接运行子目录脚本
./scripts/stop/stop.sh
```

#### 清理临时文件

```bash
./scripts/clean.sh
# 或直接运行子目录脚本
./scripts/clean/clean.sh
```

## 环境要求

### Windows

- Windows 10 或更高版本
- Python 3.10 或更高版本（< 3.13）
- Node.js 16 或更高版本
- uv 包管理器（脚本会自动安装）

### Linux / macOS

- Python 3.10 或更高版本（< 3.13）
- Node.js 16 或更高版本
- uv 包管理器（脚本会自动安装）
- bash

## 配置文件

首次运行 `start.bat` 或 `start.sh` 前，需要配置环境变量：

1. **后端配置**（`api/.env` 文件）：
   - 脚本会自动从 `api/.env.example` 复制生成 `api/.env` 文件
   - 编辑 `api/.env` 文件，配置数据库连接等参数
   - 必填项：`DB_PASSWORD`（数据库密码）

2. **前端配置**（可选）：
   - 复制前端配置文件：
     - Windows: `copy web\.env.example web\.env`
     - Linux/macOS: `cp web/.env.example web/.env`
   - 默认配置已可使用，如需修改 API 地址可编辑 `web/.env`

## 服务访问

启动服务后，可以通过以下地址访问：

- **Web 界面**: http://localhost:5173
- **API 文档**: http://localhost:4000/docs
- **ReDoc 文档**: http://localhost:4000/redoc

## 日志文件

脚本运行时会在 scripts 目录下生成以下文件：

- `.api.pid` / `.web.pid` - 服务进程 PID
- `.api.log` - API 服务日志
- `.web.log` - Web 服务日志

## 故障排除

### Windows

1. **端口被占用**
   - 检查端口 4000 和 5173 是否被占用：
     ```cmd
     netstat -ano | findstr :4000
     netstat -ano | findstr :5173
     ```
   - 使用 `stop.bat` 停止服务

2. **uv 安装失败**
   - 手动安装 uv：
     ```cmd
     powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
     ```
   - 重启终端后重试

3. **服务启动失败**
   - 检查 `.api.log` 和 `.web.log` 日志文件
   - 确保 `.env` 文件配置正确

### Linux / macOS

1. **权限问题**
   - 给脚本添加执行权限：
     ```bash
     chmod +x scripts/*.sh scripts/*/*.sh
     ```

2. **端口被占用**
   - 检查端口：
     ```bash
     lsof -i :4000
     lsof -i :5173
     ```

3. **服务启动失败**
   - 检查日志：
     ```bash
     cat scripts/.api.log
     cat scripts/.web.log
     ```

## 开发模式说明

- **API 服务**: 使用 `--reload` 参数，代码更改会自动重启
- **Web 服务**: 使用 Vite 的热模块替换（HMR），支持热更新

## 贡献

如需添加新脚本或改进现有脚本，请：

1. 在 `scripts/` 目录下创建便捷入口脚本（如 `scripts/new_command.sh`）
2. 在对应的子目录（如 `scripts/new_command/`）下创建实际脚本
3. 确保脚本具有执行权限
4. 添加适当的错误处理
5. 更新此 README 文件
6. 遵循现有脚本的命名和组织规范

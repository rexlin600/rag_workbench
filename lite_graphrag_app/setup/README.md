# lite_graphrag_app 安装和使用说明

## 快速开始

### 1. 安装依赖
```bash
cd setup
./setup.sh
```

### 2. 配置环境变量
```bash
cd ../api
cp .env.example .env
# 编辑 .env 文件，配置必要的环境变量
```

**重要配置项：**
- `JWT_SECRET_KEY` - 必须与 lite_platform 保持一致
- `CAPABILITY_CLIENT_ID` - 服务间调用客户端ID
- `CAPABILITY_CLIENT_SECRET` - 服务间调用密钥
- `PLATFORM_BASE_URL` - lite_platform 服务地址

### 3. 启动服务

**仅启动后端：**
```bash
cd setup
./start.sh
```

**启动全栈服务（后端+前端）：**
```bash
cd setup
./start_all.sh
```

### 4. 停止服务

**停止后端：**
```bash
cd setup
./stop.sh
```

**停止全栈服务：**
```bash
cd setup
./stop_all.sh
```

## 访问地址

- **后端 API:** http://localhost:8080
- **API 文档:** http://localhost:8080/docs
- **前端页面:** http://localhost:5175

## 环境要求

- Python 3.10+
- PostgreSQL 13+（与 lite_platform 共用）
- Redis 6+（与 lite_platform 共用）
- uv 包管理器
- Node.js 16+ (前端)

## 服务依赖

lite_graphrag_app 依赖以下服务：
- **PostgreSQL** - 共享数据库实例
- **Redis** - 共享 Redis 实例
- **lite_platform** - HTTP 能力调用（必须先启动）

**启动顺序：**
1. PostgreSQL & Redis
2. lite_platform
3. lite_graphrag_app

## 故障排查

### 后端启动失败
1. 检查 lite_platform 是否已启动
2. 检查 PostgreSQL 和 Redis 是否运行
3. 检查 .env 文件配置是否正确
4. 查看日志输出的错误信息

### Service Token 获取失败
1. 检查 `CAPABILITY_CLIENT_SECRET` 配置是否正确
2. 检查 `PLATFORM_BASE_URL` 是否可访问
3. 查看 lite_platform 日志

### 前端启动失败
1. 确保后端服务已启动
2. 检查 node_modules 是否安装完整
3. 查看浏览器控制台错误信息

## 开发模式

- 后端：使用 `--reload` 参数，代码变更自动重启
- 前端：使用 Vite 热更新，代码变更自动刷新

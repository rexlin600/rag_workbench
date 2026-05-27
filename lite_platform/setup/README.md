# lite_platform 安装和使用说明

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

- **后端 API:** http://localhost:8081
- **API 文档:** http://localhost:8081/docs
- **前端页面:** http://localhost:5180

## 环境要求

- Python 3.10+
- PostgreSQL 13+
- Redis 6+
- uv 包管理器
- Node.js 16+ (前端)

## 故障排查

### 后端启动失败
1. 检查 PostgreSQL 和 Redis 是否运行
2. 检查 .env 文件配置是否正确
3. 查看日志输出的错误信息

### 前端启动失败
1. 确保后端服务已启动
2. 检查 node_modules 是否安装完整
3. 查看浏览器控制台错误信息

## 开发模式

- 后端：使用 `--reload` 参数，代码变更自动重启
- 前端：使用 Vite 热更新，代码变更自动刷新

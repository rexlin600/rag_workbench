# RAG Workbench API

基于 **FastAPI + SQLModel + Uvicorn + aiomysql** 构建的 API 服务，提供 RAG 工作流的完整后端支持。

## 📖 文档

- **[Milvus Docker 部署指南](docker/milvus-standalone/README.md)** - 使用 Docker Compose 部署 Milvus 向量数据库的完整指南

## 技术栈

- **FastAPI**: 现代、快速的 Web 框架
- **SQLModel**: 结合 SQLAlchemy 和 Pydantic 的 ORM
- **Uvicorn**: ASGI 服务器
- **aiomysql**: 异步 MySQL 驱动
- **python-dotenv**: 环境变量管理
- **uv**: 快速、现代的 Python 包管理器

## 项目结构

```
api/
├── src/
│   ├── __init__.py
│   ├── main.py              # 🚀 程序入口 (初始化 FastAPI, CORS 等)
│   ├── controller/          # 🌐 API 路由控制器
│   │   ├── config/          # 配置管理路由
│   │   ├── workflow/        # 工作流路由
│   │   └── resource/        # 资源管理路由
│   ├── core/                # ⚙️ 核心功能模块
│   │   ├── config.py        # 配置管理
│   │   ├── database.py      # 数据库连接
│   │   └── logger.py        # 日志配置
│   ├── models/              # 📐 数据模型 (SQLModel)
│   ├── schemas/             # 📝 Pydantic 模式
│   ├── services/            # 🔧 业务逻辑服务层
│   │   ├── config/          # 配置服务
│   │   ├── workflow/        # 工作流服务
│   │   └── resource/        # 资源服务
│   └── utils/               # 工具函数
├── .env                    # 🔒 环境变量 (存数据库密码，千万别提交到 Git)
├── .env.example            # 环境变量示例文件
├── db/                     # 🗄️ 数据库脚本
│   └── rag_workbench.sql   # MySQL 数据库初始化脚本
├── config/                 # 配置文件目录
├── pyproject.toml          # 项目配置和依赖管理（使用 uv）
└── uv.lock                 # 依赖锁定文件（由 uv 自动生成）

data/                        # 数据目录（项目根目录下）
├── db/                      # 🗄️ 数据库文件（Milvus、SQLite等）
├── logs/                    # 📋 日志文件
├── temp/                    # ⏱️ 临时文件
│   ├── loaded_document/     # 已加载文档
│   ├── chunked_document/    # 已切块文档
│   ├── embedded_document/   # 已嵌入文档
│   ├── original_document/   # 原始文档
│   └── vector_store_logs/   # 向量存储日志
└── docs/                    # 📄 文档资源
```

## 快速开始

### 前置要求

安装 `uv`（如果尚未安装）：

```bash
# macOS 和 Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# 或者使用 pip
pip install uv

# 或者使用 homebrew (macOS)
brew install uv
```

### 1. 安装依赖

```bash
cd api

# 使用 uv 同步依赖（会自动创建虚拟环境并安装所有依赖）
uv sync

# 如果需要安装开发依赖
uv sync --extra dev

# 如果需要使用 HuggingFace 嵌入策略（需要 torch）
# 注意：torch 对于 macOS x86_64 (Intel Mac) 不再提供官方 wheel
# 如果使用 HuggingFace 嵌入策略，需要手动安装 torch：
# - macOS ARM64 (Apple Silicon): uv sync --extra embedding
# - macOS x86_64 (Intel): 需要从源码编译或使用 conda 安装，或使用 Alibaba Cloud 策略
# - Linux/Windows: uv sync --extra embedding
uv sync --extra embedding
```

### 2. 配置环境变量

**注意**：`.env` 文件位于 `api/` 目录。

复制 `.env.example` 为 `.env` 并修改配置：

```bash
# 从 api 目录执行
cp .env.example .env
```

编辑 `api/.env` 文件，设置数据库连接信息：

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_password
DB_NAME=rag_workbench
```

### 3. 部署向量数据库 (可选)

如果需要使用向量检索功能，需要部署 Milvus 向量数据库：

#### 快速启动 Milvus (推荐)

使用提供的启动脚本：

```bash
cd api/docker/milvus-standalone

# Windows
start.bat

# Linux/macOS
chmod +x start.sh
./start.sh
```

#### 手动启动 Milvus

```bash
cd api/docker/milvus-standalone
docker-compose up -d
```

启动后可访问：
- **Milvus gRPC**: `localhost:19530`
- **Attu 管理界面**: http://localhost:3001

详细说明请参考：[Milvus Docker 部署指南](docker/milvus-standalone/README.md)

### 4. 初始化数据库

使用初始化脚本创建数据库表：

```bash
# 使用 uv run（推荐）
uv run python -m src.db.session init_db

# 或者激活虚拟环境后运行
source .venv/bin/activate  # Linux/macOS
python -m src.db.session init_db
```

该脚本会自动创建所有表结构并初始化默认数据。

### 5. 启动服务

```bash
# 方式一：使用 uv run（推荐，自动使用项目虚拟环境）
uv run python -m src.main

# 方式二：使用 uv run uvicorn
uv run uvicorn src.main:app --host 0.0.0.0 --port 4000 --reload

# 方式三：激活虚拟环境后运行（如果使用 uv sync，虚拟环境在 .venv 目录）
source .venv/bin/activate  # Linux/macOS
# 或
.venv\Scripts\activate  # Windows
python -m src.main
```

### 6. 访问 API 文档

启动服务后，访问以下地址查看 API 文档：

- Swagger UI: http://localhost:4000/docs
- ReDoc: http://localhost:4000/redoc

## API 端点

### 用户相关

- `POST /api/v1/users/` - 创建用户
- `GET /api/v1/users/` - 获取用户列表
- `GET /api/v1/users/{user_id}` - 获取单个用户
- `PUT /api/v1/users/{user_id}` - 更新用户
- `DELETE /api/v1/users/{user_id}` - 删除用户

### 业务数据相关

- `POST /api/v1/items/` - 创建业务数据
- `GET /api/v1/items/` - 获取业务数据列表
- `GET /api/v1/items/{item_id}` - 获取单个业务数据
- `PUT /api/v1/items/{item_id}` - 更新业务数据
- `DELETE /api/v1/items/{item_id}` - 删除业务数据

## 依赖管理

本项目使用 `uv` 作为包管理工具。所有依赖定义在 `pyproject.toml` 中。

### 常用命令

```bash
# 同步依赖（安装/更新所有依赖）
uv sync

# 添加新依赖
uv add <package-name>

# 添加开发依赖
uv add --dev <package-name>

# 移除依赖
uv remove <package-name>

# 更新依赖
uv sync --upgrade

# 在虚拟环境中运行命令
uv run <command>

# 查看已安装的包
uv pip list
```

### 依赖锁定

`uv` 会自动生成 `uv.lock` 文件来锁定依赖版本，确保在不同环境中安装相同版本的依赖。建议将 `uv.lock` 提交到版本控制中。

### 嵌入模型依赖说明

如果使用 **HuggingFace 嵌入策略**，需要安装 `torch` 和 `transformers`：

- **macOS ARM64 (Apple Silicon)**: 
  ```bash
  uv sync --extra embedding
  ```

- **macOS x86_64 (Intel Mac)**: 
  PyTorch 不再为 macOS x86_64 提供官方 wheel。可选方案：
  1. **使用 Alibaba Cloud 嵌入策略**（推荐，无需 torch）
  2. **手动安装 torch**（如果必须使用 HuggingFace 策略）：
     ```bash
     # 在项目虚拟环境中手动安装（使用 uv）
     cd api
     uv pip install torch transformers --python .venv/bin/python
     
     # 或者如果虚拟环境已激活
     uv pip install torch transformers
     ```
     注意：虽然 PyTorch 官方不提供 macOS x86_64 的 wheel，但某些版本（如 2.2.2）可能仍然可用。
  3. **使用 Conda 安装 PyTorch**：
     ```bash
     conda install pytorch -c pytorch
     ```
  4. 从源码编译 PyTorch（不推荐）

- **Linux/Windows**: 
  ```bash
  uv sync --extra embedding
  ```

**注意**: 
- 如果只使用 Alibaba Cloud 嵌入策略，则不需要安装 `torch`。
- 对于 macOS x86_64 用户，`uv sync --extra embedding` 不会自动安装 torch（因为平台标记限制），需要手动安装。

## 开发指南

### 添加新模型

1. 在 `src/models/` 目录下创建新的模型文件
2. 在 `src/models/__init__.py` 中导入新模型
3. 在 `src/main.py` 中导入新模型（确保表结构被创建）
4. 运行 `uv run python -m app.database.init_db` 创建新表

### 添加新 API 路由

1. 在 `src/controller/` 目录下创建新的路由文件
2. 在 `src/main.py` 中注册新路由

### 使用异步数据库会话

```python
from app.database.session import get_session
from sqlalchemy.ext.asyncio import AsyncSession

@router.get("/example")
async def example_endpoint(
    session: AsyncSession = Depends(get_session)
):
    # 使用 session 进行数据库操作
    result = await session.execute(select(Model))
    items = result.scalars().all()
    return items
```

## 注意事项

1. **环境变量**: 确保 `.env` 文件已正确配置，且不要提交到 Git
2. **数据库连接**: 使用 `aiomysql` 进行异步数据库操作
3. **SQLModel**: 模型既是数据库表结构也是 Pydantic Schema
4. **数据库初始化**: 使用 `python -m app.database.init_db` 初始化数据库表结构

## 默认管理员账户

使用 `uv run python -m app.database.init_db` 初始化数据库后，会创建默认管理员账户：

- 用户名: `admin`
- 密码: `admin123`
- 邮箱: `admin@example.com`

**⚠️ 生产环境请务必修改默认密码！**

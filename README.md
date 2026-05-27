# RAG Workbench - 微服务架构版

**RAG Workbench** 是一个可视化的检索增强生成（RAG）系统，用于构建、测试和管理 RAG 流水线。用户可以管理文档、分块策略、嵌入模型、大语言模型，并执行端到端的 RAG 查询，支持多轮对话记忆、混合检索、重排序和流式响应。

## 🏗️ 架构概览

本项目采用**微服务架构**，将原来的单体应用拆分为两个独立的服务：

```
rag_workbench/
├── lite_platform/                    # 平台服务（端口 8081）
│   ├── api/                          # FastAPI 后端
│   ├── web/                          # Vue 3 前端
│   ├── setup/                        # 安装脚本
│   └── sql/                          # 数据库初始化脚本
│
├── lite_graphrag_app/                # RAG 应用服务（端口 8080）
│   ├── api/                          # FastAPI 后端
│   ├── web/                          # Vue 3 前端
│   ├── setup/                        # 安装脚本
│   └── sql/                          # 数据库初始化脚本
│
├── lite_original/                    # 原始参考基线（只读，不维护）
└── README.md                         # 本文件
```

### 服务职责

| 服务 | 端口 | 职责 |
|------|------|------|
| **lite_platform** | 8081 | 平台能力中心：LLM/Embedding/Rerank 配置、文档管理、向量数据库管理、用户认证 |
| **lite_graphrag_app** | 8080 | RAG 应用：对话管理、检索编排、评估能力 |

### 服务间通信

- **认证隔离**：各服务使用独立的 JWT `iss` claim 进行 token 作用域隔离
- **能力调用**：`lite_graphrag_app` 通过 service token 调用 `lite_platform` 的 HTTP 能力接口
- **数据库**：共享 PostgreSQL 实例，但使用不同的 schema（`platform` vs `graphrag`）
- **缓存**：共享 Redis 实例

## 🚀 快速开始

### 环境要求

- **Python**: 3.10+
- **PostgreSQL**: 13+
- **Redis**: 6+
- **uv**: Python 包管理器（[安装指南](https://github.com/astral-sh/uv)）
- **Node.js**: 16+（前端开发）

### 1. 安装平台服务依赖（lite_platform）

```bash
cd lite_platform/setup
./setup.sh        # 安装前后端所有依赖（Python + Node.js）
./init_db.sh      # 初始化数据库（创建表和种子数据）
```

配置环境变量（.env 文件）：
- `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`
- `REDIS_HOST`, `REDIS_PORT`
- `JWT_SECRET_KEY`（必填）
- `CAPABILITY_SERVICE_KEY`（用于服务间调用）

### 2. 启动平台服务

```bash
cd lite_platform/setup
./start.sh        # 启动后端服务
```

启动前端（另开终端）：
```bash
cd lite_platform/web
npm run dev       # 启动前端服务
```

验证服务状态：http://localhost:8081/health

### 3. 安装 RAG 应用服务依赖（lite_graphrag_app）

```bash
cd lite_graphrag_app/setup
./setup.sh        # 安装前后端所有依赖（Python + Node.js）
./init_db.sh      # 初始化数据库（创建表和种子数据）
```

配置环境变量（.env 文件）：
- 数据库和 Redis 配置（与 lite_platform 相同）
- `JWT_SECRET_KEY`（必须与 lite_platform 一致）
- `CAPABILITY_CLIENT_ID`, `CAPABILITY_CLIENT_SECRET`（用于获取 service token）
- `PLATFORM_BASE_URL`（指向 lite_platform 服务地址，如 `http://localhost:8081`）

### 4. 启动 RAG 应用服务

```bash
cd lite_graphrag_app/setup
./start.sh        # 启动后端服务
```

启动前端（另开终端）：
```bash
cd lite_graphrag_app/web
npm run dev       # 启动前端服务
```

验证服务状态：http://localhost:8080/health

## 🌐 访问地址

| 服务 | API | API 文档 | 前端 |
|------|-----|----------|------|
| **lite_platform** | http://localhost:8081 | http://localhost:8081/docs | http://localhost:5174 |
| **lite_graphrag_app** | http://localhost:8080 | http://localhost:8080/docs | http://localhost:5175 |

## 🛠️ 技术栈

### 后端
- **框架**: FastAPI / Python 3.10+
- **数据库**: SQLModel (PostgreSQL with asyncpg)
- **缓存**: Redis
- **向量数据库**: Milvus (默认), Chroma, DashVector
- **认证**: JWT (HS256) + Redis 验证

### 前端
- **框架**: Vue 3 / Vite
- **语言**: TypeScript
- **样式**: Tailwind CSS
- **状态管理**: Pinia

## 🔑 认证机制

### 用户认证
- 基于 JWT 的用户认证，使用 HS256 算法
- Token 存储在 Redis 中，支持注销（黑名单机制
- 支持 token 自动刷新

### 服务间认证
- **Capability Service Token**: 用于 `lite_graphrag_app` 调用 `lite_platform` 能力接口
- 有效期：24 小时，提前 5 分钟刷新
- 获取方式：`POST /api/v1/capability/token`（使用 `CAPABILITY_CLIENT_ID` 和 `CAPABILITY_CLIENT_SECRET`）

## 📦 服务依赖

### lite_platform 依赖
- PostgreSQL（必须）
- Redis（必须）

### lite_graphrag_app 依赖
- PostgreSQL（必须，与 lite_platform 共用）
- Redis（必须，与 lite_platform 共用）
- lite_platform HTTP 服务（必须）

### 启动顺序
1. PostgreSQL & Redis
2. lite_platform
3. lite_graphrag_app

## 📂 数据库架构

### Schema 隔离
- **lite_platform**: 使用 `platform` schema
- **lite_graphrag_app**: 使用 `graphrag` schema

### 主要数据表

#### platform schema（lite_platform）
- `user` - 用户信息
- `llm_config` - 大语言模型配置
- `embedding_model` - 嵌入模型配置
- `rerank_config` - 重排序模型配置
- `vector_database` - 向量数据库配置
- `document_loader` - 文档加载器配置
- `chunking_strategy` - 分块策略配置
- `collection_metadata` - 集合元数据
- `datahub_document` - 文档数据
- `datahub_chunk` - 文档分块
- `ingestion_job` - 数据摄取任务
- `prompt_template` - 提示词模板

#### graphrag schema（lite_graphrag_app）
- `knowledge_base` - 知识库
- `chat_session` - 对话会话
- `message` - 对话消息
- `message_retrieval_detail` - 检索详情
- `qa_config_defaults` - QA 配置默认值
- `prompt_template` - 提示词模板（RAG 应用专用）

## 🔧 开发指南

### 后端开发

```bash
cd lite_platform/api  # 或 lite_graphrag_app/api
uv sync --extra dev   # 安装开发依赖
uv run pytest        # 运行测试
```

### 前端开发

```bash
cd lite_platform/web  # 或 lite_graphrag_app/web
npm install
npm run dev
```

### 代码规范
- **后端**: Ruff（代码检查）+ Black（格式化）
- **前端**: ESLint + Prettier

## 🧪 测试

### 后端测试
```bash
cd lite_platform/api
uv run pytest
```

### 前端测试
```bash
cd lite_platform/web
npm run test
```

## 📝 API 文档

- **lite_platform**: http://localhost:8081/docs
- **lite_graphrag_app**: http://localhost:8080/docs

## 🔒 安全注意事项

1. **生产环境部署前必须修改**：
   - `JWT_SECRET_KEY`: 使用强随机密钥
   - `CAPABILITY_SERVICE_KEY`: 使用强随机密钥
   - `CAPABILITY_CLIENT_SECRET`: 使用强随机密钥

2. **不要提交敏感信息到版本控制**：
   - `.env` 文件
   - API 密钥
   - 数据库密码

## 🐛 故障排查

### 服务启动失败
1. 检查 PostgreSQL 和 Redis 是否运行
2. 检查 `.env` 文件配置是否正确
3. 查看日志输出的错误信息

### Service Token 获取失败
1. 检查 `CAPABILITY_CLIENT_SECRET` 配置是否正确
2. 检查 `PLATFORM_BASE_URL` 是否可访问
3. 查看 lite_platform 日志

### 数据库连接失败
1. 检查 PostgreSQL 是否启动
2. 检查数据库连接配置是否正确
3. 确认数据库 schema 是否已初始化：`cd setup && ./init_db.sh`
4. 对于 lite_graphrag_app，确认 lite_platform 的数据库已先初始化（跨 schema 外键依赖）

### 数据库表不存在或缺少数据
1. 重新运行数据库初始化：`cd setup && ./init_db.sh`
2. 检查 SQL 文件是否存在：`ls ../sql/init.sql`
3. 手动检查数据库：`psql -U postgres -d rag_workbench -c "\dt platform.*"` 或 `\dt graphrag.*`

## 📚 参考文档

- [lite_platform 详细文档](./lite_platform/setup/README.md)
- [lite_graphrag_app 详细文档](./lite_graphrag_app/setup/README.md)
- [原始单体应用文档](./lite_original/README.md)（已废弃）

## 📄 许可证

本项目采用 MIT 许可证。详见 LICENSE 文件。

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

## 📮 联系方式

如有问题或建议，请通过 GitHub Issues 联系。
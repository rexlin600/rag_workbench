# RAG Workbench

可视化 RAG 系统，支持文档处理、知识问答、多轮对话、检索增强生成。

## 项目结构

```
rag_workbench/
├── doc_studio/           ← 文档工作室 — 文档加载/切块/嵌入/入库
├── graphrag_app/         ← RAG 应用 — 对话/检索/多轮记忆/评估
└── templates/
    └── app-template/     ← 新应用脚手架模板
```

两个服务**完全独立**：各自拥有数据库、前端、engine 运行时，可单独部署，互不依赖。

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.10+ / FastAPI / SQLModel / PostgreSQL / Redis |
| 前端 | Vue 3 / Vite / TypeScript / Tailwind CSS / Pinia |
| 向量数据库 | Milvus / Chroma / DashVector |
| 包管理 | uv（后端）/ npm（前端）|

## 快速开始

### 环境要求

- Python >= 3.10
- Node.js >= 16
- PostgreSQL 13+
- Redis 6+
- [uv](https://docs.astral.sh/uv/)（Python 包管理器）

### 一键安装

```bash
# DocStudio
cd doc_studio/src/doc_studio && ./setup.sh

# Graphrag App
cd graphrag_app/src/graphrag_app && ./setup.sh
```

### 数据库初始化

```bash
# DocStudio（6 张表 + 种子数据）
createdb doc_studio
psql -d doc_studio -f doc_studio/sql/init.sql

# Graphrag App（10 张表 + 种子数据）
createdb graphrag_app
psql -d graphrag_app -f graphrag_app/sql/init.sql
```

### 启动服务

```bash
# DocStudio
cd doc_studio/src/doc_studio
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload

# Graphrag App
cd graphrag_app/src/graphrag_app
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload
```

### 启动前端

```bash
# DocStudio
cd doc_studio/web && npm run dev

# Graphrag App
cd graphrag_app/web && npm run dev
```

## 访问地址

| 服务 | API | API 文档 |
|------|-----|----------|
| DocStudio | http://localhost:8080 | http://localhost:8080/docs |
| Graphrag App | http://localhost:8080 | http://localhost:8080/docs |

> 两个服务默认均使用 port 8080，独立部署时互不影响。

## 服务职责

### DocStudio — 文档工作室

文档加工平台，只做两件事：

1. **数据加工** — 文档加载 → 切块 → 嵌入（向量化）→ 入库
2. **资源管理** — 集合/切片/文档/向量数据的查看和管理

数据库：`doc_studio`（6 张表：users, embedding_models, vector_database, document_loaders, chunking_strategies, collection_metadata）

### Graphrag App — RAG 应用

独立 RAG 应用：

- 拥有自己的用户、认证、LLM/Embedding/Rerank/Search 配置
- 多轮对话、多轮记忆、流式输出
- LangGraph DAG 编排
- 内嵌 engine 运行时，不依赖 DocStudio 的任何 API

数据库：`graphrag_app`（10 张表）

## 开发指南

### 后端

```bash
cd doc_studio/src/doc_studio      # 或 graphrag_app/src/graphrag_app
uv sync --extra dev               # 安装开发依赖
uv run pytest                     # 运行测试
uv run ruff check .               # 代码检查
uv run black .                    # 格式化
```

### 前端

```bash
cd doc_studio/web                 # 或 graphrag_app/web
npm install
npm run dev                       # 开发服务器
npm run build                     # 生产构建
npm run lint                      # 代码检查
```

## 创建新应用

基于脚手架模板快速创建新的 RAG/Agent 应用：

```bash
cp -r templates/app-template/ my_agent_app/
cd my_agent_app
# 参考 README.md 完成配置
```

## 安全注意事项

生产环境部署前必须修改：
- `JWT_SECRET_KEY` — 使用强随机密钥
- `.env` 文件不要提交到版本控制

## 许可证

MIT

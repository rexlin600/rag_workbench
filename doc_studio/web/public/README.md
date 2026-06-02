# DocStudio

文档工作室 — 文档加载 / 切块 / 嵌入 / 入库的数据加工平台。

## 核心功能

- **文档加载** — 支持 15 种文件格式（PDF、Word、Excel、Markdown、CSV 等）
- **文档切块** — 4 种策略（不切块、递归切块、Markdown 切块、语义切块）
- **文档嵌入** — 支持阿里云、智谱 AI、HuggingFace 本地模型
- **集合管理** — 创建/管理向量数据库集合（Milvus、Chroma、DashVector）
- **向量存储** — 批量入库、数据查询、向量检索
- **资源管理** — 加载文档、切块文档、嵌入文档、集合资源的查看与管理

## 快速开始

### 环境要求

- Python >= 3.10
- Node.js >= 16
- PostgreSQL 13+
- Redis 6+
- [uv](https://docs.astral.sh/uv/)

### 安装依赖

```bash
cd src/doc_studio && ./setup.sh
```

### 数据库初始化

```bash
createdb doc_studio
psql -d doc_studio -f sql/init.sql
```

### 启动服务

```bash
# 后端
cd src/doc_studio
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload

# 前端
cd web && npm run dev
```

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python / FastAPI / SQLModel / PostgreSQL / Redis |
| 前端 | Vue 3 / Vite / TypeScript / Tailwind CSS |
| 向量数据库 | Milvus / Chroma / DashVector |
| 包管理 | uv（后端）/ npm（前端）|

## 数据库

数据库名：`doc_studio`（6 张表 + 种子数据）

| 表 | 说明 |
|---|---|
| users | 用户表 |
| embedding_models | Embedding 模型配置 |
| vector_database | 向量数据库配置 |
| document_loaders | 文档加载器配置 |
| chunking_strategies | 切块策略配置 |
| collection_metadata | 向量集合元数据 |

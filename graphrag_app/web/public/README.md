# Graphrag App

独立 RAG 应用 — 知识问答、多轮记忆、LangGraph DAG 编排。

## 核心功能

- **对话管理** — 会话 CRUD、消息存储、游标分页
- **多轮记忆** — 相关历史 Top-N、记忆去噪/去重、会话摘要、Token 预算截断
- **LangGraph 编排** — DAG 拓扑：意图分类 → 记忆构建 → 查询重写 → 检索 → 生成
- **检索引擎** — 语义向量检索、BM25 关键词检索、混合检索 + RRF 融合、Rerank 重排序
- **流式输出** — SSE 实时推送、推理过程展示、深度思考进程
- **评估系统** — RAGAS LLM-as-Judge、评估趋势追踪

## 快速开始

### 环境要求

- Python >= 3.10
- Node.js >= 16
- PostgreSQL 13+
- Redis 6+
- [uv](https://docs.astral.sh/uv/)

### 安装依赖

```bash
cd src/graphrag_app && ./setup.sh
```

### 数据库初始化

```bash
createdb graphrag_app
psql -d graphrag_app -f sql/init.sql
```

### 启动服务

```bash
# 后端
cd src/graphrag_app
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload

# 前端
cd web && npm run dev
```

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python / FastAPI / SQLModel / PostgreSQL / Redis |
| 前端 | Vue 3 / Vite / TypeScript / Tailwind CSS |
| LLM | LangChain / ChatOpenAI / 多提供商支持 |
| 编排 | LangGraph / StateGraph |
| 评估 | RAGAS |
| 包管理 | uv（后端）/ npm（前端）|

## 数据库

数据库名：`graphrag_app`（10 张表 + 种子数据）

| 表 | 说明 |
|---|---|
| users | 用户表 |
| llm_config | LLM 配置 |
| embedding_config | Embedding 配置 |
| rerank_config | Rerank 配置 |
| search_config | 检索配置 |
| prompt_template | 提示词模板 |
| qa_config_defaults | 问答默认配置 |
| chat_sessions | 会话表 |
| messages | 消息表 |
| message_retrieval_details | 检索详情表 |

## LangGraph DAG

```
resolve_config → classify_intent → [early_return | build_memory → rewrite_query → retrieve] → END
```

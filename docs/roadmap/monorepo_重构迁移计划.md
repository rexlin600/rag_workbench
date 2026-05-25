# Monorepo 重构迁移计划

| 项 | 内容 |
|---|---|
| 版本 | v5.0 |
| 更新日期 | 2026-05-25 |
| 策略 | 三服务独立部署，HTTP 互调，渐进替代 `lite_original` |
| 参考基线 | `lite_original/`（持续迭代，迁移期不封版）|

---

## 1. 决策背景与核心原则

### 1.1 目标

将 `lite_original/`（单体 FastAPI + Vue 单体）拆分为三个**职责独立、可独立部署**的服务，通过 HTTP API 单向调用，最终完全替代 `lite_original`。

### 1.2 核心原则

| 原则 | 说明 |
|---|---|
| 每服务自成体系 | 独立 FastAPI 后端 + Vue 3 前端 + 独立 PostgreSQL Database |
| HTTP 调用替代进程内调用 | 服务间通过 HTTP/SSE 通信，不跨服务 Python import |
| 调用方向严格单向 | `lite_graph_rag` → `lite_data_hub` → `lite_llm_studio`，禁止反向 |
| 无 SDK | 服务间调用直接用 `httpx`，不单独发布 Python SDK |
| lite_original 持续运行 | 不封版，新功能继续在 `lite_original` 落地，迁移时携带 |
| langchain 限定在 rag 层 | `lite_llm_studio` / `lite_data_hub` 内部可用，但对外接口不暴露 langchain 类型；`lite_graph_rag` 作为应用层可自由使用 LangGraph/LangChain，通过本地 Adapter 接入上游 HTTP 接口 |

---

## 2. 总体架构

```
┌──────────────────────────────────────────────────────────────────┐
│  用户浏览器                                                       │
│  ├── RAG 业务 UI        (lite_graph_rag/web)                     │
│  ├── Data Hub Admin UI  (lite_data_hub/web)                      │
│  └── LLM Studio Admin UI(lite_llm_studio/web)                    │
└──────────────┬──────────────────┬──────────────────┬─────────────┘
               │                  │                  │
               ▼                  ▼                  ▼
  ┌────────────────────┐ ┌──────────────────┐ ┌──────────────────┐
  │  lite_graph_rag    │ │  lite_data_hub   │ │  lite_llm_studio │
  │  :8000             │ │  :8100           │ │  :8200           │
  │                    │─→                  │─→                  │
  │                    │─────────────────────→                  │
  └────────────────────┘ └──────────────────┘ └──────────────────┘
               │                  │                  │
               ▼                  ▼                  ▼
  ┌──────────────────────────────────────────────────────────────┐
  │  PostgreSQL（单实例，三个独立 Database）                       │
  │    rag_db          │  data_hub_db     │  llm_studio_db        │
  └──────────────────────────────────────────────────────────────┘
                        ┌────────────────────────────────────────┐
                        │  Milvus / Chroma（向量数据库）          │
                        │  MinIO / S3（文件原始存储）             │
                        │  Redis（Session / Cache）              │
                        └────────────────────────────────────────┘
```

### 调用链

```
lite_graph_rag  ──HTTP──→  lite_llm_studio   # LLM 推理 / Embedding / Rerank
lite_graph_rag  ──HTTP──→  lite_data_hub     # 文档检索 / Collection 查询
lite_data_hub   ──HTTP──→  lite_llm_studio   # Embedding（摄入管道）
```

---

## 3. 各服务定位与职责

### 3.1 `lite_llm_studio`（端口 8200）

**定位：** AI 模型网关，统一管理所有外部 AI 供应商，对上游提供标准 OpenAI 兼容接口。

| 层 | 职责 |
|---|---|
| **代理层**（`/v1/*`）| OpenAI 兼容接口（`/v1/chat/completions`、`/v1/embeddings`、`/v1/rerank`），转发到对应 Provider |
| **管理层**（`/admin/*`）| LLM / Embedding / Rerank / PromptTemplate 配置 CRUD；API Key 管理；连通性测试 |
| **前端**（Admin UI）| 供应商列表、模型参数配置、API Key 管理页 |

**阶段性简化（Phase A）：**
- 鉴权：代理层 Bearer API Key（简单哈希存库），管理层 JWT
- 暂不实现：VK rpm/tpm 限流、Provider 灾备切换、使用量统计

---

### 3.2 `lite_data_hub`（端口 8100）

**定位：** 文档数据处理平台，管理文档全生命周期（上传 → 解析 → 切块 → 向量化 → 存储 → 检索），Embedding 通过调用 `lite_llm_studio` 获取。

| 层 | 职责 |
|---|---|
| **摄入层**（`/v1/ingest/*`）| 文档上传、触发摄入 Job（有限状态机编排）、Job 进度查询 |
| **原语层**（`/v1/primitives/*`）| 独立调用：`parse`、`chunk`、`embed`、Collection `upsert`/`search` |
| **资源层**（`/v1/collections/*`、`/v1/documents/*`）| Collection / Document / Chunk 查询管理 |
| **管理层**（`/admin/*`）| Loader / ChunkingStrategy / VectorDB 配置 CRUD；API Key 管理 |
| **前端**（Admin UI）| 文档上传、切块策略配置、Collection 浏览器、摄入进度 |

**摄入有限状态机（Ingest FSM）：**

```
PENDING → PARSED → CHUNKED → EMBEDDED → UPSERTED → DONE
   ↑失败保留 phase，支持断点续跑，不自动重试，由 API 手动触发
```

---

### 3.3 `lite_graph_rag`（端口 8000）

**定位：** Advanced RAG 业务应用，基于 LangGraph 编排完整 RAG 链路，通过 HTTP 调用 `lite_data_hub`（检索）和 `lite_llm_studio`（LLM/Rerank），最终面向终端用户提供多轮对话、知识库管理、评估等功能。

| 层 | 职责 |
|---|---|
| **对话层**（`/v1/chat/*`）| 多轮会话管理、SSE 流式 RAG 问答 |
| **知识库层**（`/v1/knowledge-bases/*`）| KnowledgeBase CRUD（封装多个 data_hub Collection）|
| **评估层**（`/v1/eval/*`）| 评估集/任务/结果管理（RAGAS Judge、ROUGE-L）|
| **配置层**（`/admin/*`）| QA 默认参数配置、Prompt Template 管理 |
| **前端**（业务 UI）| 对话界面、RAG 流程可视化、评估 Dashboard、KnowledgeBase 管理 |

**本地 LangChain Adapter（不依赖 SDK）：**
```
adapters/chat_studio.py   → ChatStudio(BaseChatModel)     # 包装 LLMStudioHTTPClient
adapters/studio_embed.py  → StudioEmbeddings(Embeddings)  # 包装 LLMStudioHTTPClient
```
LangGraph 节点零改造，通过 Adapter 接入 HTTP 接口。

---

## 4. 数据库设计

### 4.1 划分原则

PostgreSQL **单实例，三个独立 Database**：逻辑隔离，独立备份，未来可无缝分实例。  
服务间数据访问**只通过 HTTP API**，禁止跨 Database SQL 查询。

### 4.2 表归属清单

#### `llm_studio_db`

| 表名 | 来源 | 说明 |
|---|---|---|
| `users` | 搬迁（Admin 用户）| 网关管理员账号 |
| `llm_config` | 搬迁 | LLM 供应商 / 模型配置（含 `api_key_env`、`default_parameters`、`provider_extra`）|
| `embedding_models` | 搬迁 | Embedding 模型配置 |
| `rerank_config` | 搬迁 | Rerank 模型配置 |
| `prompt_templates` | 搬迁（通用模板）| 非 RAG 业务的通用 Prompt |
| `api_keys` | **新增** | 简化版 API Key（`name`、`hashed_key`、`key_prefix`、`scopes`、`is_enabled`）|

#### `data_hub_db`

| 表名 | 来源 | 说明 |
|---|---|---|
| `users` | 搬迁（Admin 用户）| Data Hub 管理员账号 |
| `document_loaders` | 搬迁 | Loader 策略配置 |
| `chunking_strategies` | 搬迁 | Chunking 策略配置 |
| `vector_database` | 搬迁 | 向量库连接配置 |
| `collection_metadata` | 搬迁 | Collection 元数据 |
| `datahub_files` | **新增** | 原始文件元数据（`storage_key`、`mime`、`sha256`、`size_bytes`）|
| `datahub_documents` | **新增** | 解析后文档（`file_id`、`collection_id`、`loader_id`、`status`、`raw_meta jsonb`）|
| `datahub_chunks` | **新增** | 切块结果（`document_id`、`collection_id`、`ordinal`、`text`、`metadata jsonb`、`vector_id`）|
| `ingestion_jobs` | **新增** | 摄入 Job（`collection_id`、`document_id`、`phase enum`、`progress`、`error`、`started_at`）|
| `api_keys` | **新增** | 供 lite_graph_rag 调用时鉴权 |

#### `rag_db`

| 表名 | 来源 | 说明 |
|---|---|---|
| `users` | 搬迁（终端用户）| 对话终端用户账号 |
| `chat_sessions` | 搬迁 | 多轮会话 |
| `messages` | 搬迁 | 消息（含 `thought_content`、`statistics_data`）|
| `message_retrieval_details` | 搬迁 | 检索引用详情 |
| `qa_config_defaults` | 搬迁 | QA 默认参数 |
| `prompt_templates` | 搬迁（RAG 业务模板）| RAG 专属 Prompt（Query Rewrite / Grade / Answer）|
| `eval_sets` | 搬迁 | 评估数据集 |
| `eval_questions` | 搬迁 | 评估题目 |
| `evaluation_tasks` | 搬迁 | 评估任务 |
| `evaluation_runs` | 搬迁 | 评估批次 |
| `evaluation_results` | 搬迁 | 逐题结果 |
| `evaluation_baselines` | 搬迁 | 评估基线 |
| `knowledge_bases` | **新增（Phase C）** | `id`、`name`、`owner_id`、`collection_ids jsonb`、`settings jsonb` |
| `pipeline_chunks` | **预留（Phase D）** | Parent-Child / RAPTOR 层级块（`kb_id`、`parent_chunk_id`、`level`、`text`、`datahub_chunk_id`）|
| `graph_nodes` | **预留（Phase D）** | 知识图谱节点（`kb_id`、`type`、`name`、`properties jsonb`）|
| `graph_edges` | **预留（Phase D）** | 知识图谱边（`kb_id`、`src_node_id`、`dst_node_id`、`relation`）|

---

## 5. 目录结构

### 5.1 总览

```
rag_workbench/
├── lite_original/              ← 只读参考基线（持续迭代，不封版）
│   ├── api/
│   └── web/
├── lite_llm_studio/            ← LLM 网关服务（:8200）
│   ├── api/                    ← FastAPI 后端
│   └── web/                    ← Vue 3 Admin UI
├── lite_data_hub/              ← 数据处理平台（:8100）
│   ├── api/                    ← FastAPI 后端
│   └── web/                    ← Vue 3 Admin UI
├── lite_graph_rag/             ← Advanced RAG 系统（:8000）
│   ├── api/                    ← FastAPI 后端
│   └── web/                    ← Vue 3 业务 UI
├── docs/
│   ├── roadmap/
│   └── sql/
├── 功能迭代计划.md
└── CLAUDE.md
```

### 5.2 `lite_llm_studio/api/` 详细结构

```
lite_llm_studio/api/
├── src/lite_llm_studio/
│   ├── main.py                         ← FastAPI app、CORS、路由注册
│   ├── core/
│   │   ├── config.py                   ← Pydantic Settings（DATABASE_URL、JWT_SECRET_KEY 等）
│   │   ├── database.py                 ← SQLModel + asyncpg，get_session()
│   │   ├── auth_middleware.py          ← JWT（Admin）+ API Key（/v1/* proxy）双轨鉴权
│   │   ├── security.py                 ← JWT encode/decode、API Key 哈希
│   │   ├── cache.py                    ← Redis 连接管理
│   │   ├── logging.py                  ← Loguru + request_id ContextVar
│   │   └── init_data.py                ← 启动初始化（默认 Admin 账号）
│   ├── models/
│   │   ├── user.py
│   │   ├── llm_config.py
│   │   ├── embedding_model.py
│   │   ├── rerank_config.py
│   │   ├── prompt_template.py
│   │   └── api_key.py                  ← ApiKey（name、hashed_key、key_prefix、scopes、is_enabled）
│   ├── schemas/
│   │   ├── openai/                     ← OpenAI 兼容请求/响应 schema
│   │   │   ├── chat.py                 ← ChatCompletionRequest / Response / StreamChunk
│   │   │   ├── embeddings.py           ← EmbeddingRequest / Response
│   │   │   ├── rerank.py               ← RerankRequest / Response
│   │   │   └── models.py               ← ModelListResponse
│   │   ├── admin/
│   │   │   ├── llm_config.py
│   │   │   ├── embedding.py
│   │   │   ├── rerank.py
│   │   │   ├── api_key.py
│   │   │   └── prompt_template.py
│   │   └── auth.py
│   ├── controller/
│   │   ├── openai/                     ← /v1/* 代理端点
│   │   │   ├── chat_completions.py     ← POST /v1/chat/completions（stream + non-stream）
│   │   │   ├── embeddings.py           ← POST /v1/embeddings
│   │   │   ├── rerank.py               ← POST /v1/rerank
│   │   │   └── models.py               ← GET /v1/models
│   │   ├── admin/
│   │   │   ├── llm_config_api.py
│   │   │   ├── embedding_api.py
│   │   │   ├── rerank_api.py
│   │   │   ├── api_key_api.py
│   │   │   └── prompt_template_api.py
│   │   └── auth_api.py
│   └── services/
│       ├── providers/
│       │   ├── llm/                    ← LLM 策略工厂（搬迁 ChatOpenAIExtended + LLMRunnable）
│       │   ├── embedding/              ← Embedding 策略工厂（搬迁）
│       │   └── rerank/                 ← Rerank 策略工厂（搬迁）
│       ├── proxy/
│       │   └── proxy_service.py        ← 代理转发核心逻辑（选 provider → 转发 → 错误处理）
│       ├── api_key_service.py
│       ├── llm_config_service.py
│       ├── embedding_model_service.py
│       ├── rerank_config_service.py
│       └── prompt_template_service.py
├── tests/
│   ├── conftest.py
│   ├── test_proxy_chat.py
│   ├── test_proxy_embeddings.py
│   ├── test_proxy_rerank.py
│   └── test_admin_crud.py
├── pyproject.toml
└── .env.example
```

### 5.3 `lite_data_hub/api/` 详细结构

```
lite_data_hub/api/
├── src/lite_data_hub/
│   ├── main.py
│   ├── core/
│   │   ├── config.py                   ← 含 LLM_STUDIO_BASE_URL、LLM_STUDIO_API_KEY
│   │   ├── database.py
│   │   ├── auth_middleware.py          ← JWT（Admin）+ X-Api-Key（/v1/* resource/primitives）
│   │   ├── security.py
│   │   ├── cache.py
│   │   ├── logging.py
│   │   └── init_data.py
│   ├── models/
│   │   ├── user.py
│   │   ├── document_loader.py
│   │   ├── chunking_strategy.py
│   │   ├── vector_database.py
│   │   ├── collection_metadata.py
│   │   ├── api_key.py
│   │   ├── datahub_file.py             ← DataHubFile（storage_key、mime、sha256、size_bytes）
│   │   ├── datahub_document.py         ← DataHubDocument（file_id、collection_id、loader_id、status）
│   │   ├── datahub_chunk.py            ← DataHubChunk（document_id、ordinal、text、metadata、vector_id）
│   │   └── ingestion_job.py            ← IngestionJob（collection_id、phase、progress、error）
│   ├── schemas/
│   │   ├── ingest/                     ← upload、job、job_status schema
│   │   ├── primitives/                 ← parse/chunk/embed/upsert/search schema
│   │   ├── resource/                   ← collection/document/chunk 查询 schema
│   │   └── admin/                      ← loader/chunker/vectordb/api_key schema
│   ├── controller/
│   │   ├── ingest/
│   │   │   ├── upload_api.py           ← POST /v1/ingest/documents
│   │   │   └── job_api.py              ← GET /v1/ingest/jobs/{id}、POST /v1/ingest/jobs/{id}/retry
│   │   ├── primitives/
│   │   │   ├── loaders_api.py          ← POST /v1/primitives/parse
│   │   │   ├── chunkers_api.py         ← POST /v1/primitives/chunk
│   │   │   ├── embeddings_api.py       ← POST /v1/primitives/embed
│   │   │   └── collections_api.py      ← POST /v1/collections/{id}/upsert、search、hybrid-search
│   │   ├── resource/
│   │   │   ├── collections_api.py      ← CRUD /v1/collections
│   │   │   ├── documents_api.py        ← GET /v1/documents
│   │   │   └── chunks_api.py           ← GET /v1/chunks
│   │   └── admin/
│   │       ├── loaders_api.py
│   │       ├── chunkers_api.py
│   │       ├── vector_databases_api.py
│   │       └── api_key_api.py
│   ├── services/
│   │   ├── engine/
│   │   │   ├── loaders/                ← 搬迁：14 种 Loader 策略工厂
│   │   │   ├── chunks/                 ← 搬迁：4 种 Chunking 策略工厂（simple/layered/semantic/no_chunk）
│   │   │   ├── vectorstore/
│   │   │   │   ├── collection/         ← 搬迁：Milvus / Chroma / DashVector Collection 工厂
│   │   │   │   └── store/              ← 搬迁：VectorStore 写入工厂
│   │   ├── ingest/
│   │   │   └── ingest_service.py       ← FSM 编排（PENDING→PARSED→CHUNKED→EMBEDDED→UPSERTED→DONE）
│   │   ├── search/
│   │   │   └── search_service.py       ← 相似性检索（semantic/BM25/hybrid RRF），embedding 调 llm_studio
│   │   ├── file_storage/
│   │   │   └── storage_service.py      ← MinIO / S3 适配器（上传/下载/删除）
│   │   └── clients/
│   │       └── llm_studio_client.py    ← httpx 调用 lite_llm_studio /v1/embeddings
│   ├── tests/
│   ├── pyproject.toml
│   └── .env.example
```

### 5.4 `lite_graph_rag/api/` 详细结构

```
lite_graph_rag/api/
├── src/lite_graph_rag/
│   ├── main.py
│   ├── core/
│   │   ├── config.py                   ← 含 LLM_STUDIO_BASE_URL/API_KEY、DATA_HUB_BASE_URL/API_KEY
│   │   ├── database.py
│   │   ├── auth_middleware.py          ← JWT（终端用户）
│   │   ├── security.py
│   │   ├── cache.py
│   │   ├── logging.py
│   │   └── init_data.py
│   ├── models/
│   │   ├── user.py
│   │   ├── chat_session.py
│   │   ├── message.py
│   │   ├── message_retrieval_detail.py
│   │   ├── qa_config_defaults.py
│   │   ├── prompt_template.py
│   │   ├── eval_set.py
│   │   ├── eval_question.py
│   │   ├── evaluation_task.py
│   │   ├── evaluation_run.py
│   │   ├── evaluation_result.py
│   │   ├── evaluation_baseline.py
│   │   ├── knowledge_base.py           ← KnowledgeBase（Phase C，name/owner_id/collection_ids/settings）
│   │   ├── pipeline_chunk.py           ← PipelineChunk（Phase D 预留，建表但不实现业务）
│   │   ├── graph_node.py               ← GraphNode（Phase D 预留）
│   │   └── graph_edge.py               ← GraphEdge（Phase D 预留）
│   ├── schemas/
│   │   ├── chat/
│   │   ├── qa/
│   │   ├── knowledge_base/             ← KnowledgeBase CRUD schema
│   │   ├── evaluation/
│   │   └── config/
│   ├── controller/
│   │   ├── chat/
│   │   │   ├── session_api.py          ← /v1/chat/sessions CRUD
│   │   │   └── message_api.py          ← /v1/chat/sessions/{id}/messages
│   │   ├── qa/
│   │   │   └── document_qa_api.py      ← POST /v1/document-qa（SSE 流式）
│   │   ├── knowledge_base/
│   │   │   └── kb_api.py               ← /v1/knowledge-bases CRUD（Phase C）
│   │   ├── evaluation/
│   │   │   ├── eval_set_api.py
│   │   │   ├── eval_task_api.py
│   │   │   └── eval_result_api.py
│   │   └── admin/
│   │       ├── qa_config_api.py
│   │       └── prompt_template_api.py
│   ├── services/
│   │   ├── graph/                      ← LangGraph 编排（搬迁 + 改造）
│   │   │   ├── state.py                ← RAGState TypedDict
│   │   │   ├── nodes.py                ← 节点函数（retrieve 改调 DataHubClient，LLM 改调 ChatStudio）
│   │   │   ├── graph.py                ← build_rag_graph()
│   │   │   └── router.py               ← 意图路由
│   │   ├── memory/                     ← 搬迁（builder/formatter/summary），embedding 改调 StudioEmbeddings
│   │   ├── chat/                       ← 搬迁（chat_qa_service / chat_session_service）
│   │   ├── retrieval/
│   │   │   └── retrieval_service.py    ← 编排：embed(studio) → search(data_hub) → rerank(studio)
│   │   ├── evaluation/                 ← 搬迁（eval_judge / eval_metrics）
│   │   ├── knowledge_base/
│   │   │   └── kb_service.py           ← KnowledgeBase CRUD（Phase C）
│   │   ├── config/
│   │   │   └── qa_config_resolver.py   ← 搬迁
│   │   └── clients/
│   │       ├── llm_studio_client.py    ← httpx 调用 lite_llm_studio /v1/*
│   │       └── data_hub_client.py      ← httpx 调用 lite_data_hub /v1/*
│   ├── adapters/                       ← LangChain Adapter（HTTP → LangChain 接口）
│   │   ├── chat_studio.py              ← ChatStudio(BaseChatModel)
│   │   └── studio_embeddings.py        ← StudioEmbeddings(Embeddings)
│   ├── tests/
│   ├── pyproject.toml
│   └── .env.example
```

---

## 6. 认证与凭据（简化版）

### 6.1 各服务鉴权策略

| 服务 | 路由前缀 | 调用方 | 鉴权方式 |
|---|---|---|---|
| `lite_llm_studio` | `/admin/*` | 管理员浏览器 | JWT（同 lite_original 模式）|
| `lite_llm_studio` | `/v1/*` | data_hub / graph_rag 后端 | `Authorization: Bearer <api_key>`（SHA256 存 `api_keys` 表）|
| `lite_data_hub` | `/admin/*` | 管理员浏览器 | JWT |
| `lite_data_hub` | `/v1/*` | graph_rag 后端 | `X-Api-Key: <api_key>`（SHA256 存 `api_keys` 表）|
| `lite_graph_rag` | `/admin/*` | 管理员浏览器 | JWT |
| `lite_graph_rag` | `/v1/*` | 终端用户浏览器 | JWT |

### 6.2 服务间凭据配置

```bash
# lite_data_hub/.env
LLM_STUDIO_BASE_URL=http://localhost:8200
LLM_STUDIO_API_KEY=sk-dh-xxxxxxxx        ← 在 llm_studio_db.api_keys 中预建

# lite_graph_rag/.env
LLM_STUDIO_BASE_URL=http://localhost:8200
LLM_STUDIO_API_KEY=sk-rag-xxxxxxxx       ← 在 llm_studio_db.api_keys 中预建
DATA_HUB_BASE_URL=http://localhost:8100
DATA_HUB_API_KEY=sk-rag-xxxxxxxx         ← 在 data_hub_db.api_keys 中预建
```

---

## 7. 服务间 HTTP Client

### 7.1 `lite_data_hub → lite_llm_studio`

```python
# lite_data_hub/api/src/lite_data_hub/services/clients/llm_studio_client.py
import httpx
from typing import List

class LLMStudioClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0):
        self._base_url = base_url
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._timeout = timeout

    async def embeddings(self, model: str, input: List[str]) -> List[List[float]]:
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as c:
            r = await c.post("/v1/embeddings",
                             json={"model": model, "input": input},
                             headers=self._headers)
            r.raise_for_status()
            return [item["embedding"] for item in r.json()["data"]]
```

### 7.2 `lite_graph_rag → lite_llm_studio`

```python
# lite_graph_rag/api/src/lite_graph_rag/services/clients/llm_studio_client.py
import httpx
from typing import AsyncIterator, List, Any

class LLMStudioClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 60.0):
        self._base_url = base_url
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._timeout = timeout

    async def chat_completions(
        self, model: str, messages: list, stream: bool = False, **kwargs
    ) -> dict | AsyncIterator[str]:
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as c:
            r = await c.post("/v1/chat/completions",
                             json={"model": model, "messages": messages, "stream": stream, **kwargs},
                             headers=self._headers)
            r.raise_for_status()
            if stream:
                return r.aiter_lines()
            return r.json()

    async def embeddings(self, model: str, input: List[str]) -> List[List[float]]:
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as c:
            r = await c.post("/v1/embeddings",
                             json={"model": model, "input": input},
                             headers=self._headers)
            r.raise_for_status()
            return [item["embedding"] for item in r.json()["data"]]

    async def rerank(self, model: str, query: str, documents: List[str], top_n: int) -> List[dict]:
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as c:
            r = await c.post("/v1/rerank",
                             json={"model": model, "query": query,
                                   "documents": documents, "top_n": top_n},
                             headers=self._headers)
            r.raise_for_status()
            return r.json()["results"]
```

### 7.3 `lite_graph_rag → lite_data_hub`

```python
# lite_graph_rag/api/src/lite_graph_rag/services/clients/data_hub_client.py
import httpx
from typing import List, Dict, Any, Optional

class DataHubClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0):
        self._base_url = base_url
        self._headers = {"X-Api-Key": api_key}
        self._timeout = timeout

    async def search(
        self, collection_id: str, query_vector: List[float],
        top_k: int, mode: str = "hybrid", filter: Optional[dict] = None,
    ) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as c:
            r = await c.post(
                f"/v1/collections/{collection_id}/search",
                json={"query_vector": query_vector, "top_k": top_k,
                      "mode": mode, "filter": filter},
                headers=self._headers,
            )
            r.raise_for_status()
            return r.json()["hits"]

    async def get_collection(self, collection_id: str) -> Dict[str, Any]:
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as c:
            r = await c.get(f"/v1/collections/{collection_id}", headers=self._headers)
            r.raise_for_status()
            return r.json()
```

### 7.4 LangChain Adapter（lite_graph_rag 内部）

```python
# lite_graph_rag/api/src/lite_graph_rag/adapters/chat_studio.py
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, AIMessage
from langchain_core.outputs import LLMResult, ChatGeneration

class ChatStudio(BaseChatModel):
    """包装 LLMStudioClient，让 LangGraph 节点零改造继续使用 langchain 接口"""
    _client: LLMStudioClient
    model: str

    async def _agenerate(self, messages: List[BaseMessage], **kwargs) -> LLMResult:
        formatted = [{"role": m.type, "content": m.content} for m in messages]
        result = await self._client.chat_completions(self.model, formatted, **kwargs)
        return LLMResult(generations=[[ChatGeneration(
            message=AIMessage(content=result["choices"][0]["message"]["content"])
        )]])

# lite_graph_rag/api/src/lite_graph_rag/adapters/studio_embeddings.py
from langchain_core.embeddings import Embeddings

class StudioEmbeddings(Embeddings):
    """包装 LLMStudioClient，供 MemoryBuilder 相关性筛选使用"""
    _client: LLMStudioClient
    model: str

    async def aembed_documents(self, documents: List[str]) -> List[List[float]]:
        return await self._client.embeddings(self.model, documents)

    async def aembed_query(self, text: str) -> List[float]:
        result = await self._client.embeddings(self.model, [text])
        return result[0]
```

---

## 8. 关键 API Endpoints

### 8.1 `lite_llm_studio`（:8200）

```
# OpenAI 兼容代理（Bearer API Key 鉴权）
POST /v1/chat/completions       # 聊天补全（stream / non-stream，reasoning_content 透传）
POST /v1/embeddings             # 文本向量化
POST /v1/rerank                 # 文档重排序（Cohere 风格，按 relevance_score 降序）
GET  /v1/models                 # 已启用模型列表

# 管理（JWT 鉴权）
GET/POST/PATCH/DELETE /admin/llm-configs
GET/POST/PATCH/DELETE /admin/embedding-models
GET/POST/PATCH/DELETE /admin/rerank-configs
GET/POST/PATCH/DELETE /admin/prompt-templates
GET/POST/PATCH/DELETE /admin/api-keys
POST /admin/llm-configs/{id}/test   # 连通性测试

# 通用
GET  /health
POST /api/v1/auth/login
```

### 8.2 `lite_data_hub`（:8100）

```
# 摄入（X-Api-Key 鉴权）
POST /v1/ingest/documents               # 上传文件 + 触发摄入 Job
GET  /v1/ingest/jobs/{id}               # 查询 Job 状态（phase、progress、error）
POST /v1/ingest/jobs/{id}/retry         # 断点续跑（从当前 phase 重试）

# 原语（X-Api-Key 鉴权）
POST /v1/primitives/parse               # 单独文件解析
POST /v1/primitives/chunk               # 单独切块
POST /v1/primitives/embed               # 单独向量化（转发 llm_studio）
POST /v1/collections/{id}/upsert        # 向量写入
POST /v1/collections/{id}/search        # 向量检索（semantic / BM25 / hybrid）
POST /v1/collections/{id}/hybrid-search # 混合检索（dense + sparse）

# 资源（X-Api-Key 鉴权）
GET/POST/PATCH/DELETE /v1/collections
GET  /v1/documents
GET  /v1/documents/{id}/chunks

# 管理（JWT 鉴权）
GET/POST/PATCH/DELETE /admin/document-loaders
GET/POST/PATCH/DELETE /admin/chunking-strategies
GET/POST/PATCH/DELETE /admin/vector-databases
GET/POST/PATCH/DELETE /admin/api-keys

GET  /health
POST /api/v1/auth/login
```

### 8.3 `lite_graph_rag`（:8000）

```
# 对话（JWT 鉴权）
POST   /v1/chat/sessions
GET    /v1/chat/sessions
PATCH  /v1/chat/sessions/{id}
DELETE /v1/chat/sessions/{id}
GET    /v1/chat/sessions/{id}/messages
POST   /v1/chat/sessions/{id}/messages
GET    /v1/chat/sessions/{id}/messages/{msg_id}/retrieval-details

# RAG 问答（JWT 鉴权，SSE 流式）
POST /v1/document-qa

# 知识库（JWT 鉴权，Phase C）
GET/POST/PATCH/DELETE /v1/knowledge-bases
POST /v1/knowledge-bases/{id}/collections    # 绑定 data_hub collection

# 评估（JWT 鉴权）
GET/POST/PATCH/DELETE /v1/eval/sets
GET/POST              /v1/eval/sets/{id}/questions
POST /v1/eval/tasks
GET  /v1/eval/tasks/{id}
GET  /v1/eval/runs
GET  /v1/eval/runs/{id}/results

# 管理（JWT 鉴权）
GET/POST/PATCH/DELETE /admin/qa-config-defaults
GET/POST/PATCH/DELETE /admin/prompt-templates

GET  /health
POST /api/v1/auth/login
```

---

## 9. 迁移阶段规划

### Phase 0 — 脚手架确认 ✅ 已完成

- [x] 三服务目录建立（`lite_llm_studio/`、`lite_data_hub/`、`lite_graph_rag/`）
- [x] 各服务 `package.json`（前端）和 `pyproject.toml`（后端）就位
- [ ] 各服务建立 `api/` 和 `web/` 子目录（下一步）

---

### Phase A — `lite_llm_studio` MVP

**目标：** 独立运行，提供 OpenAI 兼容代理接口 + 供应商管理 Admin。

**实施步骤：**

```
A1. 建立 lite_llm_studio/api/ 项目骨架（main.py / core/ / pyproject.toml）
A2. 建立 llm_studio_db，创建 users / llm_config / embedding_models / rerank_config / api_keys 表
A3. 搬迁 LLM 策略工厂：
      lite_original/api/src/services/pipeline/engine/llm/  →  services/providers/llm/
A4. 搬迁 Embedding 策略工厂：
      lite_original/api/src/services/pipeline/engine/embedding/  →  services/providers/embedding/
A5. 搬迁 Rerank 策略工厂：
      lite_original/api/src/services/pipeline/engine/rerank/  →  services/providers/rerank/
A6. 实现 proxy_service.py（选 provider → 转发 → 错误处理）
A7. 实现 /v1/* 代理 controller（chat_completions / embeddings / rerank / models）
A8. 实现 /admin/* 管理 controller（LLM / Embedding / Rerank / ApiKey CRUD）
A9. 实现 API Key 鉴权中间件（Bearer token SHA256 校验）
A10. 建立 Vue 3 Admin UI（供应商列表、模型配置、连通性测试）
A11. 编写测试（proxy 代理转发、Admin CRUD、API Key 鉴权）
```

**import 路径替换规则（A3-A5）：**

| 替换前（lite_original）| 替换后（lite_llm_studio）|
|---|---|
| `from src.services.pipeline.engine.llm.` | `from lite_llm_studio.services.providers.llm.` |
| `from src.services.pipeline.engine.embedding.` | `from lite_llm_studio.services.providers.embedding.` |
| `from src.services.pipeline.engine.rerank.` | `from lite_llm_studio.services.providers.rerank.` |
| `from src.core.logging import setup_logger` | `import logging; logger = logging.getLogger(__name__)` |

**验收标准：**

```bash
cd lite_llm_studio/api && uv sync && uv run uvicorn src.lite_llm_studio.main:app --port 8200
curl -H "Authorization: Bearer sk-dh-xxx" \
     -d '{"model":"qwen-max","messages":[{"role":"user","content":"hi"}]}' \
     http://localhost:8200/v1/chat/completions
# ✅ 代理转发正常返回
curl http://localhost:8200/v1/models
# ✅ 返回已注册模型列表
uv run pytest tests/ -q
# ✅ 全绿
```

---

### Phase B — `lite_data_hub` MVP

**目标：** 独立运行，文档摄入 pipeline（加载→切块→向量化→存储）跑通，embedding 通过调 `lite_llm_studio` 获取，对外提供检索 API。

**前置条件：** Phase A 完成，`lite_llm_studio` 已可用。

**实施步骤：**

```
B1. 建立 lite_data_hub/api/ 项目骨架
B2. 建立 data_hub_db，创建全部表（含 datahub_files / datahub_documents / datahub_chunks / ingestion_jobs）
B3. 搬迁 Loader 策略工厂（14 种）：
      lite_original/.../loaders/  →  services/engine/loaders/
B4. 搬迁 Chunking 策略工厂（4 种）：
      lite_original/.../chunks/   →  services/engine/chunks/
B5. 搬迁 VectorStore / Collection 工厂（Milvus / Chroma / DashVector）：
      lite_original/.../collection/ + vector_store/  →  services/engine/vectorstore/
B6. 实现 llm_studio_client.py（httpx，调用 /v1/embeddings）
B7. 实现 Ingest FSM（ingest_service.py）：
      - PENDING → PARSED（调 Loader）
      - PARSED → CHUNKED（调 Chunker）
      - CHUNKED → EMBEDDED（调 llm_studio_client.embeddings）
      - EMBEDDED → UPSERTED（调 VectorStore）
      - UPSERTED → DONE
B8. 实现 search_service.py（semantic / BM25 / hybrid RRF，embedding 调 llm_studio）
B9. 实现 /v1/ingest/* 和 /v1/primitives/* controller
B10. 实现 /v1/collections/* 资源 controller
B11. 实现 /admin/* 管理 controller
B12. 建立 Vue 3 Admin UI
B13. 编写测试
```

**import 路径替换规则（B3-B5）：**

| 替换前 | 替换后 |
|---|---|
| `from src.services.pipeline.engine.loaders.` | `from lite_data_hub.services.engine.loaders.` |
| `from src.services.pipeline.engine.chunks.` | `from lite_data_hub.services.engine.chunks.` |
| `from src.services.pipeline.engine.collection.` | `from lite_data_hub.services.engine.vectorstore.collection.` |
| `from src.services.pipeline.engine.vector_store.` | `from lite_data_hub.services.engine.vectorstore.store.` |
| `from src.core.logging import setup_logger` | `import logging; logger = logging.getLogger(__name__)` |

**验收标准：**

```bash
cd lite_data_hub/api && uv sync && uv run uvicorn src.lite_data_hub.main:app --port 8100
# 上传一个 PDF，触发摄入
curl -X POST -H "X-Api-Key: sk-rag-xxx" \
     -F "file=@test.pdf" -F "collection_id=xxx" -F "loader_id=pdf_pymupdf" \
     http://localhost:8100/v1/ingest/documents
# ✅ 返回 job_id
# 查询 Job 状态直到 DONE
curl -H "X-Api-Key: sk-rag-xxx" http://localhost:8100/v1/ingest/jobs/{job_id}
# ✅ phase=DONE
# 检索
curl -X POST -H "X-Api-Key: sk-rag-xxx" \
     -d '{"query_vector":[...],"top_k":5}' \
     http://localhost:8100/v1/collections/{id}/search
# ✅ 返回 hits
```

---

### Phase C — `lite_graph_rag` MVP + KnowledgeBase

**目标：** 独立运行，功能对齐 `lite_original`，引入 KnowledgeBase 抽象，LLM/Embedding/Rerank 全部通过 HTTP 调 `lite_llm_studio`，文档检索通过 HTTP 调 `lite_data_hub`。

**前置条件：** Phase A + Phase B 完成。

**实施步骤：**

```
C1. 建立 lite_graph_rag/api/ 项目骨架
C2. 建立 rag_db，创建全部表（含 knowledge_bases；PipelineChunk/GraphNode/GraphEdge 仅建表，不实现业务）
C3. 搬迁并改造 LangGraph 编排：
      - graph/state.py：直接搬迁（无框架依赖）
      - graph/router.py：直接搬迁
      - graph/nodes.py：改造以下节点：
          * retrieve 节点：原 SimilaritySearchService → 改为 retrieval_service.py（见 C5）
          * answer / rewrite_query / classify_intent 节点：LLM 调用改为 ChatStudio adapter
      - graph/graph.py：搬迁，graph 构造时注入 ChatStudio / StudioEmbeddings
C4. 搬迁 memory/ 子系统：
      - formatter.py / summary.py：直接搬迁
      - builder.py：embed_fn 改为 StudioEmbeddings.aembed_documents
C5. 实现 retrieval_service.py（编排全链路）：
      1. StudioEmbeddings.aembed_query(question) → q_vec
      2. 对 KB.collection_ids 中每个 collection 并行调 DataHubClient.search(q_vec)
      3. RRF 合并多路结果（与 lite_original similarity_search_service 逻辑对齐）
      4. 若启用 Rerank：调 LLMStudioClient.rerank()
      5. 返回 context blocks
C6. 实现 ChatStudio / StudioEmbeddings adapter（adapters/）
C7. 实现 KnowledgeBase CRUD（models/knowledge_base.py + services/knowledge_base/ + controller/knowledge_base/）
C8. 搬迁 chat_service.py / chat_qa_service.py（替换内部 LLM/Embedding 调用为 adapter）
C9. 搬迁 evaluation/（eval_judge 替换 LLM 调用为 ChatStudio）
C10. 搬迁 qa_config_resolver.py
C11. 实现全部 controller（chat / qa / knowledge_base / evaluation / admin）
C12. 建立 Vue 3 业务 UI（对话界面、RAG 可视化、评估、KB 管理）
C13. 编写测试，端到端验收
```

**检索编排改造要点：**

```python
# lite_graph_rag/api/src/lite_graph_rag/services/retrieval/retrieval_service.py
async def retrieve(question: str, kb: KnowledgeBase, config: RetrievalConfig) -> List[ContextBlock]:
    # 1. Embed query
    q_vec = await studio_embeddings.aembed_query(question)

    # 2. 对 KB 关联的每个 collection 并行检索
    tasks = [data_hub_client.search(cid, q_vec, config.retrieve_n) for cid in kb.collection_ids]
    results = await asyncio.gather(*tasks)

    # 3. RRF 合并
    merged = rrf_merge(results, rrf_k=60)

    # 4. Rerank（可选）
    if config.enable_rerank:
        merged = await llm_studio_client.rerank(
            config.rerank_model, question, [r.text for r in merged], config.rerank_top_n
        )

    return merged[:config.top_k]
```

**验收标准（对齐 lite_original）：**

```bash
cd lite_graph_rag/api && uv sync && uv run uvicorn src.lite_graph_rag.main:app --port 8000
# ✅ 多轮对话流式响应正常（与 lite_original 表现一致）
# ✅ KnowledgeBase CRUD 正常，绑定 collection 后可发起问答
# ✅ 评估任务（RAGAS Judge）正常运行
# ✅ 记忆管线（去噪/去重/相关性）行为与 lite_original 一致
uv run pytest tests/ -q
# ✅ 全绿
```

---

### Phase D — Advanced RAG 架构预留

> Phase D 仅设计接口和数据库 Schema，不在 Phase C 中实现业务逻辑。表在 Phase C 建表时一并创建，空表等待填充。

#### D1 — Parent-Child Chunking

**设计思路：**
- `lite_data_hub` 负责基础切块（child chunks），写入 `datahub_chunks`
- `lite_graph_rag` 调用 `data_hub.primitives.parse()` 拿原文，本地按父块粒度二次切块
- 父块记录写入 `rag_db.pipeline_chunks`（`level=1`），子块写入（`level=0`），记录 `parent_chunk_id` 关联
- 子块 embed + upsert 到向量库，`metadata` 携带 `pipeline_chunk_id`
- 检索命中子块后，回查 `pipeline_chunks` 取父块内容注入 LLM

**涉及 Model：**

```python
# rag_db.pipeline_chunks
class PipelineChunk(SQLModel, table=True):
    id: int
    kb_id: int
    parent_chunk_id: Optional[int]       # None 表示根节点（父块）
    level: int                           # 0=leaf(child), 1=parent, 2+=摘要层
    text: str
    metadata: dict                       # {"source", "page", ...}
    datahub_chunk_id: Optional[str]      # 关联 data_hub 中的子块 vector_id
```

**新增接口（Phase D1 实现时）：**

```
POST /v1/knowledge-bases/{kb_id}/ingest/parent-child
  Request: {collection_id, child_chunk_size, parent_chunk_size}
  Response: {job_id}
```

---

#### D2 — RAPTOR（递归摘要层级索引）

**设计思路：**
- 叶子块（`pipeline_chunks.level=0`）→ KMeans 聚类 → 对每个 cluster 调 `lite_llm_studio` 生成摘要 → 摘要写为 `level=1` 节点
- 递归直到摘要数量低于阈值，形成树状结构
- 所有层级节点 embed + upsert 到同一 collection，`metadata.level` 区分
- 检索时同时在各层级节点中搜索，按 level 权重混合返回

**新增接口（Phase D2 实现时）：**

```
POST /v1/knowledge-bases/{kb_id}/ingest/raptor
  Request: {collection_id, cluster_size, summary_model_id}
  Response: {job_id}
```

---

#### D3 — Graph RAG（知识图谱增强检索）

**设计思路：**
- 对每个 chunk 调 `lite_llm_studio` 抽取（实体、关系、实体）三元组
- 写入 `rag_db.graph_nodes` 和 `rag_db.graph_edges`
- 检索：向量检索命中 chunk → 取关联 `node_ids` → BFS/DFS 邻居扩展 → 拼接图结构上下文 → rerank

```python
# rag_db.graph_nodes
class GraphNode(SQLModel, table=True):
    id: int
    kb_id: int
    node_type: str          # "entity", "concept", ...
    name: str
    properties: dict        # {"description": "...", "aliases": [...]}

# rag_db.graph_edges
class GraphEdge(SQLModel, table=True):
    id: int
    kb_id: int
    src_node_id: int
    dst_node_id: int
    relation: str           # "属于", "依赖", "对立于", ...
    properties: dict
```

**新增接口（Phase D3 实现时）：**

```
POST /v1/knowledge-bases/{kb_id}/ingest/graph
  Request: {collection_id, extract_model_id}
  Response: {job_id}

GET /v1/knowledge-bases/{kb_id}/graph/nodes
GET /v1/knowledge-bases/{kb_id}/graph/nodes/{id}/neighbors
```

---

## 10. `pyproject.toml` 依赖规划

### `lite_llm_studio/api/pyproject.toml`

```toml
[project]
name = "lite-llm-studio"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "fastapi>=0.110",
    "uvicorn[standard]>=0.29",
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
    "pydantic-settings>=2.0",
    "python-jose[cryptography]>=3.3",
    "passlib[bcrypt]>=1.7",
    "redis>=5.0",
    "loguru>=0.7",
    "httpx>=0.27",
    "langchain-openai>=0.2",      # ChatOpenAIExtended 内部使用
    "langchain-core>=0.3",
    "tiktoken>=0.7",
    "sentence-transformers>=3.0",  # HuggingFace embedding
    "numpy<2.0",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "httpx>=0.27", "ruff>=0.4", "black>=24.0"]
```

### `lite_data_hub/api/pyproject.toml`

```toml
[project]
name = "lite-data-hub"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "fastapi>=0.110",
    "uvicorn[standard]>=0.29",
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
    "pydantic-settings>=2.0",
    "python-jose[cryptography]>=3.3",
    "passlib[bcrypt]>=1.7",
    "redis>=5.0",
    "loguru>=0.7",
    "httpx>=0.27",                  # 调用 lite_llm_studio
    "langchain-community>=0.3",
    "langchain-text-splitters>=0.3",
    "langchain-experimental>=0.3",
    "langchain-milvus>=0.1",
    "langchain-chroma>=0.1",
    "pymilvus>=2.4",
    "chromadb>=0.5",
    "rank-bm25>=0.2",
    "numpy<2.0",
    "pymupdf>=1.23",
    "pymupdf4llm>=0.0.5",
    "python-docx>=1.0",
    "python-pptx>=0.6",
    "openpyxl>=3.1",
    "boto3>=1.34",                  # MinIO / S3
]

[project.optional-dependencies]
torch = ["torch>=2.6.0"]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "httpx>=0.27", "ruff>=0.4", "black>=24.0"]
```

### `lite_graph_rag/api/pyproject.toml`

```toml
[project]
name = "lite-graph-rag"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "fastapi>=0.110",
    "uvicorn[standard]>=0.29",
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
    "pydantic-settings>=2.0",
    "python-jose[cryptography]>=3.3",
    "passlib[bcrypt]>=1.7",
    "redis>=5.0",
    "loguru>=0.7",
    "httpx>=0.27",                  # 调用 lite_llm_studio + lite_data_hub
    "langgraph>=0.4",
    "langchain-openai>=0.2",
    "langchain-core>=0.3",
    "tiktoken>=0.7",
    "numpy<2.0",
]

[project.optional-dependencies]
eval = ["ragas>=0.4.3", "rouge-score>=0.1.2"]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "httpx>=0.27", "ruff>=0.4", "black>=24.0"]
```

---

## 11. 本地开发启动

```bash
# 启动顺序：llm_studio 先，data_hub 次，graph_rag 最后

# 1. lite_llm_studio
cd lite_llm_studio/api
cp .env.example .env          # 填写 DATABASE_URL、JWT_SECRET_KEY
uv sync
uv run uvicorn src.lite_llm_studio.main:app --host 0.0.0.0 --port 8200 --reload

# 2. lite_data_hub
cd lite_data_hub/api
cp .env.example .env          # 填写 DATABASE_URL、LLM_STUDIO_BASE_URL、LLM_STUDIO_API_KEY
uv sync
uv run uvicorn src.lite_data_hub.main:app --host 0.0.0.0 --port 8100 --reload

# 3. lite_graph_rag
cd lite_graph_rag/api
cp .env.example .env          # 填写 DATABASE_URL、LLM_STUDIO_*、DATA_HUB_*
uv sync
uv run uvicorn src.lite_graph_rag.main:app --host 0.0.0.0 --port 8000 --reload

# 前端（各服务独立启动）
cd lite_llm_studio/web && npm install && npm run dev   # :5173
cd lite_data_hub/web   && npm install && npm run dev   # :5174
cd lite_graph_rag/web  && npm install && npm run dev   # :5175
```

---

## 12. 与 `lite_original` 的协同

`lite_original` **不封版，持续迭代**，两条线并行推进：

| 工作流 | 说明 |
|---|---|
| `lite_original` 功能迭代 | Dense+BM25 并行、HyDE、Corrective RAG 等新功能继续在 `lite_original` 落地 |
| 新服务迁移 | 按 Phase A/B/C/D 独立推进，互不阻塞 |
| 功能携带原则 | 新服务进入对应 Phase 时，将 `lite_original` 当时已有的功能一并迁移，不遗留 |

---

## 13. 当前状态与进度

| 服务 | Phase | 后端状态 | 前端状态 | 下一步 |
|---|---|---|---|---|
| `lite_llm_studio` | Phase 0 ✅ → Phase A 🔴 | 🟡 骨架目录已建 | 🔴 未开始 | 建立 `api/` 子目录，搭项目骨架 |
| `lite_data_hub` | Phase 0 ✅ → Phase B 🔴 | 🟡 骨架目录已建 | 🔴 未开始 | 依赖 Phase A 完成后启动 |
| `lite_graph_rag` | Phase 0 ✅ → Phase C 🔴 | 🟡 骨架目录已建 | 🔴 未开始 | 依赖 Phase A + B 完成后启动 |
| `lite_original` | — | ✅ 持续迭代 | ✅ 持续迭代 | 不封版，功能迭代正常推进 |

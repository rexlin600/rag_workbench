# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Structure

This is a **monorepo** with two independent microservices communicating via HTTP. Each service has its own frontend and can be deployed independently.

```
rag_workbench/
├── lite_platform/                    ← 平台服务（port 8081）— LLM/数据中枢 + 能力开放
│   ├── api/
│   │   ├── main.py                   # FastAPI 入口
│   │   ├── core/                     # config, database, cache, logging, auth/
│   │   ├── models/                   # ORM: user, llm_config, embedding_model, rerank_config,
│   │   │                             #       vector_database, document_loader, chunking_strategy,
│   │   │                             #       collection_metadata, prompt_template
│   │   ├── schemas/                  # Pydantic: auth/, capability/, configuration/, resource/
│   │   ├── routers/                  # auth/, capability/, configuration/, pipeline/, resource/
│   │   ├── services/                 # auth_service, capability_services, configuration_services,
│   │   │                             # pipeline_services, resource_services
│   │   └── utils/                    # app_context, logging_ctx, runtime_paths, tokenizer, datahub/
│   ├── web/                          # Vue 3 前端（pages: auth, llm-studio, data-hub, management）
│   ├── sql/                          # init_lite_platform.sql
│   ├── tests/
│   ├── pyproject.toml
│   └── .env.example
│
├── lite_graphrag_app/                ← RAG 应用服务（port 8080）— 对话/检索/评估
│   ├── api/
│   │   ├── main.py                   # FastAPI 入口
│   │   ├── core/                     # config, database, cache, logging, auth/
│   │   ├── models/                   # ORM: chat_session, message, message_retrieval_detail,
│   │   │                             #       qa_config_defaults, user
│   │   ├── schemas/                  # Pydantic: chat/, configuration/, platform/
│   │   ├── routers/                  # auth/, chat/, configuration/
│   │   ├── services/                 # auth_service, chat_services, configuration_services,
│   │   │                             # memory_services, platform/ (HTTP clients)
│   │   ├── graph/                    # LangGraph DAG: state, nodes, router, graph
│   │   ├── memory/                   # 多轮记忆: builder, formatter, summary
│   │   └── utils/
│   ├── web/                          # Vue 3 前端（pages: auth, graph-rag）
│   ├── sql/                          # init_lite_graphrag.sql
│   ├── tests/
│   ├── pyproject.toml
│   └── .env.example
│
├── CLAUDE.md
└── 功能迭代计划.md
```

**服务依赖关系：** `lite_graphrag_app` → `lite_platform`（HTTP 通信，通过 service token）

**服务职责划分：**
- **lite_platform**: 能力开放平台 - LLM/Embedding/Rerank 配置管理、文档加载/切块/向量化、向量存储、检索能力
- **lite_graphrag_app**: RAG 应用 - 对话会话、多轮记忆、LangGraph 编排、评估、QA 配置消费

**服务间通信：**
- `lite_platform` 提供 `POST /api/v1/capability/token` 颁发 service token
- `lite_graphrag_app` 通过 service token 调用 `GET /api/v1/capability/*` 能力端点
- JWT `iss` claim 隔离：各服务签发 token 包含不同的 `iss` 值（`lite_platform` / `lite_graphrag_app`），互不通用

## Project Overview

**RAG Workbench** is a visual Retrieval-Augmented Generation system for building, testing, and managing RAG pipelines. Users can manage documents, chunking strategies, embedding models, LLMs, and perform end-to-end RAG queries with features like multi-turn conversation memory, hybrid retrieval, reranking, and streaming responses.

**Tech Stack:**
- **Backend:** Python 3.10+ / FastAPI / SQLModel (PostgreSQL with asyncpg) / Redis
- **Frontend:** Vue 3 / Vite / TypeScript / Tailwind CSS / Pinia
- **Vector DBs:** Milvus (default), Chroma, DashVector
- **Package Manager:** `uv` (backend) / `npm` (frontend)

## Development Commands

### Quick Start

**Start lite_platform (port 8081):**
```bash
cd lite_platform/api
uv sync                        # Install dependencies (first time)
uv run uvicorn main:app --host 0.0.0.0 --port 8081 --reload --timeout-graceful-shutdown 3

# Frontend
cd lite_platform/web
npm install
npm run dev                    # Default port: 5180
```

**Start lite_graphrag_app (port 8080):**
```bash
cd lite_graphrag_app/api
uv sync                        # Install dependencies (first time)
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload --timeout-graceful-shutdown 3

# Frontend
cd lite_graphrag_app/web
npm install
npm run dev                    # Default port: 5175
```

### URLs
- **lite_platform API**: http://localhost:8081
- **lite_platform API Docs**: http://localhost:8081/docs
- **lite_platform Frontend**: http://localhost:5180
- **lite_graphrag_app API**: http://localhost:8080
- **lite_graphrag_app API Docs**: http://localhost:8080/docs
- **lite_graphrag_app Frontend**: http://localhost:5175

### Build & Test

**Backend tests:**
```bash
cd lite_platform/api  # or lite_graphrag_app/api
uv sync --extra dev
uv run python -m pytest -q

# Backend linting
uv run ruff check .
uv run black .
```

**Frontend build/lint:**
```bash
cd lite_platform/web  # or lite_graphrag_app/web
npm run build
npm run lint
```

### Database Setup

Both services share the same PostgreSQL database but use different schemas:

```bash
# lite_platform uses 'platform' schema
psql -U postgres -d rag_workbench -f lite_platform/sql/init_lite_platform.sql

# lite_graphrag_app uses 'graphrag' schema
psql -U postgres -d rag_workbench -f lite_graphrag_app/sql/init_lite_graphrag.sql
```

### Environment Configuration

**lite_platform/api/.env:**
```bash
# Database
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/rag_workbench

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379

# JWT
JWT_SECRET_KEY=your-secret-key-here
JWT_ISSUER=lite_platform

# Capability Service Token
CAPABILITY_SERVICE_KEY=your-service-key-here
CAPABILITY_TOKEN_EXPIRE_HOURS=24

# Platform Base URL (for capability service)
PLATFORM_BASE_URL=http://localhost:8081
```

**lite_graphrag_app/api/.env:**
```bash
# Database
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/rag_workbench

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379

# JWT
JWT_SECRET_KEY=your-secret-key-here
JWT_ISSUER=lite_graphrag_app

# Capability Service Client
CAPABILITY_CLIENT_ID=lite_graphrag_app
CAPABILITY_CLIENT_SECRET=your-service-key-here

# Platform Base URL (for HTTP calls)
PLATFORM_BASE_URL=http://localhost:8081
```

## Architecture

### lite_platform Architecture

**Models (platform schema):**
- `User` - 用户表（共享）
- `LLMConfig` - LLM 配置
- `EmbeddingModel` - 嵌入模型配置
- `RerankConfig` - 重排序配置
- `PromptTemplate` - 提示词模板
- `DocumentLoader` - 文档加载器配置
- `ChunkingStrategy` - 切块策略配置
- `VectorDatabase` - 向量数据库配置
- `CollectionMetadata` - 集合元数据

**Core Services:**
- `capability_services` - HTTP 能力端点（LLM/Embedding/Rerank/Search 调用）
- `configuration_services` - 配置 CRUD 服务
- `pipeline_services` - 数据处理管道（加载/切块/嵌入/存储）
- `resource_services` - 资源管理服务

**API Routes:**
- `/api/v1/auth/*` - 认证端点
- `/api/v1/capability/*` - 能力开放端点（service token 保护）
- `/api/v1/configuration/*` - 配置管理
- `/api/v1/pipeline/*` - 数据处理管道
- `/api/v1/resource/*` - 资源管理

### lite_graphrag_app Architecture

**Models (graphrag schema):**
- `User` - 用户表（引用 platform.users）
- `ChatSession` - 对话会话
- `Message` - 对话消息
- `MessageRetrievalDetail` - 检索详情
- `QAConfigDefaults` - QA 默认配置（仅存储配置 ID）

**Core Services:**
- `platform/*_service.py` - HTTP 客户端，调用 lite_platform 能力端点
- `chat_services` - 对话管理
- `memory_services` - 多轮记忆（构建/格式化/摘要）
- `configuration_services` - QA 配置管理

**API Routes:**
- `/api/v1/auth/*` - 认证端点
- `/api/v1/chat/*` - 对话管理
- `/api/v1/configuration/*` - 配置管理

## Service-to-Service Communication

### Capability Service Token

**Token Issuance (lite_platform):**
```http
POST /api/v1/capability/token
{
  "client_id": "lite_graphrag_app",
  "client_secret": "your-service-key"
}
```

Response:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "expires_in": 86400
}
```

**Token Usage (lite_graphrag_app):**
```python
from services.platform.capability_auth import service_token_manager

token = await service_token_manager.get_token()
headers = {"Authorization": f"Bearer {token}"}
response = await httpx.get(f"{PLATFORM_BASE_URL}/api/v1/capability/llm-configs/{id}", headers=headers)
```

### Capability Endpoints

**LLM Config:**
- `GET /api/v1/capability/llm-configs/{id}` - 获取 LLM 配置详情
- `POST /api/v1/capability/llm-invoke` - LLM 调用（流式/非流式）

**Embedding:**
- `POST /api/v1/capability/embed` - 文本嵌入

**Rerank:**
- `POST /api/v1/capability/rerank` - 重排序

**Search:**
- `POST /api/v1/capability/similarity-search` - 向量检索

**Prompt Template:**
- `GET /api/v1/capability/prompt-templates/{id}` - 获取提示词模板

## Authentication

### JWT Issuer Isolation

Each service issues tokens with a different `iss` claim:
- `lite_platform`: `iss=lite_platform`
- `lite_graphrag_app`: `iss=lite_graphrag_app`

**Middleware Validation:**
```python
payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
if payload.get("iss") != JWT_ISSUER:
    raise HTTPException(status_code=401, detail="Invalid token issuer")
```

### Shared User Table

Both services authenticate against the same `platform.users` table:
- Same email/password works on both frontends
- Tokens are NOT interchangeable due to `iss` claim isolation
- User-specific data (sessions/messages) stored in respective service schemas

## Multi-turn Conversation & Memory System

Fully implemented in `lite_graphrag_app`. Architecture:

**Database Models:**
- `ChatSession` (id, user_id, title, summary, metadata_json, deleted_flag)
- `Message` (id, session_id, role, content, thought_content, rating, total_tokens, retrieval_refs, statistics_data)
- `MessageRetrievalDetail` (id, message_id, doc_id, title, raw_content, score)

**Services:**
- `services/chat/chat_service.py`: Session CRUD, cursor-based message pagination
- `services/memory/memory_builder_service.py`: Memory pipeline (denoise → dedup → relevance)
- `services/memory/memory_summary_service.py`: Incremental session summarization
- `services/chat/qa_service.py`: Core RAG orchestration via LangGraph

**Memory Pipeline:**
1. **Denoising** - 4-rule filter to remove low-value turns
2. **Deduplication** - Q+A joint similarity ≥ 0.85 threshold
3. **Relevance Selection** - Embedding-based semantic scoring, top-N selection
4. **Token Budgeting** - Dynamic truncation based on model context window

## LangGraph RAG Orchestration

`lite_graphrag_app/api/graph/` contains LangGraph DAG:
- `state.py` — `RAGState` TypedDict
- `nodes.py` — Node functions (resolve_config, classify_intent, build_memory, rewrite_query, retrieve)
- `router.py` — Intent routing logic
- `graph.py` — StateGraph builder

**DAG:** `resolve_config → classify_intent → [early_return | build_memory → rewrite_query → retrieve → END]`

## Provider Support

### LLM Providers
Unified via `langchain-openai.ChatOpenAI`:
| Provider | Key | Base URL |
|---|---|---|
| OpenAI | `openai` | `https://api.openai.com/v1` |
| DeepSeek | `deepseek` | `https://api.deepseek.com` |
| Alibaba (Qwen) | `alibaba` | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| ZhipuAI | `zhipuai` | `https://open.bigmodel.cn/api/paas/v4` |
| ByteDance (Doubao) | `bytedance` | `https://ark.cn-beijing.volces.com/api/v3` |

### Vector Databases
- Milvus (default), Chroma, DashVector

### Document Loaders
14+ formats: PDF, DOCX, PPTX, Excel, CSV, JSON, JSONL, Markdown, XML, TOML, RTF, Text

### Chunking Strategies
- `simple` (fixed size + overlap)
- `layered` (hierarchical)
- `semantic` (similarity-based)
- `no_chunk`

## Development Conventions

### Backend
- **ORM:** SQLModel for all database models
- **Schemas:** Pydantic v2 for request/response validation
- **Async/Await:** Mandatory for all DB and I/O operations
- **Logging:** Standard `logging` module with request_id tracing
- **Soft Delete:** All models use `deleted_flag`

### Frontend
- **Vue 3 Composition API:** Use `<script setup lang="ts">`
- **Styling:** Tailwind CSS utility classes
- **State:** Pinia for shared state
- **HTTP:** Axios with interceptors

## Key Integration Points

### HTTP Client Pattern

`lite_graphrag_app/api/services/platform/` contains HTTP clients:
- `capability_auth.py` - Service token manager with auto-refresh
- `config_service.py` - LLM/Rerank/PromptTemplate config fetcher with TTL cache
- `llm_service.py` - LLM invocation client
- `search_service.py` - Search client

### Factory Pattern

All pluggable components use factory pattern:
- `factory/base.py` - Interface
- `factory/factory.py` - Registration
- `strategies/` - Concrete implementations

## Testing

- Tests in `*/api/tests/` using pytest
- Run: `cd */api && uv sync --extra dev && uv run python -m pytest -q`

## Important Notes

- **Port Conflicts:** Ensure ports 8080/8081/5175/5180 are available
- **Shared Infrastructure:** PostgreSQL and Redis must be running
- **Service Startup Order:** Start `lite_platform` first (capability provider)
- **Token Management:** Service tokens have 24h TTL with 5-min-early refresh
- **Schema Isolation:** `platform` vs `graphrag` schemas in the same database

## PR Review Workflow

修复 PR review 反馈后，按以下步骤标记问题已解决：

1. **提交代码** - 每次修复后立即 commit + push
2. **回复 thread** - 在每个被修复的 thread 下添加回复
3. **尝试 resolve thread** - 将 thread 标记为已解决

## Language Convention

**所有面向用户的输出以简体中文为第一语言，英文为第二语言；技术词汇（API、endpoint、token 等）可保留英文原文。**

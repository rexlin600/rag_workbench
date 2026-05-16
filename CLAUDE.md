# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**RAG Workbench** is a visual Retrieval-Augmented Generation system for building, testing, and managing RAG pipelines. Users can manage documents, chunking strategies, embedding models, LLMs, and perform end-to-end RAG queries with features like multi-turn conversation memory, hybrid retrieval, reranking, and streaming responses.

**Tech Stack:**
- **Backend:** Python 3.10+ / FastAPI / SQLModel (PostgreSQL with asyncpg) / Redis
- **Frontend:** Vue 3 / Vite / TypeScript / Tailwind CSS / Pinia
- **Vector DBs:** Milvus (default), Chroma, DashVector
- **Package Manager:** `uv` (backend) / `npm` (frontend)

## Development Commands

### Quick Start
```bash
# Start all services (recommended)
./scripts/start/start.sh      # Unix/macOS
scripts\start\start.bat       # Windows

# Manual backend start
cd api
uv sync                        # Install dependencies (first time)
uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload --timeout-graceful-shutdown 3

# Manual frontend start
cd web
npm install
npm run dev
```

### URLs
- API: http://localhost:8080
- API Docs: http://localhost:8080/docs
- Frontend: http://localhost:9999

### Build & Test
```bash
# Backend tests
cd api
uv sync --extra dev            # Install dev dependencies
uv run python -m pytest -q    # Run all tests

# Backend linting
cd api
uv run ruff check src/
uv run black src/

# Frontend build/lint
cd web
npm run build
npm run lint
```

### Setup & Maintenance
```bash
# Install PyTorch (CUDA on Windows/Linux, MPS on Apple Silicon)
scripts/setup/install.bat      # Windows
scripts/setup/install.sh       # Unix/macOS

# Stop services
scripts/stop/stop.bat          # Windows
scripts/stop/stop.sh           # Unix/macOS

# Verify environment
scripts/check/check.bat        # Windows
scripts/check/check.sh         # Unix/macOS

# Database backup
scripts/backup/backup_db.bat
scripts/backup/backup_db.sh
```

## Architecture

### Backend Structure
```
api/src/
├── main.py                      # FastAPI app, CORS, middleware, CustomJSONResponse
├── core/
│   ├── config.py                # Env vars, DB/Redis/JWT config, CORS origins
│   ├── database.py              # SQLModel + asyncpg setup, get_session()
│   ├── auth_middleware.py       # JWT + Redis token validation, RBAC
│   ├── cache.py                 # Redis connection management
│   ├── security.py              # JWT encode/decode (HS256)
│   ├── init_data.py             # Database initialization on startup
│   ├── logging.py               # Loguru configuration
│   └── runtime_paths.py        # OS-specific runtime directory resolution
├── models/                      # SQLModel ORM models
│   ├── user.py                  # User (id, account, password_hash, role)
│   ├── chat_session.py          # Chat session (multi-turn)
│   ├── message.py               # Message (role, content, token counts)
│   ├── message_retrieval_detail.py  # Retrieval references per message
│   ├── collection_metadata.py
│   ├── chunking_strategy.py
│   ├── document_loader.py
│   ├── embedding_model.py
│   ├── llm_config.py
│   ├── prompt_template.py
│   ├── rerank_config.py
│   ├── vector_database.py
│   └── qa_config_defaults.py
├── schemas/                     # Pydantic v2 request/response schemas
│   ├── auth.py
│   ├── common/
│   ├── config/
│   │   ├── qa_config_sections.py  # MemoryConfig, RetrievalConfig, RerankConfig, AnswerConfig
│   │   └── ...
│   ├── document/
│   │   ├── document_qa.py
│   │   └── ...
│   └── workflow/
│       └── chat.py              # ChatSessionInfo, MessageInfo, MessageListResponse
├── controller/                  # FastAPI route handlers
│   ├── auth_api.py              # /api/v1/auth/*
│   ├── config/                  # Configuration management endpoints
│   ├── resource/                # Resource management endpoints
│   └── workflow/
│       ├── chat_api.py          # /api/v1/chat/* (session + message CRUD)
│       ├── document_qa_api.py   # /api/v1/document-qa (RAG query + streaming)
│       └── ...
├── services/
│   ├── base_service.py          # BaseService + SoftDeleteMixin
│   ├── auth_service.py
│   ├── config/
│   │   ├── qa_config_resolver.py  # Merges QA defaults with per-request overrides
│   │   └── ...
│   ├── resource/
│   └── workflow/
│       ├── chat_service.py      # Session + message management
│       ├── document_qa_service.py  # Core RAG orchestration
│       ├── similarity_search_service.py  # Semantic / BM25 / hybrid (RRF)
│       ├── memory/              # Multi-turn memory subsystem
│       │   ├── builder.py       # Builds context from chat history + summary
│       │   ├── formatter.py     # Formats memory text for LLM injection
│       │   └── summary.py       # Incremental session summarization via LLM
│       ├── loaders/             # Document loading (factory pattern)
│       ├── chunks/              # Chunking strategies (factory pattern)
│       ├── embedding/           # Embedding strategies (factory pattern)
│       ├── collection/          # Vector DB collection strategies (factory pattern)
│       ├── store/               # Vector store strategies (factory pattern)
│       ├── llm/                 # LLM strategies (factory pattern)
│       └── rerank/              # Rerank strategies (factory pattern)
└── utils/
```

**Key Patterns:**
- **Factory Pattern:** All pluggable components use `factory/base.py` (interface) + `factory/factory.py` (registration) with lazy init and instance caching.
- **BaseService + SoftDeleteMixin:** All services extend `base_service.py`. All models have a `deleted_flag` field for soft delete.
- **Controller-Service:** Controllers handle HTTP concerns; services contain business logic.
- **Async/Await:** Mandatory for all DB and I/O operations.

### Frontend Structure
```
web/src/
├── pages/
│   ├── workflow/
│   │   ├── DocumentRetrieval.vue   # Main Q&A chat interface (3000+ lines)
│   │   └── ...                     # Load, Chunk, Embed, VectorStore, etc.
│   ├── resource/                   # Data management pages
│   └── config/                     # System configuration pages
├── components/
│   ├── layouts/                    # MainLayout, MenuItem, MenuSection
│   ├── ui/                         # Toast, Dialog, JsonEditor, ParameterForm
│   └── workflow/                   # DocumentRetrievalStreamItem, AnswerRenderer, etc.
├── composables/
│   └── useDocumentQAConversation.ts  # Core streaming + session persistence logic
├── stores/
│   └── qaSessionStore.ts           # Pinia session state
├── services/
│   ├── axios.ts                    # HTTP client (auto token inject, 401 redirect)
│   ├── chatApi.ts                  # Session + message CRUD API
│   ├── documentQAApi.ts            # SSE streaming via eventsource-parser
│   └── ...
└── router/                         # Vue Router (19 routes)
```

**Route Pattern:** `/function/*` (workflow), `/resource/*` (management), `/config/*` (settings)

**Streaming:** `documentQAApi.ts` uses an async generator with `eventsource-parser` to handle SSE. Chunk types: `search_result`, `reasoning_chunk`, `answer_chunk`, `done`, `error`.

## Authentication

- **Middleware:** `core/auth_middleware.py` validates JWT tokens via Redis blacklist.
- **Roles:** `admin` (all endpoints), `user` (restricted to `ROLE_USER_API_WHITELIST`).
- **Exempt Paths:** `/health`, `/docs`, `/openapi.json`, `/api/v1/auth/*`.
- **Token Refresh:** Auto-refresh issued when token is nearing expiration (`x-access-token` response header).
- **Required Env Vars:** `JWT_SECRET_KEY` (startup fails if missing), `REDIS_HOST`, `REDIS_PORT`.

## Multi-turn Conversation & Memory System

Fully implemented. Architecture:

**Database Models:**
- `ChatSession` (id, user_id, title, summary, metadata_json, deleted_flag)
- `Message` (id, session_id, role, content, thought_content, rating, total_tokens, retrieval_refs, statistics_data)
- `MessageRetrievalDetail` (id, message_id, doc_id, title, raw_content, score)

**Services:**
- `chat_service.py`: Session CRUD, cursor-based message pagination (`before_id`), atomic message pair insertion, auto-title generation.
- `memory/builder.py`: Loads session summary + recent N turns, counts tokens, builds context string.
- `memory/formatter.py`: Formats summary + turns into structured text for LLM prompt injection.
- `memory/summary.py`: Calls LLM to generate incremental summary from old summary + new turns.

**API Endpoints (`/api/v1/chat`):**
- `POST /sessions` — create session
- `GET /sessions` — list sessions (paginated)
- `PATCH /sessions/{id}` — update title/summary
- `DELETE /sessions/{id}` — soft delete (cascades to messages)
- `GET /sessions/{id}/messages` — cursor-based message history
- `POST /sessions/{id}/messages` — append user+assistant message pair
- `GET /sessions/{id}/messages/{msg_id}/retrieval-details` — retrieval references

**Config:** `MemoryConfig` in `schemas/config/qa_config_sections.py` controls `enabled` and `recent_turns`.

## Provider Support

### LLM Providers (`services/workflow/llm/`)
| Provider | Key |
|---|---|
| OpenAI | `openai` |
| DeepSeek | `deepseek` |
| Alibaba (Qwen) | `alibaba` |
| ZhipuAI | `zhipuai` |
| ByteDance (Doubao) | `bytedance` |

### Embedding Providers (`services/workflow/embedding/`)
- HuggingFace (local BGE models), Alibaba Cloud, ZhipuAI

### Rerank Providers (`services/workflow/rerank/`)
- Alibaba, ZhipuAI, Local (HuggingFace)

### Vector Databases (`services/workflow/collection/`)
- Milvus (default), Chroma, DashVector

### Document Loaders (`services/workflow/loaders/`)
- 14+ formats: PDF, DOCX, PPTX, Excel, CSV, JSON, JSONL, Markdown, XML, TOML, RTF, Text, and PyMuPDF4LLM for enhanced PDF.

### Chunking Strategies (`services/workflow/chunks/`)
- `simple` (fixed size + overlap), `layered` (hierarchical), `semantic` (similarity-based), `no_chunk`

## Hybrid Retrieval

`similarity_search_service.py` supports three retrieval modes configured via `RetrievalConfig`:
- **semantic**: Dense vector similarity
- **bm25**: Sparse keyword-based
- **hybrid**: BM25 + semantic with RRF (Reciprocal Rank Fusion) score merging

## QA Configuration

`QAConfigResolver` (`services/config/qa_config_resolver.py`) merges stored defaults with per-request overrides at runtime. Config sections:
- `MemoryConfig`: `enabled`, `recent_turns`
- `RetrievalConfig`: `top_k`, `method` (semantic/bm25/hybrid)
- `RerankConfig`: `enabled`, `provider`, `model_name`
- `AnswerConfig`: LLM config, summary settings

## Development Conventions

### Backend
- **ORM:** SQLModel for all database models
- **Schemas:** Pydantic v2 for request/response validation
- **Async/Await:** Mandatory for all DB and I/O operations
- **Float Precision:** `CustomJSONResponse` in `api/src/main.py:43` handles NaN/Infinity serialization
- **Logging:** `loguru` logger; runtime log dir set by `RAGWB_LOG_DIR`
- **Soft Delete:** All models use `deleted_flag`; never hard delete unless explicitly required

### Frontend
- **Vue 3 Composition API:** Use `<script setup lang="ts">`
- **Styling:** Tailwind CSS utility classes
- **State:** Pinia for shared state
- **Editor:** CodeMirror for JSON/config editing
- **HTTP:** Axios with interceptors in `services/axios.ts`

### Environment
- Backend config from `api/.env` (copy from `api/.env.example`)
- Runtime data externalized via env vars: `RAGWB_DATA_DIR`, `RAGWB_CACHE_DIR`, `RAGWB_LOG_DIR`
- Never commit secrets or API keys

## Key Integration Points

### Adding a New Strategy (Factory Pattern)
1. Create strategy class in `services/workflow/{type}/strategies/new_strategy.py`
2. Inherit from base class in `factory/base.py`
3. Register in `factory/factory.py`
4. Add API schema in `schemas/document/{type}.py` or `schemas/config/{type}.py`

### Database Models
- Models in `api/src/models/` use SQLModel (SQLAlchemy + Pydantic)
- Extend `SoftDeleteMixin` from `services/base_service.py` for soft delete support
- Connection via `get_session()` dependency in `core/database.py`

### Vector Database Integration
- Milvus: Default; deploy via `deploy/milvus/docker-compose.yml`
- Chroma: Alternative; deploy via `deploy/chroma/docker-compose.yml`
- Factory pattern in `services/workflow/collection/strategies/`

## Testing

- Tests in `api/tests/` using pytest, following `test_*.py` naming
- Run: `cd api && uv sync --extra dev && uv run python -m pytest -q`
- Auth bypass fixtures available in `conftest.py` for controller tests

## Current Focus

**This week (2026-05-16):**
- [HIGH] Phase 1 wrap-up: expand query rewrite triggers (pronoun follow-ups, ellipsis follow-ups, multi-turn context awareness) + expose `original_query / retrieval_query / rewrite_applied` debug fields in API stats
- [MED] Phase 2 kick-off: memory denoising (low-value message filter) + memory deduplication (`SequenceMatcher > 0.85`) + query expansion MVP (fast LLM, RRF fusion) + context deduplication before LLM injection (MD5 + simhash)
- [LOW] Phase 1.5 wrap-up: `eval_runner.py` `--persist` end-to-end integration + frontend `/function/eval-history` trend chart and radar comparison

**Phase 1 (in progress — wrapping up):**
- Expand query rewrite triggers (multi-turn context awareness) — `document_qa_service.py`
- Expose query rewrite debug fields to the API — `DocumentQAStats` schema

**Phase 1.5 (wrapping up this week):**
- `EvaluationRun` + `EvaluationResult` DB models — done
- `/api/v1/evaluations/*` REST API — done
- `eval_runner.py` `--persist` flag — in progress
- Frontend `/function/eval-history` page: trend line chart + batch list + radar chart comparison — in progress

**Phase 2 (starting this week):**
- Memory denoising: filter low-value turns in `memory/builder.py`
- Memory deduplication: `SequenceMatcher`-based Q/A dedup
- Query expansion MVP: fast LLM generates 2-3 variants, results merged via RRF
- Context deduplication before LLM injection: MD5 + simhash

**Phase 6 (low priority, after Phase 5):**
- System observability dashboard (query volume, latency, token usage aggregation)
- Provider connectivity health check UI ("Test Connection" button)
- Admin user management page (admin role only)
- Token cost transparency

**Completed:**
- Multi-turn conversation system (session management, memory injection, incremental summarization)
- BM25 + RRF hybrid retrieval (commit 3c60b8c)
- Lightweight evaluation baseline (`eval_runner.py` + 20-item sample set)
- Full backend unit test suite
- Evaluation persistence: `EvaluationRun` + `EvaluationResult` models + `/api/v1/evaluations/*` API

## Language Convention

**所有面向用户的输出（回复、MR/PR 描述、代码审查、文档等）以简体中文为第一语言，英文为第二语言；技术词汇（API、endpoint、token 等）可保留英文原文。**

(All user-facing output uses Simplified Chinese as primary language, English as secondary. Technical terms may remain in English.)

## Important Notes

- **PyTorch Version:** Project uses PyTorch 2.6.0. Platform-specific (CPU vs CUDA). Install via `scripts/setup/install.sh`
- **NumPy Constraint:** Must be `<2.0` for PyTorch compatibility (see `pyproject.toml`)
- **Redis Required:** Auth middleware requires Redis for token validation. Startup will fail without a reachable Redis instance.
- **Redis Client/Server Compatibility:** The backend currently runs with `redis-py 7.4.0`, but deployed Redis servers may be older. Do not assume a newer client implies support for every newer command form.
- **Redis Hash Writes:** Keep hash updates compatible with older Redis by preferring repeated single-field `HSET key field value` calls inside loops/pipelines. Avoid relying on multi-field `HSET` expansion from `mapping=` unless the target Redis server version is explicitly verified.
- **JWT_SECRET_KEY Required:** Must be set in `api/.env`; the application will not start without it.
- **CORS:** Configured for localhost development (`api/src/core/config.py`)
- **Health Check:** `GET /api/health` endpoint checks database connectivity

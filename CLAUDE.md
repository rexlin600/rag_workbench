# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Structure

This is a **uv workspace monorepo** with two independent services. `lite_original/` is the read-only reference baseline.

```
rag_workbench/
├── lite_platform/                    ← 平台服务（port 8081）— LLM/数据中枢 + 认证
│   ├── src/lite_platform/
│   │   ├── main.py                   # FastAPI 入口
│   │   ├── core/                     # config, database, cache, logging, auth/
│   │   ├── models/                   # ORM: user, llm_config, embedding_model, rerank_config,
│   │   │                             #       vector_database, document_loader, chunking_strategy,
│   │   │                             #       collection_metadata, datahub_document, datahub_chunk, ingestion_job
│   │   ├── schemas/                  # Pydantic: auth/, common/, llm/{dto,req,resp}/, datahub/
│   │   ├── routers/                  # auth.py, llm/__init__.py, data/__init__.py
│   │   ├── services/                 # auth_service, llm_config_service, embedding_model_service,
│   │   │                             # rerank_config_service, llm/, embedding/, rerank/, datahub/
│   │   ├── utils/                    # app_context, logging_ctx, runtime_paths, tokenizer_utils, datahub/
│   │   └── init_data.py
│   ├── web/                          # Vue 3 前端（pages: auth, llm-studio, data-hub）
│   ├── sql/                          # init_lite_model.sql, init_lite_knowledge.sql, migrate.sql
│   ├── tests/
│   ├── pyproject.toml
│   └── .env.example
│
├── lite_graphrag_app/                ← RAG 应用服务（port 8080）— 对话/检索/评估
│   ├── src/lite_graphrag_app/
│   │   ├── main.py                   # FastAPI 入口
│   │   ├── core/                     # config, database, cache, logging, auth/
│   │   ├── models/                   # ORM: knowledge_base, chat_session, message,
│   │   │                             #       message_retrieval_detail, prompt_template, qa_config_defaults
│   │   ├── schemas/                  # Pydantic: chat/, configuration/
│   │   ├── routers/                  # chat/, configuration/
│   │   ├── services/                 # platform_client.py（HTTP占位）, qa_service, chat_service,
│   │   │                             # chat_task_manager, eval/
│   │   ├── graph/                    # LangGraph DAG: state, nodes, router, graph
│   │   ├── config/                   # QA 配置解析 + 缓存
│   │   ├── memory/                   # 多轮记忆: builder, formatter, summary
│   │   ├── retrieval/                # 多集合检索 + RRF + Rerank
│   │   ├── knowledge_base/           # 知识库 CRUD
│   │   └── utils/
│   ├── web/                          # Vue 3 前端（pages: auth, graph-rag）
│   ├── sql/                          # init_lite_core.sql（RAG schema）
│   ├── tests/
│   ├── pyproject.toml                # 依赖 lite-platform（workspace Python import）
│   └── .env.example
│
├── lite_original/                    ← 只读参考基线（不修改）
│   ├── api/
│   ├── web/
│   └── scripts/
│
├── docs/roadmap/
├── pyproject.toml                    # workspace members: [lite_platform, lite_graphrag_app]
└── CLAUDE.md
```

**服务依赖关系（当前阶段）：** `lite_graphrag_app` → `lite_platform`（Python workspace import）。
**未来 HTTP 化路径：** `lite_graphrag_app/src/lite_graphrag_app/services/platform_client.py` 是占位 HTTP Client，未来将替换所有 Python 直接 import，改为调用 lite_platform 的 REST API。

**Python import 前缀映射（历史参考）：**
| 旧包名（已删除） | 新包名 | Python import 前缀 |
|---|---|---|
| `lite_llm` / `lite_model_layer` | `lite_platform` | `lite_platform.services.llm.*`, `lite_platform.services.embedding.*`, `lite_platform.services.rerank.*` |
| `lite_datahub` / `lite_knowledge_layer` | `lite_platform` | `lite_platform.services.datahub.*` |
| `lite_graph_rag_app` | `lite_graphrag_app` | `lite_graphrag_app.*` |
| `app` | 拆分至两服务 | `lite_platform.*` / `lite_graphrag_app.*` |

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
./lite_original/scripts/start/start.sh      # Unix/macOS
lite_original\scripts\start\start.bat       # Windows

# Manual backend start
cd lite_original/api
uv sync                        # Install dependencies (first time)
uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload --timeout-graceful-shutdown 3

# Manual frontend start
cd lite_original/web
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
cd lite_original/api
uv sync --extra dev            # Install dev dependencies
uv run python -m pytest -q    # Run all tests

# Backend linting
cd lite_original/api
uv run ruff check src/
uv run black src/

# Frontend build/lint
cd lite_original/web
npm run build
npm run lint
```

### Setup & Maintenance
```bash
# Install PyTorch (CUDA on Windows/Linux, MPS on Apple Silicon)
lite_original/scripts/setup/install.bat      # Windows
lite_original/scripts/setup/install.sh       # Unix/macOS

# Stop services
lite_original/scripts/stop/stop.bat          # Windows
lite_original/scripts/stop/stop.sh           # Unix/macOS

# Verify environment
lite_original/scripts/check/check.bat        # Windows
lite_original/scripts/check/check.sh         # Unix/macOS

# Database backup
lite_original/scripts/backup/backup_db.bat
lite_original/scripts/backup/backup_db.sh
```

## Architecture

### Backend Structure
```
lite_original/api/src/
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
lite_original/web/src/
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
- `memory/builder.py`: Loads session summary + recent N turns; runs denoising → deduplication → relevance-weighted selection pipeline; counts tokens; builds context string.
- `memory/formatter.py`: Formats summary + turns into structured text for LLM prompt injection.
- `memory/summary.py`: Calls LLM to generate incremental summary from old summary + new turns.

**Memory pipeline in `builder.py`:**
1. **Denoising** (`_is_low_value_turn`): 4-rule filter — exact low-value wordlist, pattern match, double-short+no-substance, combined-short+no-substance. Rules 3 & 4 use **total word-char count** (`len(re.findall(r'[^\s\W]', combined)) < 4`) instead of requiring 4+ consecutive chars, so short but meaningful Chinese turns like "退款吗？"/"支持" (5 word chars) are preserved.
2. **Deduplication** (`_turn_similarity`): Q weight 0.7 + A weight 0.3 via SequenceMatcher; remove turns with joint similarity ≥ `dedup_threshold`.
3. **Relevance selection**: Batch-encode current question + all candidate turns via the session's embedding model (`SimilaritySearchService.create_embed_fn()`); score using numpy matrix cosine similarity (Q-only text for historical turns, no A appended); fall back to `SequenceMatcher.quick_ratio()` if embed_fn unavailable or fails; skip entirely when `candidates ≤ recent_turns AND relevance_min_score == 0`. Discard turns below `relevance_min_score` (default 0.3); take top-N from remainder; `rel_score` written to `recent_turns_brief` for observability; re-sort chronologically before injection.

**API Endpoints (`/api/v1/chat`):**
- `POST /sessions` — create session
- `GET /sessions` — list sessions (paginated)
- `PATCH /sessions/{id}` — update title/summary
- `DELETE /sessions/{id}` — soft delete (cascades to messages)
- `GET /sessions/{id}/messages` — cursor-based message history
- `POST /sessions/{id}/messages` — append user+assistant message pair
- `GET /sessions/{id}/messages/{msg_id}/retrieval-details` — retrieval references

**Config:** `MemoryConfig` in `schemas/config/qa_config_sections.py`:
- `enabled`, `recent_turns`: basic toggle and window size
- `denoise_enabled`: enable/disable denoising filter
- `dedup_threshold` (default 0.85): Q+A joint similarity threshold for deduplication
- `relevance_min_score` (default 0.3): minimum relevance score vs current question; embedding cosine similarity when embed_fn available (recommend 0.2–0.5), `quick_ratio()` as fallback (recommend 0.1–0.2); turns below this are discarded before top-N selection

## Provider Support

### LLM Providers (`services/workflow/llm/`)
Unified via `langchain-openai.ChatOpenAI` — all providers use OpenAI-compatible API, differentiated by `base_url`:
| Provider | Key | Default Base URL |
|---|---|---|
| OpenAI | `openai` | `https://api.openai.com/v1` |
| DeepSeek | `deepseek` | `https://api.deepseek.com` |
| Alibaba (Qwen) | `alibaba` | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| ZhipuAI | `zhipuai` | `https://open.bigmodel.cn/api/paas/v4` |
| ByteDance (Doubao) | `bytedance` | `https://ark.cn-beijing.volces.com/api/v3` |

Implementation: `OpenAICompatibleLLMStrategy` in `services/workflow/llm/strategies/openai_compatible_llm.py`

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
- `MemoryConfig`: `enabled`, `recent_turns`, `denoise_enabled`, `dedup_threshold`, `relevance_min_score`
- `RetrievalConfig`: `top_k`, `retrieve_n`, `similarity_threshold`, `enable_rerank`, `enable_bm25`
- `FastLLMConfig`: fast LLM for query rewrite and summarization, with per-category `PromptTemplate` binding
- `AnswerConfig`: answer LLM config, prompt template

## Development Conventions

### Backend
- **ORM:** SQLModel for all database models
- **Schemas:** Pydantic v2 for request/response validation
- **Async/Await:** Mandatory for all DB and I/O operations
- **Float Precision:** `CustomJSONResponse` in `api/src/main.py` handles NaN/Infinity serialization
- **Logging:** Standard `logging` module configured in `core/logging.py`. Every request gets a unique `request_id` (8-char hex) set by `_request_id_middleware` in `main.py` via `ContextVar`; `_RequestIdFilter` automatically injects it into every log line. Log format: `%(asctime)s [%(request_id)s] %(name)s %(levelname)s %(message)s`. Set `LOG_LEVEL=DEBUG` env var for verbose output.
- **Soft Delete:** All models use `deleted_flag`; never hard delete unless explicitly required

### Frontend
- **Vue 3 Composition API:** Use `<script setup lang="ts">`
- **Styling:** Tailwind CSS utility classes
- **State:** Pinia for shared state
- **Editor:** CodeMirror for JSON/config editing
- **HTTP:** Axios with interceptors in `services/axios.ts`

### Environment
- Backend config from `lite_original/api/.env` (copy from `lite_original/api/.env.example`)
- Runtime data externalized via env vars: `RAGWB_DATA_DIR`, `RAGWB_CACHE_DIR`, `RAGWB_LOG_DIR`
- Never commit secrets or API keys

## Key Integration Points

### RAG Orchestration (LangGraph)
`document_qa_service.py` uses a LangGraph `StateGraph` for RAG orchestration:
- `services/workflow/rag_graph/state.py` — `RAGState` TypedDict
- `services/workflow/rag_graph/nodes.py` — Node functions (resolve_config, classify_intent, build_memory, rewrite_query, retrieve)
- `services/workflow/rag_graph/graph.py` — StateGraph builder with runtime dep injection
- `services/workflow/rag_graph/router.py` — Intent routing logic

DAG: `resolve_config → classify_intent → [early_return | build_memory → rewrite_query → retrieve → END]`

`_prepare_qa_context_graph()` invokes the compiled graph; `_prepare_qa_context()` retained as fallback.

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

- Tests in `lite_original/api/tests/` using pytest, following `test_*.py` naming
- Run: `cd lite_original/api && uv sync --extra dev && uv run python -m pytest -q`
- Auth bypass fixtures available in `conftest.py` for controller tests

## Current Focus

**Completed (2026-05-19 week):**
- Query Expansion MVP: `_expand_query()` via fast LLM; variant dedup (case-insensitive set); `asyncio.gather` parallel retrieval; `_merge_expansion_results()` multi-query RRF (rrf_k=60); `RetrievalConfig.query_expansion_enabled / query_expansion_count`; rerank+expansion: use `rerank_top_n` as merge limit (not `top_k`); aggregate rerank tokens (sum) and execution_time (max) across variants; frontend cyan "扩展 Nx" badge; `QAConfigDefaults.vue` expansion controls
- Session-scoped full history scan: `MemoryConfig.session_history_scan_enabled / session_history_max_messages`; `full_scan=True` in `_load_related_top_n` changes SQL limit to `max_messages`; `_apply_relevance` skips embedding when `full_scan=True` (force word-overlap Dice: CJK unigram+bigram + Latin, stopword filtering); `build()` clears preloaded cache when `full_scan=True` to trigger fresh full-scan DB query; frontend toggle + number input in memory config tab
- Frontend memory summary collapsible: `DocumentQAStats.memory_summary_preview` (first 30 chars); collapsible bookmark block in `ChatMessage.vue` (shows injected turns + relevance mode on expand); 4 stats construction points all propagate the field
- Codex review fixes Round 1 (PR #22): (1) `full_scan` forces word-overlap, skips embedding; (2) expansion variants deduplicated (case-insensitive set); (3) rerank+expansion uses `rerank_top_n` limit; (4) rerank metadata aggregated across all result lists; (5) `query_expansion_applied/expansion_query_count` added to all 3 missing stats construction points
- Codex review fixes Round 2 (PR #22): (1) `asyncio.gather` → sequential `await` loop for expansion search (AsyncSession not concurrency-safe); (2) `model_copy()` → `dc_replace()` from `dataclasses.replace` (VectorSearchResponse/RerankResponse are `@dataclass`, not Pydantic); (3) `rerank_score`/`rerank_rank` synced in `_merge_expansion_results` when item has those fields
- Codex review fixes Round 3 (PR #22): (1) `dc_replace` TypeError for `RerankResult` — `upd` dict now built conditionally via `hasattr` (RerankResult has no `score`/`rank`); (2) full_scan skips O(n²) SequenceMatcher dedup to prevent stalling on large sessions (10k-msg cap); (3) expansion rerank_time aggregation changed from `max` to `sum` (sequential execution means total latency = cumulative sum)
- Test suite: 1482 passing

**Completed (2026-05-18 week):**
- RAGAS LLM-as-Judge integration: `eval_judge.py` wraps RAGAS 0.4.x metrics (Faithfulness, AnswerRelevancy, ContextPrecision, ContextRecall); two-phase execution — Phase 1 parallel RAG + ROUGE-L fallback, Phase 2 batch RAGAS after all RAG tasks complete; `judge_enabled / judge_llm_config_id` in `EvaluationTaskCreate`; frontend dialog judge section in `EvalHistory.vue`; `ragas>=0.4.3` + `rouge-score>=0.1.2` optional deps under `[eval]` extras
- RAGAS bug fixes (post-integration): (1) `embed_fn` now constructed via `SimilaritySearchService.create_embed_fn()` and passed into `JudgeConfig` so RAGAS `AnswerRelevancy` has valid embeddings; (2) `LLMConfig` judge query adds `deleted_flag=False, is_enabled=True` guards; (3) `EvaluationRunCreate` RAGAS avg_* fields init to `None` (was 0.0) to avoid misleading Phase 1 flush values
- Test suite: 1443 passing (added 6 new tests: `TestLoadJudgeConfig`, `TestRunEvalTaskNewFixes` covering embed_fn wiring, LLMConfig filter fallback, avg_* None init)

**Completed (2026-05-17 week):**
- Query rewrite: effectiveness-first (always rewrite with context), 7-rule prompt, `_is_valid_rewrite` with 5 guards, `original_query / retrieval_query / rewrite_applied` in stats, frontend badge
- Memory pipeline: 4-rule denoising, SequenceMatcher Q+A dedup, embedding-based semantic relevance scoring (cosine similarity via `create_embed_fn()`, fallback to SequenceMatcher), `relevance_min_score` threshold
- Memory pipeline optimizations: numpy-vectorized cosine similarity (matrix ops), Q-only embedding text (drop A[:150] noise), skip embedding when candidates ≤ turns and threshold=0
- Memory observability: `rel_score` in `recent_turns_brief`, `memory_relevance_mode` / `memory_turns_injected` in `DocumentQAStats`, purple badge in frontend
- Frontend: `relevance_min_score` slider in `QAConfigDefaults.vue`, memory badge in `DocumentRetrievalAnswerItem.vue`
- Context deduplication before LLM injection: `SequenceMatcher.quick_ratio() ≥ 0.9`
- Full-chain request ID tracing: ContextVar + `_RequestIdFilter` auto-injects to every log line; fix request_id ContextVar cross-context leak (`BackgroundTask` replaces async-generator body wrapper to avoid `ValueError: Token was created in a different Context`)
- Denoise fix: rules 3 & 4 now count total word chars (≥ 4) instead of requiring 4+ consecutive chars; preserves concise Chinese intent turns (e.g. "退款吗？"/"支持")
- Evaluation: `eval_runner.py --persist`, `EvalHistory.vue` trend chart + radar, `EvalSetManager.vue`
- Test suite: 1430 tests all passing (added `langchain-text-splitters`, `openpyxl`, `tiktoken` as dev deps; rewrote `test_memory_builder.py` and updated config/evaluation tests)

**Backlog (low priority):**
- System observability dashboard (query volume, latency, token usage)
- Provider health check UI ("Test Connection")
- Admin user management page
- Token cost transparency

## PR Review Workflow

修复 PR review 反馈（尤其是 Codex 自动审查）后，**必须**按以下步骤标记问题已解决：

1. **提交代码** — 每次修复后立即 commit + push，commit message 中注明对应问题。
2. **回复 thread** — 用 `mcp__github__add_reply_to_pull_request_comment` 在每个被修复的 thread 下添加回复，格式：
   ```
   ✅ **已修复** — commit `<hash>`
   <一句话说明修复方式>
   ```
   comment ID 从 thread 的 `html_url` 中提取（`#discussion_r<ID>`）。
3. **尝试 resolve thread** — 用 `mcp__github__pull_request_review_write` `resolve_thread` 方法将 thread 标记为已解决。thread 的 GraphQL node ID（`PRRT_...`）可通过 `pull_request_read` `get_review_comments` 获取；若接口未返回 node ID，则以步骤 2 的回复代替（可追溯性等同）。

> **目的：** 避免后续扫描时将已修复的问题误判为未解决，保持 PR review 状态的准确性。

## Language Convention

**所有面向用户的输出（回复、MR/PR 描述、代码审查、文档等）以简体中文为第一语言，英文为第二语言；技术词汇（API、endpoint、token 等）可保留英文原文。**

(All user-facing output uses Simplified Chinese as primary language, English as secondary. Technical terms may remain in English.)

## Important Notes

- **PyTorch Version:** Project uses PyTorch 2.6.0. Platform-specific (CPU vs CUDA). Install via `scripts/setup/install.sh`
- **NumPy Constraint:** Must be `<2.0` for PyTorch compatibility (see `pyproject.toml`)
- **Redis Required:** Auth middleware requires Redis for token validation. Startup will fail without a reachable Redis instance.
- **Redis Client/Server Compatibility:** The backend currently runs with `redis-py 7.4.0`, but deployed Redis servers may be older. Do not assume a newer client implies support for every newer command form.
- **Redis Hash Writes:** Keep hash updates compatible with older Redis by preferring repeated single-field `HSET key field value` calls inside loops/pipelines. Avoid relying on multi-field `HSET` expansion from `mapping=` unless the target Redis server version is explicitly verified.
- **JWT_SECRET_KEY Required:** Must be set in `lite_original/api/.env`; the application will not start without it.
- **CORS:** Configured for localhost development (`api/src/core/config.py`)
- **Health Check:** `GET /api/health` endpoint checks database connectivity

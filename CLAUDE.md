# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Structure

This is a **monorepo** with two fully independent services. Each service has its own database, frontend, and can be deployed independently. There is **no cross-service HTTP dependency**.

```
rag_workbench/
├── doc_studio/                         ← 文档工作室（port 8080）— 文档加载/切块/嵌入/入库
│   ├── src/doc_studio/                 # ★ 标准 Python src layout（pyproject.toml / uv.lock / setup.sh 在此）
│   │   ├── main.py                     # FastAPI 入口
│   │   ├── core/                       # config, database, cache, auth, logger
│   │   ├── models/                     # ORM: user, embedding_model, vector_database,
│   │   │                               #       document_loader, chunking_strategy, collection_metadata,
│   │   │                               #       llm_config
│   │   ├── schemas/                    # Pydantic: auth/, configuration/, pipeline/, resource/
│   │   ├── routers/                    # auth/, configuration/, pipeline/, resource/
│   │   ├── services/                   # auth, configuration, pipeline (engine/embed/loader/chunk/collection)
│   │   └── utils/
│   ├── web/                            # Vue 3 前端
│   └── sql/                            # init.sql（7 张表）
│
├── graphrag_app/                       ← RAG 应用（port 8080）— 对话/检索/评估
│   ├── src/graphrag_app/               # ★ 标准 Python src layout（pyproject.toml / uv.lock / setup.sh 在此）
│   │   ├── main.py                     # FastAPI 入口
│   │   ├── core/                       # config, database, cache, auth, logger
│   │   ├── engine/                     # ★ 内嵌运行时能力（LLM/Embed/Rerank/Search/Tokenizer/WebSearch/Eval）
│   │   ├── models/                     # ORM: user, llm_config, embedding_config, rerank_config,
│   │   │                               #       prompt_template, qa_config_defaults,
│   │   │                               #       chat_session, message, message_retrieval_detail,
│   │   │                               #       user_memory_profile, vector_database, web_search_config,
│   │   │                               #       eval_set, eval_set_item, eval_config, eval_run, eval_run_item
│   │   ├── schemas/                    # Pydantic: auth/, chat/, configuration/, eval/
│   │   ├── routers/                    # auth/, chat/, configuration/, eval/
│   │   ├── services/                   # auth, chat, configuration, memory, retrieval, eval
│   │   ├── graph/                      # LangGraph DAG
│   │   └── utils/
│   ├── web/                            # Vue 3 前端
│   └── sql/                            # init.sql（17 张表）
│
└── CLAUDE.md
```

## Key Design Principles

1. **Full independence** — Each service owns its own database, config, and engine runtime
2. **No cross-service HTTP** — graphrag_app embeds its own engine; no capability API calls
3. **Standard Python src layout** — Source code in `src/<package_name>/`
4. **Engine embedded** — Each app has its own copy of engine/ (not a shared library)

## Project Overview

**RAG Workbench** is a visual Retrieval-Augmented Generation system for building, testing, and managing RAG pipelines.

**Tech Stack:**
- **Backend:** Python 3.10+ / FastAPI / SQLModel (PostgreSQL + asyncpg) / Redis
- **Frontend:** Vue 3 / Vite / TypeScript / Tailwind CSS / Pinia
- **Vector DBs:** Milvus, Chroma, DashVector
- **Package Manager:** `uv` (backend) / `npm` (frontend)

## Development Commands

### DocStudio (port 8080)

```bash
cd doc_studio/src/doc_studio
uv sync
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload --timeout-graceful-shutdown 3

# Frontend
cd doc_studio/web
npm install && npm run dev
```

### Graphrag App (port 8080)

```bash
cd graphrag_app/src/graphrag_app
uv sync
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload --timeout-graceful-shutdown 3

# Frontend
cd graphrag_app/web
npm install && npm run dev
```

### Build & Test

```bash
# Backend syntax check
find . -name "*.py" -not -path "*/__pycache__/*" -exec python3 -m py_compile {} \;

# Backend linting
cd doc_studio/src/doc_studio  # or graphrag_app/src/graphrag_app
uv run ruff check .
uv run black .

# Frontend
cd doc_studio/web  # or graphrag_app/web
npm run build
npm run lint
```

## Database Setup

Each service has its own database:

```bash
# DocStudio (7 tables + seed data)
psql -U postgres -d doc_studio -f doc_studio/sql/init.sql

# Graphrag App (17 tables + seed data)
psql -U postgres -d graphrag_app -f graphrag_app/sql/init.sql
```

## Architecture

### DocStudio (Data Processing Platform)

**Models (schema: `platform`, 7 tables):**
- `User`, `EmbeddingModel`, `VectorDatabase`
- `DocumentLoader`, `ChunkingStrategy`, `CollectionMetadata`
- `LLMConfig` — LLM provider/model registry (independent from graphrag_app)

**Core Services:**
- Pipeline services (load/chunk/embed/ingest/vector_store/collection)
- Configuration services (loader/chunk/embed/vector_db/llm)
- Resource services (documents/collections)

**Engine (embedded):** embed/, loader/, chunk/, collection/ — NO llm/, rerank/, vector_store/

### Graphrag App (Independent RAG Application)

**Models (schema: `graphrag`, 17 tables):**
- `User`, `LLMConfig`, `EmbeddingConfig`, `RerankConfig`
- `VectorDatabase`, `WebSearchConfig`
- `PromptTemplate`, `QAConfigDefaults`
- `ChatSession`, `Message`, `MessageRetrievalDetail`
- `UserMemoryProfile` — mem0 long-term memory (Phase 2.5)
- `EvalSet`, `EvalSetItem`, `EvalConfig`, `EvalRun`, `EvalRunItem` — RAGAS eval subsystem (Phase 3.4)

**Engine (full):** llm/, embed/, rerank/, search/, tokenizer/, websearch/, eval/, bm25/

**Core Services:**
- Chat services (session/message/qa/task manager)
- Configuration services (llm/embedding/rerank/vector_db/web_search/qa_defaults CRUD)
- Memory services (builder/formatter/summary/mem0)
- Retrieval service (local search + parent-child injection + compression)
- Eval services (eval_set/eval_run/RAGAS scoring)

**LangGraph DAG:** `resolve_config → classify_intent → [early_return | build_memory → rewrite_query → expand_query → retrieve → inject_parent → grade_documents → [crag_correct → crag_rewrite] → compress_context → conflict_check → complete → self_check]`

**后生成管线（LangGraph 之外）：**
`_build_prompts（去重 + Token 裁剪 + LITM V 形重排）→ LLM 生成 → Self-RAG 自检 → 响应`

**retrieve 节点内部检索管线：**
`原始问题 → [查询扩展（独立 ExpansionScene LLM）] → asyncio.gather 多路并行向量召回 → RRF 融合去重（retrieve_n 候选池） → [Rerank 精排] → Top-N 输出`

**关键配置项（QAConfigDefaults，12 个区块）：**
- `top_k` — 最终输出条数（无 Rerank 时直接截取）
- `retrieve_n` — RRF 融合候选池大小（供 Rerank 精排）
- `recall_top_k` — 单路向量召回数（开启 Rerank 时扩大召回窗口）
- `expansion_scene.llm_config_id` — 查询扩展独立使用的 LLM（与重写 LLM 解耦）
- `context_reorder.enabled` — 长上下文 V 形重排（默认开启，缓解 Lost-in-the-Middle）
- `self_check.enabled` — Self-RAG 生成自检（unsupported 时非流式加固重生成）
- `crag_enabled` / `crag_max_rounds` — CRAG 纠错循环（文档全不相关时换向重写）
- `mem0_enabled` — 跨会话长期记忆（mem0 PostgreSQL 存储）

## Development Conventions

### Backend
- **ORM:** SQLModel, no schema prefix (independent databases)
- **Schemas:** Pydantic v2
- **Async/Await:** Mandatory for all DB and I/O operations
- **Soft Delete:** All models use `deleted_flag`

### Frontend
- **Vue 3 Composition API:** `<script setup lang="ts">`
- **Styling:** Tailwind CSS
- **State:** Pinia
- **HTTP:** Axios with interceptors

## Language Convention

**所有面向用户的输出以简体中文为第一语言，英文为第二语言；技术词汇保留英文原文。**

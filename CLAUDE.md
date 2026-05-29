# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Structure

This is a **monorepo** with two fully independent services. Each service has its own database, frontend, and can be deployed independently. There is **no cross-service HTTP dependency**.

```
rag_workbench/
├── doc_studio/                         ← 文档工作室（port 8080）— 文档加载/切块/嵌入/入库
│   ├── src/doc_studio/                 # ★ 标准 Python src layout
│   │   ├── main.py                     # FastAPI 入口
│   │   ├── core/                       # config, database, cache, auth, logger
│   │   ├── models/                     # ORM: user, embedding_model, vector_database,
│   │   │                               #       document_loader, chunking_strategy, collection_metadata
│   │   ├── schemas/                    # Pydantic: auth/, configuration/, pipeline/, resource/
│   │   ├── routers/                    # auth/, configuration/, pipeline/, resource/
│   │   ├── services/                   # auth, configuration, pipeline (engine/embed/loader/chunk/collection)
│   │   └── utils/
│   ├── web/                            # Vue 3 前端
│   ├── sql/                            # init.sql（6 张表）
│   └── pyproject.toml
│
├── graphrag_app/                       ← RAG 应用（port 8080）— 对话/检索/评估
│   ├── src/graphrag_app/               # ★ 标准 Python src layout
│   │   ├── main.py                     # FastAPI 入口
│   │   ├── core/                       # config, database, cache, auth, logger
│   │   ├── engine/                     # ★ 内嵌运行时能力（LLM/Embed/Rerank/Search/Tokenizer）
│   │   ├── models/                     # ORM: user, llm_config, embedding_config, rerank_config,
│   │   │                               #       search_config, prompt_template, qa_config_defaults,
│   │   │                               #       chat_session, message, message_retrieval_detail
│   │   ├── schemas/                    # Pydantic: auth/, chat/, configuration/
│   │   ├── routers/                    # auth/, chat/, configuration/
│   │   ├── services/                   # auth, chat, configuration, memory, retrieval
│   │   ├── graph/                      # LangGraph DAG
│   │   └── utils/
│   ├── web/                            # Vue 3 前端
│   ├── sql/                            # init.sql + seed.sql（10 张表）
│   └── pyproject.toml
│
├── templates/
│   └── app-template/                   # 新应用脚手架模板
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
# DocStudio (6 tables)
psql -U postgres -d rag_workbench_doc_studio -f doc_studio/sql/init.sql

# Graphrag App (10 tables)
psql -U postgres -d rag_workbench_graphrag -f graphrag_app/sql/init.sql
psql -U postgres -d rag_workbench_graphrag -f graphrag_app/sql/seed.sql
```

## Architecture

### DocStudio (Data Processing Platform)

**Models (no schema prefix):**
- `User`, `EmbeddingModel`, `VectorDatabase`
- `DocumentLoader`, `ChunkingStrategy`, `CollectionMetadata`

**Core Services:**
- Pipeline services (load/chunk/embed/ingest/vector_store/collection)
- Configuration services (loader/chunk/embed/vector_db)
- Resource services (documents/collections)

**Engine (embedded):** embed/, loader/, chunk/, collection/ — NO llm/, rerank/, vector_store/

### Graphrag App (Independent RAG Application)

**Models (no schema prefix):**
- `User`, `LLMConfig`, `EmbeddingConfig`, `RerankConfig`, `SearchConfig`
- `PromptTemplate`, `QAConfigDefaults`
- `ChatSession`, `Message`, `MessageRetrievalDetail`

**Engine (full):** llm/, embed/, rerank/, search/, tokenizer/

**Core Services:**
- Chat services (session/message/qa/task manager)
- Configuration services (llm/embedding/rerank/search config CRUD)
- Memory services (builder/formatter/summary)
- Retrieval service (local search via engine)

**LangGraph DAG:** `resolve_config → classify_intent → [early_return | build_memory → rewrite_query → retrieve → END]`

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

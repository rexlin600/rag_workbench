# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**RAG Workbench** is a visual Retrieval-Augmented Generation system for building, testing, and managing RAG pipelines. Users can manage documents, chunking strategies, embedding models, LLMs, and perform end-to-end RAG queries with features like reranking and streaming responses.

**Tech Stack:**
- **Backend:** Python 3.10+ / FastAPI / SQLModel (PostgreSQL with asyncpg)
- **Frontend:** Vue 3 / Vite / TypeScript / Tailwind CSS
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
uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload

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

# Database backup
scripts/backup/backup_db.bat
```

## Architecture

### Backend Structure
```
api/src/
├── controller/          # API route handlers (FastAPI routers)
│   ├── config/          # Configuration management APIs
│   ├── workflow/        # Document processing & RAG APIs
│   └── resource/        # Resource management APIs
├── services/            # Business logic layer
│   └── workflow/
│       ├── loaders/     # Document loading strategies (factory pattern)
│       ├── chunks/      # Chunking strategies (factory pattern)
│       ├── embedding/   # Embedding strategies (factory pattern)
│       └── collection/  # Vector DB collection strategies (factory pattern)
├── models/              # SQLModel database models
├── schemas/             # Pydantic v2 request/response schemas
├── core/                # Config, database, logging
└── utils/               # Helper functions
```

**Key Pattern:** Factory pattern for pluggable strategies (loaders, chunkers, embedders, vector DBs). Each strategy type has a `factory/` directory with `base.py` (interface) and `factory.py` (registration).

### Frontend Structure
```
web/src/
├── pages/               # Route components
│   ├── workflow/        # Document processing pages
│   ├── resource/        # Resource management pages
│   └── config/          # Configuration pages
├── components/
│   ├── ui/              # Reusable UI components (JsonEditor, Toast, etc.)
│   ├── editors/         # Markdown editor
│   └── layouts/         # MainLayout, menu components
└── router/              # Vue Router configuration
```

**Route Pattern:** `/function/*` (workflow), `/resource/*` (management), `/config/*` (settings)

## Development Conventions

### Backend
- **ORM:** Use SQLModel for all database models
- **Schemas:** Use Pydantic v2 for request/response validation
- **Async/Await:** Mandatory for all DB and I/O operations
- **Controller-Service Pattern:** Controllers handle HTTP, services contain business logic
- **Float Precision:** Custom `CustomJSONResponse` ensures proper float serialization (api/src/main.py:43)
- **Logging:** Use `loguru` logger, logs in `data/logs/`

### Frontend
- **Vue 3 Composition API:** Use `<script setup lang="ts">`
- **Styling:** Tailwind CSS utility classes
- **Components:** Small, focused components with TypeScript
- **Editor:** CodeMirror for JSON/config editing

### Environment
- Backend config from `api/.env` (copy from `.env.example`)
- Data directories in `data/` (logs, temp files, vector DB data)
- Never commit secrets or API keys

## Key Integration Points

### Adding a New Strategy (Factory Pattern)
1. Create strategy class in `services/workflow/{type}/strategies/new_strategy.py`
2. Inherit from base class in `factory/base.py`
3. Register in `factory/factory.py`
4. Add API schema in `schemas/document/{type}.py`

### Database Models
- Models in `api/src/models/` use SQLModel (SQLAlchemy + Pydantic)
- Use `asyncpg` for async PostgreSQL operations
- Connection handled by `get_session()` dependency in `core/database.py`

### Vector Database Integration
- Milvus: Default, data in `data/db/milvus/`
- Chroma: Alternative, data in `data/db/chroma/`
- Factory pattern in `services/workflow/collection/strategies/`

## Current Focus

**Priority P1:** Memory/Multi-turn Conversation (chat history)
- Session management API
- Context injection (sliding window)
- Frontend chat history UI
- See `对话历史存储方案.md` for database schema design

## Important Notes

- **PyTorch Version:** Project uses PyTorch 2.6.0. Platform-specific (CPU vs CUDA). Install via `scripts/setup/install.bat/sh`
- **NumPy Constraint:** Must be `<2.0` for PyTorch compatibility (see pyproject.toml:159)
- **CORS:** Configured for localhost development (api/src/core/config.py:26)
- **Health Check:** `/api/health` endpoint checks database connectivity

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

RAG Workbench is a full-stack Retrieval-Augmented Generation (RAG) workflow management platform. It provides a visual interface for document processing, chunking, embedding, vector storage, and retrieval.

**Architecture:**
- **Backend**: FastAPI (async) with MySQL + SQLModel ORM, Milvus vector database
- **Frontend**: Vue 3 (Composition API) with TypeScript, Vite, Shadcn-vue + Tailwind CSS
- **Design Patterns**: Strategy pattern (pluggable loaders, chunkers, embedders), Factory pattern (component creation)

## Common Commands

### Installation
```bash
# Install all dependencies (backend + frontend)
./scripts/install.sh

# Or install separately:
cd api && uv sync                    # Backend
cd web && npm install                # Frontend
```

### Development
```bash
# Start both services
./scripts/start.sh

# Or start separately:
cd api && uv run uvicorn src.main:app --host 0.0.0.0 --port 4000 --reload
cd web && npm run dev               # Frontend on :5173
```

### Database
```bash
# Initialize database (creates tables and default config data)
cd api && uv run python -m src.core.database init_db

# Note: This uses `python -m src.core.database` NOT `src.db.session`
```

### Vector Database (Milvus)
```bash
cd api/docker/milvus-standalone && docker-compose up -d
# Access Attu UI at http://localhost:3001
```

### Linting/Formatting
```bash
# Backend
cd api && uv run black .             # Format code (line-length: 100)
cd api && uv run ruff check .        # Lint

# Frontend
cd web && npm run lint               # ESLint with auto-fix
```

### Building
```bash
cd web && npm run build              # Production build
```

## Code Architecture

### Backend Structure (`/api/src/`)

```
controller/        # API route endpoints (FastAPI routers)
models/            # SQLModel ORM models (database tables)
schemas/           # Pydantic schemas for request/response validation
services/
  workflow/        # RAG pipeline implementation
    loaders/       # Document loading strategies (PDF, Word, etc.)
    chunks/        # Text chunking strategies
    embedding/     # Embedding model wrappers
    store/         # Vector database integrations
    collection/    # Collection management
  config/          # Configuration management services
  resource/        # Resource management (loaded, chunked, embedded docs)
core/
  config.py        # Application configuration (env variables)
  database.py      # Database connection and session management
utils/             # Utility functions
```

### Frontend Structure (`/web/src/`)

```
pages/             # Page components (views)
components/        # Reusable UI components
services/          # API client services (axios-based)
composables/       # Vue composition functions
router/            # Route configuration
types/             # TypeScript type definitions
utils/             # Utility functions
```

### Key Architecture Patterns

**Factory Pattern**: All workflow components use factories with a registry pattern:
- `LoaderFactory` in `api/src/services/workflow/loaders/factory/factory.py`
- `ChunkingFactory` in `api/src/services/workflow/chunks/factory/factory.py`
- `EmbeddingFactory` in `api/src/services/workflow/embedding/factory/factory.py`
- `CollectionFactory` in `api/src/services/workflow/collection/factory/factory.py`

Each factory:
- Maintains a `_registry` dict mapping `component_id` to implementation class
- Provides `create()` method to instantiate components with config
- Supports `get_*_for_extension()` for file-type based component lookup

**Strategy Pattern**: Each workflow component type has a base class and multiple strategy implementations:
- Base classes in `api/src/services/workflow/<component>/factory/base.py`
- Concrete strategies in `api/src/services/workflow/<component>/strategies/`

**Async Architecture**: Backend is fully async using:
- `AsyncSession` from SQLModel/SQLAlchemy
- `async/await` throughout services and controllers
- Dependency injection via `get_session()` for database access

### RAG Workflow Pipeline

1. **Document Loading** (`services/workflow/loaders/`): Supports PDF, Word, PPT, Excel, CSV, JSON, HTML, Markdown, TXT, XML
2. **Chunking** (`services/workflow/chunks/`): No-chunk, Simple, Layered strategies
3. **Embedding** (`services/workflow/embedding/`): HuggingFace, Alibaba Cloud DashScope, BGE models
4. **Vector Storage** (`services/workflow/store/`): Milvus (primary), Chroma (planned), DashVector

### Configuration-Driven Design

All workflow components are configured via database tables:
- `document_loaders`: Loader configurations and settings
- `chunking_strategies`: Text splitting strategies
- `embedding_models`: Vector embedding configurations
- `vector_databases`: Vector database connections

## Adding New Components

### Adding a New Document Loader

1. Create strategy class in `api/src/services/workflow/loaders/strategies/`
2. Inherit from `BaseLoader` (see `loaders/factory/base.py`)
3. Implement required methods: `load()`, `file_types()`
4. Register in `LoaderFactory._loader_registry` in `loaders/factory/factory.py`
5. Add database entry via API or directly in `document_loaders` table

### Adding a New Frontend Page

1. Create component in `web/src/pages/<domain>/`
2. Add route in `web/src/router/index.ts`
3. Create API client in `web/src/services/` if needed
4. Use existing Shadcn-vue components from `web/src/components/ui/`

## Environment Configuration

**Backend** (`api/.env`):
```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=your_user
DB_PASSWORD=your_password
DB_NAME=rag_workbench
HOST=0.0.0.0
PORT=4000
DEBUG=false
```

**Frontend** (`web/.env`):
```env
VITE_API_URL=http://localhost:4000
```

## Important Notes

- **Python Version**: >= 3.10, < 3.13
- **Package Manager**: Backend uses `uv` (not pip), frontend uses `npm`
- **API Routes**: All prefixed with `/api/v1/`
- **Database Init**: Use `uv run python -m src.core.database init_db` from `/api` directory
- **Torch Installation**: On Intel Mac, torch cannot be installed via uv. Use Alibaba Cloud embedding strategy instead, or install torch manually via conda.
- **Async Database**: All database operations use `async/await` with `AsyncSession`
- **Factory Registry**: When adding new loaders/chunkers/embedders, the `loader_id` must match the database `loader_code` field exactly

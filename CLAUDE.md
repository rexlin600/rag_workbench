# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

RAG Workbench is a full-stack application for Retrieval-Augmented Generation (RAG) workflows. It provides a comprehensive interface for managing document loading, chunking, embedding, vector storage, and retrieval operations.

## Architecture

### Monorepo Structure

- **`api/`**: Python FastAPI backend
- **`web/`**: Vue 3 + Vite frontend
- **`scripts/`**: Shell scripts for installation and service management
- **`docs/`**: Project documentation
- **`example-docs/`**: Sample documents for testing

### Backend Architecture (`api/`)

The backend follows a layered architecture with **Strategy Pattern** and **Factory Pattern** for extensibility:

**Key Directories:**
- `src/api/`: API route definitions organized by domain (config, function, resource)
- `src/models/`: SQLModel database models (DocumentLoader, ChunkingStrategy, EmbeddingModel, VectorDatabase)
- `src/schemas/`: Pydantic schemas for request/response validation
- `src/services/`: Business logic layer
  - `services/config/`: Configuration management services
  - `services/function/`: Core RAG operations (loaders, chunks, embedding)
  - `services/resource/`: Resource management services
- `src/core/`: Core configuration, database, and logging
- `src/utils/`: Utility functions

**Strategy Pattern Implementation:**

The backend uses Strategy Pattern extensively for pluggable document processing:

1. **Document Loaders** (`services/function/loaders/`):
   - `strategies/langchain/`: LangChain-based loaders (PDF, Word, PPT, Excel, CSV, JSON, HTML, Markdown, TXT, XML)
   - `strategies/others/`: Custom loader implementations
   - `factory/`: Factory for creating loader instances

2. **Chunking Strategies** (`services/function/chunks/`):
   - `strategies/`: Chunking implementations (no_chunk.py, simple_chunk.py, layered_chunk.py)
   - `factory/`: Factory for creating chunking strategy instances

3. **Embedding Strategies** (`services/function/embedding/`):
   - `strategies/`: Embedding implementations (huggingface_embedding.py, alibaba_cloud_embedding.py, bge_embedding.py)
   - `factory/`: Factory for creating embedding instances

4. **Vector Store** (`services/function/store/`):
   - `strategies/`: Vector store implementations
   - `factory/`: Factory for creating vector store instances
   - **Supported Vector Database:** Milvus (provider=Zilliz, vector_db_name=Milvus)

5. **Collection Management** (`services/function/collection/`):
   - `strategies/`: Collection management implementations for different vector databases
   - `factory/`: Factory for creating collection strategy instances

**Database:** MySQL via `aiomysql` (async) and `SQLModel`

**Vector Database:** Milvus (deployed via Docker) - The system uses a single Milvus instance (provider=Zilliz, vector_db_name=Milvus) for vector storage and retrieval operations.

### Frontend Architecture (`web/`)

**Tech Stack:** Vue 3 Composition API + TypeScript + Vite + Tailwind CSS + Shadcn-vue

**Key Directories:**
- `src/views/`: Page components organized by domain
  - `function/`: Document processing operations (load, chunk, parse, embed, vector-store, retrieval)
  - `resource/`: Resource management pages (loaded/chunked/embedded documents, vector stores)
  - `config/`: Configuration pages (loaders, strategies, models, databases)
- `src/api/`: Axios API client with centralized axios.ts for interceptors
- `src/components/`: Reusable components
  - `layouts/`: Layout components (MainLayout, MenuItem, MenuSection)
  - `ui/`: Shadcn-vue UI components (ParameterForm, JsonEditor, Dialog, Toast, DeleteConfirmDialog)
- `src/composables/`: Vue composables (useApi, useToast)
- `src/utils/`: Utility functions (parameterConverter, formatters, validators, constants)
- `src/router/`: Vue Router configuration
- `src/stores/`: Pinia state management

**Routing Structure:** Three main sections (Function Debugging, Resource Management, Config Management)

## Common Development Commands

### Backend (`api/`)

```bash
cd api

# Install dependencies (creates .venv automatically)
uv sync

# Install with embedding support (requires torch/transformers)
uv sync --extra embedding

# Initialize database (creates tables and default data)
uv run python -m src.db.session init_db

# Start development server (http://localhost:4000)
uv run python -m src.main
# OR with uvicorn for auto-reload
uv run uvicorn src.main:app --host 0.0.0.0 --port 4000 --reload

# View API documentation
# Swagger: http://localhost:4000/docs
# ReDoc: http://localhost:4000/redoc

# Add new dependency
uv add <package-name>

# Add development dependency
uv add --dev <package-name>

# Activate virtual environment (optional, uv run handles this)
source .venv/bin/activate  # macOS/Linux
```

### Frontend (`web/`)

```bash
cd web

# Install dependencies
npm install

# Start development server (http://localhost:5173)
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview

# Lint and fix
npm run lint

# Add new Shadcn-vue component
pnpm dlx shadcn-vue@latest add <component-name>
```

### Full Stack

```bash
# From project root - use convenience scripts

# Install all dependencies (backend + frontend)
./scripts/install.sh

# Start both services (API on :4000, Web on :5173)
./scripts/start.sh

# Stop all services
./scripts/stop.sh
```

### Vector Database (`Milvus`)

```bash
# Deploy Milvus using Docker Compose
cd api/docker/milvus-standalone

# Start Milvus and Attu (管理界面)
docker-compose up -d

# Or use the convenience script
./start.sh  # Linux/macOS
start.bat   # Windows

# Stop Milvus
docker-compose down

# Access points:
# - Milvus gRPC: localhost:19530
# - Attu Web UI: http://localhost:3001

# View logs
docker-compose logs -f milvus-standalone
```

**Note:** The system is configured to use a single Milvus instance with:
- Provider: `Zilliz`
- Vector DB Name: `Milvus`
- Default deployment: Docker Standalone mode

## Configuration

### Backend Configuration (`api/.env`)

Copy `api/.env.example` to `api/.env` and configure:

**Required:**
- Database connection: `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`

**Optional:**
- Server: `HOST` (default: 0.0.0.0), `PORT` (default: 4000)
- Debug: `DEBUG` (default: false)
- Database pool: `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_RECYCLE`
- JWT: `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`
- Hugging Face: `HF_ENDPOINT` (for China mirror), `HF_HUB_DOWNLOAD_TIMEOUT`

### Frontend Configuration (`web/.env`)

Copy `web/.env.example` to `web/.env`:

```env
VITE_API_URL=http://localhost:4000
```

## Key Development Patterns

### Backend Patterns

1. **Async/Await:** All database operations use async/await with `AsyncSession`
2. **Dependency Injection:** FastAPI's `Depends()` for database sessions
3. **Strategy Pattern:** Pluggable strategies for loaders, chunking, and embedding
4. **Factory Pattern:** Factories create strategy instances based on configuration
5. **SQLModel:** Models serve as both ORM models and Pydantic schemas

**Example: Adding a New Loader Strategy**

1. Create new strategy in `src/services/function/loaders/strategies/`
2. Implement the loader interface (inherit from base class)
3. Register in factory: `src/services/function/loaders/factory/`
4. Add configuration to database via API or directly

### Frontend Patterns

1. **Composition API:** Use `<script setup lang="ts">` for all components
2. **Composables:** Extract reusable logic (e.g., `useApi` for API calls)
3. **Type Safety:** TypeScript interfaces in `src/types/`
4. **Component Library:** Use Shadcn-vue components from `src/components/ui/`
5. **API Centralization:** All API calls in `src/api/` with shared axios instance

**Example: Adding a New Page**

1. Create component in `src/views/<domain>/<PageName>.vue`
2. Add route in `src/router/index.ts`
3. Add API client in `src/api/<resourceName>Api.ts` if needed
4. Use existing UI components from `src/components/ui/`

## Testing

The application includes sample documents in `example-docs/` for testing RAG workflows:
- PDFs in `example-docs/pdf/`
- Markdown in `example-docs/md/`
- Word documents and other formats

Use these for testing document loading, chunking, and embedding operations.

## Important Notes

### Backend

- **Database Initialization:** Always run `uv run python -m src.db.session init_db` before first use
- **Python Version:** Requires Python >=3.10, <3.13
- **Torch on macOS Intel:** For Intel Macs, torch installation via `uv sync --extra embedding` may fail. Either use Alibaba Cloud embedding strategy (no torch needed) or manually install torch
- **Environment Variables:** Never commit `.env` files to git
- **Async Sessions:** Always use `await` with database operations
- **API Versioning:** Routes are prefixed with `/api/v1`
- **Vector Database:** The system uses a single Milvus instance (provider=Zilliz, vector_db_name=Milvus). Deploy it using `api/docker/milvus-standalone/docker-compose.yml` before using vector storage features

### Frontend

- **Code Style:** Follow Vue 3 Composition API patterns, avoid Options API
- **Component Installation:** Shadcn-vue components are added to the project (not from node_modules)
- **API Calls:** Use centralized axios instance from `src/api/axios.ts` with configured interceptors
- **Type Safety:** Define interfaces in `src/types/` for API responses and domain models

## Development Workflow

1. **Backend First:** Ensure API is running and database is initialized
2. **Frontend Next:** Start frontend dev server, configure `VITE_API_URL`
3. **Testing Flow:** Load document → Chunk → Embed → Store → Retrieve
4. **Configuration:** Set up loaders, strategies, and models via config pages before use

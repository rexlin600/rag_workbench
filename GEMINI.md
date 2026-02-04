# RAG Workbench - Project Context

## 1. Project Overview
**RAG Workbench** is a comprehensive Retrieval-Augmented Generation (RAG) system designed to provide a visual interface for building, testing, and managing RAG pipelines. It allows users to manage documents, chunking strategies, embedding models, and LLMs, and to perform end-to-end RAG queries with features like reranking and streaming responses.

**Current Focus:** Implementing **Memory Capabilities (Chat History)** to support multi-turn conversations (Priority P1).

## 2. Tech Stack & Architecture

### Backend (`/api`)
*   **Language:** Python 3.10+
*   **Framework:** FastAPI
*   **ORM:** SQLModel (SQLAlchemy + Pydantic)
*   **Database:** Async support (asyncpg/aiomysql)
*   **Package Manager:** `uv` (recommended) or `pip`
*   **RAG Components:**
    *   **Loaders:** PyMuPDF, python-docx, etc.
    *   **Embeddings:** Transformers, SentencePiece
    *   **Vector DB Clients:** PyMilvus, DashVector
    *   **LLM Integration:** OpenAI, DashScope, ZhipuAI

### Frontend (`/web`)
*   **Framework:** Vue 3
*   **Build Tool:** Vite
*   **Styling:** Tailwind CSS
*   **Language:** TypeScript
*   **State/Routing:** Vue Router, Pinia (implied)
*   **Editor:** CodeMirror (for JSON/config editing)

### Infrastructure (`/deploy`, `/scripts`)
*   **Vector DBs:** Docker Compose setups for Milvus and Chroma.
*   **Management:** Shell/Batch scripts for start, stop, backup, and cleanup.

## 3. Development Roadmap (Status: 2026-02-04)

*   ✅ **Core RAG:** End-to-end query, Reranking, LLM Management.
*   🚀 **In Progress (P1):** **Memory (Multi-turn Conversation)**
    *   Session management API.
    *   Context injection (sliding window).
    *   Frontend chat history UI.
*   📅 **Planned:** Query Optimization (Rewrite/Expand), Hybrid Search (BM25+Vector), Evaluation System.

## 4. Key Commands

### Unified Start (Recommended)
```bash
./scripts/start/start.sh
```
*   Starts Backend on `http://localhost:8080`
*   Starts Frontend on `http://localhost:9999`

### Backend Manual Start
```bash
cd api
# Install dependencies
uv sync  # or pip install -r requirements.txt if available, but pyproject.toml suggests uv/poetry style
# Run Dev Server
uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload
```

### Frontend Manual Start
```bash
cd web
npm install
npm run dev
```

## 5. Project Structure

```text
/
├── api/                 # Python Backend
│   ├── src/
│   │   ├── controller/  # API Routes
│   │   ├── services/    # Business Logic
│   │   ├── core/        # Config, DB, Logging
│   │   ├── models/      # Domain Models
│   │   ├── schemas/     # Pydantic Schemas (Request/Response)
│   │   └── utils/       # Helper functions
│   └── pyproject.toml   # Python dependencies
├── web/                 # Vue Frontend
│   ├── src/             # Source code
│   └── package.json     # Node dependencies
├── scripts/             # DevOps scripts (start, stop, install)
├── data/                # Data storage (logs, temp files, vector DB data)
└── deploy/              # Docker Compose files for Vector DBs
```

## 6. Development Conventions

*   **Backend:**
    *   Use **SQLModel** for all DB models.
    *   Use **Pydantic v2** for schemas.
    *   **Async/Await** is mandatory for DB and I/O operations.
    *   Follow `controller -> service -> repository/model` pattern (though repo layer might be merged into service/model in simple cases).
*   **Frontend:**
    *   Use **Composition API** (`<script setup lang="ts">`).
    *   Use **Tailwind CSS** classes for styling.
    *   Keep components small and focused.
*   **General:**
    *   **Never commit secrets.** Check `.env` files.
    *   **Logs:** Check `data/logs/` or `scripts/.*.log` for debugging.

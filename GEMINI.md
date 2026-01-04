# RAG Workbench

**RAG Workbench** is a full-stack application designed for Retrieval-Augmented Generation (RAG) workflows. It provides a comprehensive interface for managing documents, chunks, embeddings, and vector stores, powered by a modern Python backend and a Vue 3 frontend.

## Project Structure

The project is organized as a monorepo with distinct backend and frontend directories:

*   **`api/` (Backend):**
    *   **Framework:** Python 3 with FastAPI.
    *   **Database:** MySQL (via `aiomysql` and `SQLModel`).
    *   **Dependency Management:** `uv`.
    *   **Key Directories:**
        *   `src/api/`: API route definitions (v1).
        *   `src/models/`: Database models and Pydantic schemas.
        *   `src/core/`: Core configuration and business logic.
        *   `src/db/`: Database session and initialization.

*   **`web/` (Frontend):**
    *   **Framework:** Vue 3 with Vite.
    *   **UI Library:** Shadcn-vue + Tailwind CSS.
    *   **State Management:** Pinia.
    *   **Key Directories:**
        *   `src/views/`: Page components (Config, Resource, Function).
        *   `src/api/`: Axios API client integration.
        *   `src/components/ui/`: Reusable UI components.

*   **`scripts/`:** Utility scripts for installation and service management (`install.sh`, `start.sh`, `stop.sh`).

*   **`docs/`:** Project documentation and design specifications.

## Building and Running

The project includes convenience scripts for Linux/macOS.

### Prerequisites

*   **Python:** 3.8+
*   **Node.js:** 18+
*   **MySQL:** Database instance running locally or accessible via network.
*   **uv:** Fast Python package installer (`pip install uv`).

### Quick Start (Recommended)

Use the provided scripts to manage the lifecycle of the application:

1.  **Install Dependencies:**
    ```bash
    ./scripts/install.sh
    ```

2.  **Start Services:**
    ```bash
    ./scripts/start.sh
    ```
    This will launch:
    *   **Backend API:** `http://localhost:4000`
    *   **Frontend UI:** `http://localhost:5173`

3.  **Stop Services:**
    ```bash
    ./scripts/stop.sh
    ```

### Manual Setup

If you prefer to run components individually:

**Backend (`api/`):**

1.  **Install:**
    ```bash
    cd api
    uv sync --extra embedding  # Install dependencies including ML libs
    ```
2.  **Configure:** Copy `.env.example` to `.env` and configure your MySQL connection.
3.  **Initialize DB:**
    ```bash
    uv run python -m src.db.session init_db
    ```
4.  **Run:**
    ```bash
    uv run uvicorn src.main:app --host 0.0.0.0 --port 4000 --reload
    ```
    *   **Docs:** `http://localhost:4000/docs`

**Frontend (`web/`):**

1.  **Install:**
    ```bash
    cd web
    npm install
    ```
2.  **Configure:** Copy `.env.example` to `.env` (defaults to `VITE_API_URL=http://localhost:4000`).
3.  **Run:**
    ```bash
    npm run dev
    ```

## Development Conventions

*   **Backend:**
    *   Use **SQLModel** for all database interactions.
    *   Routes are versioned (e.g., `src/api/v1/`).
    *   Use `uv` for adding Python dependencies (`uv add <package>`).
    *   **Async** database operations are standard (`await session.execute(...)`).

*   **Frontend:**
    *   Use **Vue 3 Composition API** (`<script setup lang="ts">`).
    *   UI components are based on **Shadcn-vue**; install new ones via CLI if needed.
    *   API calls are encapsulated in `src/api/`.

## Key Configuration Files

*   **`api/pyproject.toml`**: Python dependencies and project metadata.
*   **`web/package.json`**: Frontend dependencies and scripts.
*   **`web/vite.config.ts`**: Frontend build configuration.
*   **`api/src/core/config.py`** (if exists) or `.env`: Centralized backend configuration.

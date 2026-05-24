# Repository Guidelines

## Project Structure & Module Organization
- `api/`: FastAPI backend (`src/` for application code, `tests/` for pytest suites). Configuration lives in `pyproject.toml`.
- `web/`: Vue 3 + Vite frontend (`src/` for app code, `public/` for static assets).
- `scripts/`: One-click workflow scripts (`setup/`, `start/`, `stop/`, `check/`, `clean/`, `backup/`).
- `deploy/`: Docker Compose recipes for vector stores (for example `deploy/milvus/`, `deploy/chroma/`).
- Runtime data lives outside the repository by default. Use `RAGWB_DATA_DIR`, `RAGWB_CACHE_DIR`, and `RAGWB_LOG_DIR` to override the system-default locations.

## Build, Test, and Development Commands
- `scripts\setup\install.bat` (Windows) or `scripts/setup/install.sh` (macOS/Linux): install API + web dependencies.
- `scripts\start\start.bat` or `scripts/start/start.sh`: start API on `http://localhost:8080` and web on `http://localhost:9999`.
- `scripts\stop\stop.bat` or `scripts/stop/stop.sh`: stop running services.
- `scripts\check\check.bat` or `scripts/check/check.sh`: verify env, venv, and core dependencies.
- `cd web && npm run dev|build|preview|lint`: Vite dev server, production build, preview, and ESLint.
- `cd api && uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload`: run API directly.

## Coding Style & Naming Conventions
- Python is formatted with Black (line length 100) and linted with Ruff. Run `uv sync --extra dev` to install dev tools, then `ruff` or `black` as needed.
- TypeScript/Vue uses ESLint (`web/eslint.config.js`). Run `npm run lint` before PRs.
- Naming: Python modules `snake_case`, classes `PascalCase`, functions `snake_case`. Vue components use `PascalCase` filenames (for example `MainLayout.vue`).

## Testing Guidelines
- Backend tests live in `api/tests/` and follow `test_*.py` naming.
- Run tests with `cd api && uv run python -m pytest -q` (install dev deps first). There are no frontend tests yet.

## Commit & Pull Request Guidelines
- Git history shows short messages like `update` and occasional Chinese fixes. Prefer concise, descriptive, imperative summaries (for example `fix: handle empty embeddings`).
- PRs should include: a clear description, related issue links, and testing notes. Add screenshots or short clips for UI changes.

## Configuration & Data Safety
- API runtime config uses `api/.env`; copy from `api/.env.example` if missing.
- Database backups use `scripts/backup/backup_db.*` and write to `api/sql/`.

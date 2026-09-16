"""
运行时目录解析。

优先使用显式环境变量，其次回退到各平台推荐的用户目录。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "RAG Workbench"
APP_SLUG = "rag-workbench"


def _expand_path(raw_path: str) -> Path:
    return Path(raw_path).expanduser().resolve()


def _platform_data_dir() -> Path:
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / APP_NAME
    if sys.platform == "win32":
        base = Path(os.getenv("APPDATA", home / "AppData" / "Roaming"))
        return base / APP_NAME
    base = Path(os.getenv("XDG_DATA_HOME", home / ".local" / "share"))
    return base / APP_SLUG


def _platform_cache_dir() -> Path:
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Caches" / APP_NAME
    if sys.platform == "win32":
        base = Path(os.getenv("LOCALAPPDATA", home / "AppData" / "Local"))
        return base / APP_NAME / "Cache"
    base = Path(os.getenv("XDG_CACHE_HOME", home / ".cache"))
    return base / APP_SLUG


def _platform_log_dir() -> Path:
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Logs" / APP_NAME
    if sys.platform == "win32":
        base = Path(os.getenv("LOCALAPPDATA", home / "AppData" / "Local"))
        return base / APP_NAME / "Logs"
    base = Path(os.getenv("XDG_STATE_HOME", home / ".local" / "state"))
    return base / APP_SLUG


def _resolve_root(env_name: str, default_factory) -> Path:
    configured = os.getenv(env_name)
    if configured:
        return _expand_path(configured)
    return default_factory()


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


RUNTIME_DATA_ROOT = ensure_dir(_resolve_root("RAGWB_DATA_DIR", _platform_data_dir))
RUNTIME_CACHE_ROOT = ensure_dir(_resolve_root("RAGWB_CACHE_DIR", _platform_cache_dir))
RUNTIME_LOG_ROOT = ensure_dir(_resolve_root("RAGWB_LOG_DIR", _platform_log_dir))

COLLECTION_META_DIR = ensure_dir(RUNTIME_DATA_ROOT / "collection_meta")
DB_DIR = ensure_dir(RUNTIME_DATA_ROOT / "db")
DOCS_DIR = ensure_dir(RUNTIME_DATA_ROOT / "docs")
SPARSE_ENCODER_DIR = ensure_dir(RUNTIME_DATA_ROOT / "sparse_encoders")

TEMP_DIR = ensure_dir(RUNTIME_CACHE_ROOT / "temp")
TOKENIZER_CACHE_ROOT = ensure_dir(RUNTIME_CACHE_ROOT / "tokenizer")

ORIGINAL_DOCUMENT_DIR = ensure_dir(TEMP_DIR / "original_document")
LOAD_DIR = ensure_dir(TEMP_DIR / "loaded_document")
CHUNK_DIR = ensure_dir(TEMP_DIR / "chunked_document")
EMBED_DIR = ensure_dir(TEMP_DIR / "embedded_document")
STORE_LOG_DIR = ensure_dir(TEMP_DIR / "vector_store_logs")
PIPELINE_JOB_DIR = ensure_dir(TEMP_DIR / "pipeline_jobs")

LOG_DIR = ensure_dir(RUNTIME_LOG_ROOT / "api")
SCRIPT_LOG_DIR = ensure_dir(RUNTIME_LOG_ROOT / "scripts")

"""运行时目录解析 — 委托给 lite_model_layer.utils.runtime_paths。"""
from lite_model_layer.utils.runtime_paths import *  # noqa: F401, F403
from lite_model_layer.utils.runtime_paths import (
    APP_NAME, APP_SLUG, RUNTIME_DATA_ROOT, RUNTIME_CACHE_ROOT, RUNTIME_LOG_ROOT,
    COLLECTION_META_DIR, DB_DIR, DOCS_DIR, TEMP_DIR, TOKENIZER_CACHE_ROOT,
    ORIGINAL_DOCUMENT_DIR, LOAD_DIR, CHUNK_DIR, EMBED_DIR, STORE_LOG_DIR,
    LOG_DIR, SCRIPT_LOG_DIR, ensure_dir,
)

"""
Token 计算工具 (lite_data_hub standalone version)
轻量化版本：移除 FastAPI/SQLModel 依赖，保留核心 tokenizer 逻辑。
"""
import logging
import os
import threading
from pathlib import Path
from typing import Optional, Union

logger = logging.getLogger(__name__)

# Tokenizer 缓存
_tokenizer_cache: dict = {}
_cache_lock = threading.Lock()

DEFAULT_TOKENIZER_PATH = "Alibaba-NLP/gte-multilingual-base"
TOKENIZER_CACHE_DIR = os.getenv("TOKENIZER_CACHE_DIR", str(Path.home() / ".cache" / "ragwb" / "tokenizers"))
TOKENIZER_OFFLINE_MODE = os.getenv("TOKENIZER_OFFLINE_MODE", "false").lower() == "true"
TOKENIZER_AUTO_DOWNLOAD = os.getenv("TOKENIZER_AUTO_DOWNLOAD", "true").lower() == "true"
SPECIAL_TIKTOKEN_ENCODINGS = {"cl100k_base", "o200k_base", "p50k_base", "r50k_base"}


def _get_cached_tokenizer_dir(tokenizer_path: str) -> Path:
    return Path(TOKENIZER_CACHE_DIR) / tokenizer_path.replace("/", "_")


def _resolve_local_tokenizer_dir(tokenizer_path: str) -> Path:
    candidate = Path(tokenizer_path).expanduser()
    if candidate.exists():
        return candidate.resolve()
    return _get_cached_tokenizer_dir(tokenizer_path)


def _is_special_tiktoken_encoding(tokenizer_path: Optional[str]) -> bool:
    return bool(tokenizer_path and tokenizer_path in SPECIAL_TIKTOKEN_ENCODINGS)


def is_tokenizer_cached(local_path: Path) -> bool:
    required_files = ["tokenizer_config.json"]
    optional_files = ["tokenizer.json", "config.json", "vocab.txt", "merges.txt", "tokenizer.model"]
    return all((local_path / f).exists() for f in required_files) and any(
        (local_path / f).exists() for f in optional_files
    )


def _get_tiktoken_encoding(encoding_name: str = "cl100k_base"):
    if not hasattr(_get_tiktoken_encoding, "_cache"):
        _get_tiktoken_encoding._cache = {}
    cache = _get_tiktoken_encoding._cache
    if encoding_name not in cache:
        try:
            import tiktoken
            cache[encoding_name] = tiktoken.get_encoding(encoding_name)
        except Exception:
            cache[encoding_name] = None
    return cache[encoding_name]


def _try_load_tokenizer(tokenizer_path: str, trust_remote_code: bool) -> Optional[object]:
    local_path = _resolve_local_tokenizer_dir(tokenizer_path)

    if is_tokenizer_cached(local_path):
        try:
            from transformers import AutoTokenizer
            return AutoTokenizer.from_pretrained(
                str(local_path), trust_remote_code=trust_remote_code, local_files_only=True
            )
        except Exception as e:
            logger.debug("从本地缓存加载 tokenizer 失败: %s", e)

    if _is_special_tiktoken_encoding(tokenizer_path):
        return None

    return None


def get_tokenizer(tokenizer_path: Optional[str] = None, trust_remote_code: bool = True) -> Optional[object]:
    if tokenizer_path is None:
        tokenizer_path = DEFAULT_TOKENIZER_PATH

    with _cache_lock:
        if tokenizer_path not in _tokenizer_cache:
            _tokenizer_cache[tokenizer_path] = _try_load_tokenizer(tokenizer_path, trust_remote_code)
        return _tokenizer_cache[tokenizer_path]


def count_tokens(
    text: str,
    tokenizer_path: Optional[str] = None,
    provider: Optional[str] = None,
    model_name: Optional[str] = None,
) -> int:
    if not text:
        return 0

    tokenizer = get_tokenizer(tokenizer_path)
    if tokenizer is not None:
        tokens = tokenizer.encode(text, add_special_tokens=False)
        return len(tokens)

    if _is_special_tiktoken_encoding(tokenizer_path):
        encoding = _get_tiktoken_encoding(tokenizer_path)
        if encoding is not None:
            return len(encoding.encode(text))

    encoding = _get_tiktoken_encoding()
    if encoding is not None:
        return len(encoding.encode(text))

    return max(1, int(len(text) / 2))


def truncate_by_tokens(
    text: str,
    max_tokens: int,
    tokenizer_path: Optional[str] = None,
    provider: Optional[str] = None,
    model_name: Optional[str] = None,
) -> str:
    if not text:
        return text

    tokenizer = get_tokenizer(tokenizer_path)
    if tokenizer is not None:
        tokens = tokenizer.encode(text, add_special_tokens=False)
        if len(tokens) <= max_tokens:
            return text
        truncated_tokens = tokens[:max_tokens]
        return tokenizer.decode(truncated_tokens, skip_special_tokens=False)

    if _is_special_tiktoken_encoding(tokenizer_path):
        encoding = _get_tiktoken_encoding(tokenizer_path)
        if encoding is not None:
            tokens = encoding.encode(text)
            if len(tokens) <= max_tokens:
                return text
            return encoding.decode(tokens[:max_tokens])
        return text[:max_tokens * 2]

    encoding = _get_tiktoken_encoding()
    if encoding is not None:
        tokens = encoding.encode(text)
        if len(tokens) <= max_tokens:
            return text
        return encoding.decode(tokens[:max_tokens])

    return text[:max_tokens * 2]

"""
Token 计算工具
使用实际的 tokenizer 实现准确的 token 数量计算

支持基于模型词表的准确 token 计算，通过缓存机制避免重复加载 tokenizer
支持本地缓存优先加载策略
"""

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from src.core.logging import setup_logger
from src.core.runtime_paths import TOKENIZER_CACHE_ROOT

logger = setup_logger(__name__)

# Tokenizer 缓存字典，避免重复加载同一模型的 tokenizer
_tokenizer_cache: dict[str, Union[any, any]] = {}
# 缓存锁，确保线程安全
_cache_lock = threading.Lock()

# 默认的 tokenizer 路径（用于没有指定模型时的回退）
DEFAULT_TOKENIZER_PATH = "Alibaba-NLP/gte-multilingual-base"

# Tokenizer 本地化配置（默认存储在系统缓存目录）
TOKENIZER_CACHE_DIR = os.getenv("TOKENIZER_CACHE_DIR", str(TOKENIZER_CACHE_ROOT))
TOKENIZER_OFFLINE_MODE = os.getenv("TOKENIZER_OFFLINE_MODE", "false").lower() == "true"
TOKENIZER_AUTO_DOWNLOAD = os.getenv("TOKENIZER_AUTO_DOWNLOAD", "true").lower() == "true"
TOKENIZER_INDEX_FILE = Path(TOKENIZER_CACHE_DIR) / "models.json"
DEFAULT_HF_ENDPOINT = "https://huggingface.co"
TOKENIZER_FALLBACK_ENDPOINT = os.getenv("TOKENIZER_FALLBACK_ENDPOINT", DEFAULT_HF_ENDPOINT)
SPECIAL_TIKTOKEN_ENCODINGS = {"cl100k_base", "o200k_base", "p50k_base", "r50k_base"}
TOKENIZER_DOWNLOAD_PATTERNS = [
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "config.json",
    "vocab.json",
    "vocab.txt",
    "merges.txt",
    "tokenizer.model",
    "sentencepiece.bpe.model",
]

# 索引文件锁，确保文件操作的线程安全
_index_lock = threading.Lock()


def _configure_hf_runtime(endpoint: str) -> None:
    """设置 HuggingFace Hub 运行时环境变量。"""
    os.environ["HF_ENDPOINT"] = endpoint
    os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "3")
    os.environ.setdefault("HF_HUB_OFFLINE", "1" if TOKENIZER_OFFLINE_MODE else "0")


def _get_download_endpoints() -> list[str]:
    """返回 tokenizer 下载时使用的 endpoint 列表，默认官方源优先。"""
    primary = os.getenv("HF_ENDPOINT") or os.getenv("HF_MIRROR") or DEFAULT_HF_ENDPOINT
    fallback = os.getenv("TOKENIZER_FALLBACK_ENDPOINT", TOKENIZER_FALLBACK_ENDPOINT)
    endpoints: list[str] = []

    for endpoint in (primary, fallback):
        endpoint = endpoint.rstrip("/")
        if endpoint and endpoint not in endpoints:
            endpoints.append(endpoint)

    return endpoints


def _get_tiktoken_encoding(encoding_name: str = "cl100k_base"):
    """获取指定的 tiktoken 编码器（线程安全，带缓存）。"""
    if not hasattr(_get_tiktoken_encoding, "_cache"):
        _get_tiktoken_encoding._cache = {}

    cache = _get_tiktoken_encoding._cache
    if encoding_name not in cache:
        try:
            import tiktoken
            cache[encoding_name] = tiktoken.get_encoding(encoding_name)
            logger.debug(
                "Tokenizer 已加载: method=tiktoken_fallback tokenizer=%s",
                encoding_name,
            )
        except Exception:
            cache[encoding_name] = None

    return cache[encoding_name]


def _is_special_tiktoken_encoding(tokenizer_path: Optional[str]) -> bool:
    return bool(tokenizer_path and tokenizer_path in SPECIAL_TIKTOKEN_ENCODINGS)


def _get_cached_tokenizer_dir(tokenizer_path: str) -> Path:
    return Path(TOKENIZER_CACHE_DIR) / tokenizer_path.replace("/", "_")


def _resolve_local_tokenizer_dir(tokenizer_path: str) -> Path:
    candidate = Path(tokenizer_path).expanduser()
    if candidate.exists():
        return candidate.resolve()
    return get_local_tokenizer_path(tokenizer_path)


# LLM Tokenizer 映射表
# 根据 provider 和 model_name 选择合适的 tokenizer
LLM_TOKENIZER_MAPPING = {
    # 通义千问 - 兼容 OpenAI API，优先使用本地 cl100k_base 避免网络请求
    "alibaba": {
        "default": "cl100k_base",
        "qwen": "cl100k_base",
        "qwq": "cl100k_base",
        "text-embedding": "cl100k_base",
    },
    # DeepSeek - 兼容 OpenAI API，使用 cl100k_base
    "deepseek": {
        "default": "cl100k_base",
    },
    # 字节豆包 - 兼容 OpenAI API，使用 cl100k_base
    "bytedance": {
        "default": "cl100k_base",
        "doubao": "cl100k_base",
    },
    # OpenAI - 使用 cl100k_base
    "openai": {
        "default": "cl100k_base",
        "gpt-4": "cl100k_base",
        "gpt-3.5": "cl100k_base",
    },
    # 智谱 AI - 使用 GLM tokenizer
    "zhipuai": {
        "default": "THUDM/glm-4-9b-chat",
        "glm-4": "THUDM/glm-4-9b-chat",
        "glm-3": "THUDM/chatglm3-6b",
    },
}


def get_llm_tokenizer_path(provider: str, model_name: str) -> str:
    """
    根据 LLM 的 provider 和 model_name 获取对应的 tokenizer 路径

    Args:
        provider: 厂商标识（如 alibaba, deepseek, zhipuai）
        model_name: 模型名称（如 qwen-max, deepseek-chat, glm-4）

    Returns:
        str: tokenizer 路径或编码器名称

    Examples:
        >>> get_llm_tokenizer_path("alibaba", "qwen-max")
        "cl100k_base"

        >>> get_llm_tokenizer_path("zhipuai", "glm-4")
        "THUDM/glm-4-9b-chat"
    """
    provider_lower = provider.lower()

    # 从映射表中查找
    if provider_lower in LLM_TOKENIZER_MAPPING:
        model_mappings = LLM_TOKENIZER_MAPPING[provider_lower]

        # 检查是否有特定的模型映射
        for key_pattern, tokenizer_path in model_mappings.items():
            if key_pattern != "default" and key_pattern in model_name.lower():
                return tokenizer_path

        # 使用默认值
        return model_mappings.get("default", "cl100k_base")

    # 默认使用 cl100k_base（兼容大多数 OpenAI 兼容的 API）
    return "cl100k_base"


def get_local_tokenizer_path(hf_model_name: str) -> Path:
    """
    将 HuggingFace 模型名转换为本地存储路径

    Args:
        hf_model_name: HuggingFace 模型名称（如 "Qwen/Qwen3-Embedding-8B"）

    Returns:
        Path: 本地存储路径

    Examples:
        >>> get_local_tokenizer_path("Qwen/Qwen3-Embedding-8B")
        Path("tokenizer/Qwen_Qwen3-Embedding-8B")

        >>> get_local_tokenizer_path("BAAI/bge-m3")
        Path("tokenizer/BAAI_bge-m3")
    """
    return _get_cached_tokenizer_dir(hf_model_name)


def is_tokenizer_cached(local_path: Path) -> bool:
    """
    检查本地是否已有该 tokenizer

    Args:
        local_path: 本地 tokenizer 路径

    Returns:
        bool: 是否已缓存
    """
    # 检查必要文件是否存在（tokenizer_config.json 是主要标志）
    required_files = ["tokenizer_config.json"]
    # 至少还需要一个其他 tokenizer 相关文件
    optional_files = ["tokenizer.json", "config.json", "vocab.txt", "merges.txt", "tokenizer.model"]
    return all((local_path / f).exists() for f in required_files) and any(
        (local_path / f).exists() for f in optional_files
    )


def load_tokenizer_index() -> dict:
    """
    加载 tokenizer 索引文件

    Returns:
        dict: 索引数据，如果文件不存在返回空字典
    """
    if not TOKENIZER_INDEX_FILE.exists():
        return {"tokenizers": {}, "version": "1.0.0"}

    try:
        with _index_lock:
            with open(TOKENIZER_INDEX_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {"tokenizers": {}, "version": "1.0.0"}


def save_tokenizer_index(index_data: dict) -> None:
    """
    保存 tokenizer 索引文件

    Args:
        index_data: 索引数据
    """
    index_data["updated_at"] = datetime.now().isoformat()

    try:
        with _index_lock:
            TOKENIZER_INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(TOKENIZER_INDEX_FILE, "w", encoding="utf-8") as f:
                json.dump(index_data, f, indent=2, ensure_ascii=False)
    except IOError:
        pass


def update_tokenizer_index(hf_model_name: str, local_path: Path, size_bytes: int = 0) -> None:
    """
    更新 tokenizer 索引

    Args:
        hf_model_name: HuggingFace 模型名称
        local_path: 本地存储路径
        size_bytes: 文件大小（字节）
    """
    index = load_tokenizer_index()

    index["tokenizers"][hf_model_name] = {
        "local_path": str(local_path.resolve()),
        "downloaded_at": datetime.now().isoformat(),
        "size_bytes": size_bytes,
        "status": "ready"
    }

    save_tokenizer_index(index)


def download_tokenizer(hf_model_name: str, force: bool = False) -> Optional[Path]:
    """
    从 HuggingFace 下载 tokenizer 到本地

    Args:
        hf_model_name: HuggingFace 模型名称
        force: 是否强制重新下载

    Returns:
        Path: 本地存储路径，下载失败返回 None
    """
    local_path = _resolve_local_tokenizer_dir(hf_model_name)

    # 如果已缓存且不强制下载，直接返回
    if not force and is_tokenizer_cached(local_path):
        return local_path

    # 离线模式不允许下载
    if TOKENIZER_OFFLINE_MODE:
        return None

    last_error: Optional[Exception] = None
    for endpoint in _get_download_endpoints():
        _configure_hf_runtime(endpoint)

        try:
            from huggingface_hub import snapshot_download

            local_path.mkdir(parents=True, exist_ok=True)

            snapshot_download(
                repo_id=hf_model_name,
                repo_type="model",
                local_dir=str(local_path),
                local_dir_use_symlinks=False,
                allow_patterns=TOKENIZER_DOWNLOAD_PATTERNS,
                force_download=force,
                endpoint=endpoint,
                etag_timeout=3,
            )

            if not is_tokenizer_cached(local_path):
                raise FileNotFoundError(
                    f"Tokenizer files incomplete after download from {endpoint}: {hf_model_name}"
                )

            size_bytes = sum(f.stat().st_size for f in local_path.rglob("*") if f.is_file())
            update_tokenizer_index(hf_model_name, local_path, size_bytes)
            return local_path
        except Exception as exc:
            last_error = exc
            logger.warning(
                "下载 tokenizer 失败: repo=%s endpoint=%s error=%s",
                hf_model_name,
                endpoint,
                exc,
            )

    if local_path.exists() and not any(local_path.iterdir()):
        local_path.rmdir()

    if last_error:
        logger.error("Tokenizer 下载最终失败: repo=%s error=%s", hf_model_name, last_error)

    return None


def get_tokenizer(tokenizer_path: Optional[str] = None, trust_remote_code: bool = True) -> Optional[any]:
    """
    获取指定的 tokenizer 实例（带缓存）
    优先从本地加载，本地不存在则从 HuggingFace 下载并缓存
    所有途径均失败时返回 None（调用方应回退到字符估算）

    Args:
        tokenizer_path: tokenizer 的模型路径或 HuggingFace 模型名称
                      如果为 None，使用默认的 tokenizer
        trust_remote_code: 是否信任远程代码（用于支持自定义分词逻辑）

    Returns:
        AutoTokenizer | None: tokenizer 实例，加载失败返回 None
    """
    if tokenizer_path is None:
        tokenizer_path = DEFAULT_TOKENIZER_PATH

    # 检查缓存
    with _cache_lock:
        if tokenizer_path not in _tokenizer_cache:
            loaded = _try_load_tokenizer(tokenizer_path, trust_remote_code)
            _tokenizer_cache[tokenizer_path] = loaded

        return _tokenizer_cache[tokenizer_path]


def _try_load_tokenizer(tokenizer_path: str, trust_remote_code: bool) -> Optional[any]:
    """尝试各种途径加载 tokenizer，全部失败返回 None"""
    local_path = _resolve_local_tokenizer_dir(tokenizer_path)

    # 1. 本地缓存（最快）
    if is_tokenizer_cached(local_path):
        try:
            from transformers import AutoTokenizer

            tokenizer = AutoTokenizer.from_pretrained(
                str(local_path), trust_remote_code=trust_remote_code, local_files_only=True
            )
            logger.debug(
                "Tokenizer 已加载: method=local_cache tokenizer=%s local_path=%s",
                tokenizer_path,
                local_path,
            )
            return tokenizer
        except Exception as e:
            logger.debug(f"从本地缓存加载 tokenizer 失败: {e}")

    # 特殊 tiktoken 编码不走下载，仅在没有本地缓存时回退到 tiktoken
    if _is_special_tiktoken_encoding(tokenizer_path):
        return None

    # 2. 下载到本地（如果允许）
    if TOKENIZER_AUTO_DOWNLOAD and not TOKENIZER_OFFLINE_MODE:
        try:
            downloaded_path = download_tokenizer(tokenizer_path)
            if downloaded_path and is_tokenizer_cached(downloaded_path):
                from transformers import AutoTokenizer

                tokenizer = AutoTokenizer.from_pretrained(
                    str(downloaded_path), trust_remote_code=trust_remote_code, local_files_only=True
                )
                logger.debug(
                    "Tokenizer 已加载: method=downloaded_local_cache tokenizer=%s local_path=%s",
                    tokenizer_path,
                    downloaded_path,
                )
                return tokenizer
        except Exception as e:
            logger.warning(f"下载 Tokenizer {tokenizer_path} 失败，将降级处理: {e}")

    return None


def count_tokens(
    text: str,
    tokenizer_path: Optional[str] = None,
    provider: Optional[str] = None,
    model_name: Optional[str] = None,
) -> int:
    """
    计算文本的准确 token 数量

    使用指定的 tokenizer 对文本进行编码，返回准确的 token 数量。

    Args:
        text: 待计算的文本
        tokenizer_path: tokenizer 的模型路径或 HuggingFace 模型名称
                       如果为 None，使用默认的 tokenizer
        provider: 厂商标识（保留参数，可用于从数据库获取 tokenizer_path）
        model_name: 模型名称（保留参数，可用于从数据库获取 tokenizer_path）

    Returns:
        int: 准确的 token 数量

    Examples:
        >>> count_tokens("Hello, world!")
        3

        >>> count_tokens("你好，世界！")
        5

        >>> # 使用指定的 tokenizer
        >>> count_tokens("这是文本", tokenizer_path="Alibaba-NLP/gte-multilingual-base")
    """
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

    # tokenizer 不可用，使用 tiktoken cl100k_base 作为高精度 fallback
    encoding = _get_tiktoken_encoding()
    if encoding is not None:
        return len(encoding.encode(text))

    return max(1, int(len(text) / 2))


def count_llm_tokens(
    text: str,
    provider: str,
    model_name: str,
) -> int:
    """
    计算 LLM 输入的准确 token 数量

    根据 LLM 的 provider 和 model_name 自动选择合适的 tokenizer 进行计算。

    Args:
        text: 待计算的文本
        provider: 厂商标识（如 alibaba, deepseek, zhipuai）
        model_name: 模型名称（如 qwen-max, deepseek-chat, glm-4）

    Returns:
        int: 准确的 token 数量

    Examples:
        >>> count_llm_tokens("Hello, world!", "alibaba", "qwen-max")
        3

        >>> count_llm_tokens("你好，世界！", "zhipuai", "glm-4")
        5
    """
    if not text:
        return 0

    # 获取对应的 tokenizer 路径
    tokenizer_path = get_llm_tokenizer_path(provider, model_name)

    try:
        tokenizer = get_tokenizer(tokenizer_path)
        if tokenizer is not None:
            tokens = tokenizer.encode(text, add_special_tokens=False)
            return len(tokens)
    except Exception:
        pass

    if _is_special_tiktoken_encoding(tokenizer_path):
        encoding = _get_tiktoken_encoding(tokenizer_path)
        if encoding is not None:
            return len(encoding.encode(text))
        return int(len(text) / 2)

    # transformers tokenizer 也不可用，回退到 tiktoken
    encoding = _get_tiktoken_encoding()
    if encoding is not None:
        return len(encoding.encode(text))

    return int(len(text) / 1.5)


def truncate_by_tokens(
    text: str,
    max_tokens: int,
    tokenizer_path: Optional[str] = None,
    provider: Optional[str] = None,
    model_name: Optional[str] = None,
) -> str:
    """
    按 token 数量截断文本

    Args:
        text: 待截断的文本
        max_tokens: 最大 token 数量
        tokenizer_path: tokenizer 的模型路径或 HuggingFace 模型名称
        provider: 厂商标识（保留参数，可用于从数据库获取 tokenizer_path）
        model_name: 模型名称（保留参数，可用于从数据库获取 tokenizer_path）

    Returns:
        str: 截断后的文本

    Examples:
        >>> text = "这是一段很长的文本..." * 100
        >>> truncated = truncate_by_tokens(text, max_tokens=100)
        >>> count_tokens(truncated) <= 100
        True
    """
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

    # tokenizer 不可用，使用 tiktoken cl100k_base 作为 fallback
    encoding = _get_tiktoken_encoding()
    if encoding is not None:
        tokens = encoding.encode(text)
        if len(tokens) <= max_tokens:
            return text
        return encoding.decode(tokens[:max_tokens])

    return text[:max_tokens * 2]

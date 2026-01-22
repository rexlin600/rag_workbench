"""
Token 计算工具
使用实际的 tokenizer 实现准确的 token 数量计算

支持基于模型词表的准确 token 计算，通过缓存机制避免重复加载 tokenizer
"""

import threading
from typing import Optional

from transformers import AutoTokenizer


# Tokenizer 缓存字典，避免重复加载同一模型的 tokenizer
_tokenizer_cache: dict[str, AutoTokenizer] = {}
# 缓存锁，确保线程安全
_cache_lock = threading.Lock()

# 默认的 tokenizer 路径（用于没有指定模型时的回退）
DEFAULT_TOKENIZER_PATH = "Alibaba-NLP/gte-multilingual-base"


def get_tokenizer(tokenizer_path: Optional[str] = None, trust_remote_code: bool = True) -> AutoTokenizer:
    """
    获取指定的 tokenizer 实例（带缓存）

    Args:
        tokenizer_path: tokenizer 的模型路径或 HuggingFace 模型名称
                      如果为 None，使用默认的 tokenizer
        trust_remote_code: 是否信任远程代码（用于支持自定义分词逻辑）

    Returns:
        AutoTokenizer: tokenizer 实例
    """
    if tokenizer_path is None:
        tokenizer_path = DEFAULT_TOKENIZER_PATH

    # 检查缓存
    with _cache_lock:
        if tokenizer_path not in _tokenizer_cache:
            _tokenizer_cache[tokenizer_path] = AutoTokenizer.from_pretrained(
                tokenizer_path, trust_remote_code=trust_remote_code
            )
        return _tokenizer_cache[tokenizer_path]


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
    tokens = tokenizer.encode(text, add_special_tokens=False)
    return len(tokens)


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
    tokens = tokenizer.encode(text, add_special_tokens=False)

    if len(tokens) <= max_tokens:
        return text

    # 截断到最大 token 数量
    truncated_tokens = tokens[:max_tokens]
    truncated_text = tokenizer.decode(truncated_tokens, skip_special_tokens=False)

    return truncated_text

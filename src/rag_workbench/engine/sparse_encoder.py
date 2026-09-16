"""稀疏向量编码：DashVector 用 DashText BM25；锚点选词仍用 jieba。

DashVector 无服务端 BM25 Function，官方做法是客户端 DashText 分侧编码：
  - 入库：encode_documents → Doc.sparse_vector
  - 查询：encode_queries → query(sparse_vector=...)
集合须 metric=dotproduct，点积即 BM25 分。

Milvus 2.5+ 使用服务端 BM25 Function，不经过本模块的 DashText 路径。

`encode_sparse_tf` 仅为 legacy / 单测保留，DashVector 生产路径不得再调用。
`pick_quota_terms` 只做查询锚点启发式选词，不依赖 BM25 向量。

DashText 默认模型（~81MB）首次从 DASHTEXT_BM25_MODEL_URL 下载，
随后缓存到 RAGWB_DATA_DIR/sparse_encoders/bm25_zh_default.json。
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
from pathlib import Path
from typing import Dict, List, Optional, Protocol, runtime_checkable

import jieba

logger = logging.getLogger(__name__)

VOCAB_SIZE = 2 ** 20

_WORD_RE = re.compile(r"\w+", re.UNICODE)

_LOW_INFO_TOKENS = frozenset({
    "的", "了", "是", "在", "就", "都", "也", "而", "但", "却", "又", "还", "并",
    "如何", "怎么", "怎样", "为什么", "为何", "什么", "哪", "哪里", "哪个", "谁",
    "吗", "呢", "啊", "呀", "吧", "嘛", "哦", "呗",
    "这", "那", "这个", "那个", "一个", "这些", "那些",
    "他", "她", "它", "我", "你", "我们", "你们", "他们", "咱们",
    "对", "把", "被", "给", "让", "跟", "向", "从", "到", "被",
})

DASHTEXT_ENCODER_ID = "dashtext"
DASHTEXT_ENCODER_VERSION = "default"

DEFAULT_DASHTEXT_BM25_MODEL_URL = (
    "https://dashvector-data.oss-cn-beijing.aliyuncs.com/public/sparsevector/bm25_zh_default.json"
)
DASHTEXT_CACHE_FILENAME = "bm25_zh_default.json"

_dashtext_lock = threading.Lock()
_dashtext_encoder: Optional["DashTextSparseEncoder"] = None


@runtime_checkable
class SparseEncoder(Protocol):
    """客户端稀疏编码器：文档侧与查询侧必须分接口。"""

    @property
    def encoder_id(self) -> str: ...

    @property
    def encoder_version(self) -> str: ...

    def encode_document(self, text: str) -> Dict[int, float]: ...

    def encode_query(self, text: str) -> Dict[int, float]: ...


def _hash_token(token: str) -> int:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % VOCAB_SIZE


def _tokenize(text: str) -> List[str]:
    return [
        t for t in (tok.lower() for tok in jieba.lcut(text, cut_all=False))
        if _WORD_RE.fullmatch(t)
    ]


def encode_sparse_tf(text: str) -> Dict[int, float]:
    """Legacy：L1 归一化纯 TF（无 IDF）。仅测试 / 紧急回滚；生产 DashVector 勿用。"""
    if not text:
        return {}
    tokens = _tokenize(text)
    if not tokens:
        return {}
    tf: Dict[int, float] = {}
    for t in tokens:
        idx = _hash_token(t)
        tf[idx] = tf.get(idx, 0.0) + 1.0
    total = sum(tf.values())
    return {k: v / total for k, v in tf.items()}


def pick_quota_terms(
    original_text: str,
    rewritten_text: str | None = None,
    max_terms: int = 2,
) -> list[str]:
    """从查询中确定性选择锚点，供稀疏配额逐词召回。"""
    if max_terms <= 0 or not original_text.strip():
        return []
    original = [
        token for token in _tokenize(original_text)
        if len(token) > 1 and token not in _LOW_INFO_TOKENS
    ]
    rewritten = {
        token for token in _tokenize(rewritten_text or "")
        if len(token) > 1 and token not in _LOW_INFO_TOKENS
    }
    unique = list(dict.fromkeys(original))
    positions = {token: index for index, token in enumerate(unique)}
    return sorted(
        unique,
        key=lambda token: (
            0 if token in rewritten else 1,
            -len(token),
            positions[token],
        ),
    )[:max_terms]


def _normalize_sparse(raw) -> Dict[int, float]:
    """将 DashText 返回值统一为 dict[int, float]。"""
    if raw is None:
        return {}
    if isinstance(raw, list):
        raw = raw[0] if raw else {}
    if not isinstance(raw, dict):
        return {}
    out: Dict[int, float] = {}
    for k, v in raw.items():
        try:
            out[int(k)] = float(v)
        except (TypeError, ValueError):
            continue
    return out


def _dashtext_model_source() -> str:
    """读取 .env 中的模型地址；空值回退官方 OSS。"""
    try:
        from rag_workbench.core.config import DASHTEXT_BM25_MODEL_URL
        configured = (DASHTEXT_BM25_MODEL_URL or "").strip()
    except Exception:
        configured = (os.getenv("DASHTEXT_BM25_MODEL_URL") or "").strip()
    return configured or DEFAULT_DASHTEXT_BM25_MODEL_URL


def dashtext_cache_path() -> Path:
    """本地缓存路径：RAGWB_DATA_DIR/sparse_encoders/bm25_zh_default.json。"""
    from rag_workbench.utils.runtime_paths_util import SPARSE_ENCODER_DIR
    return SPARSE_ENCODER_DIR / DASHTEXT_CACHE_FILENAME


def _is_usable_local_model(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def load_dashtext_vector_encoder(
    *,
    source: str | None = None,
    cache_path: Path | None = None,
):
    """加载 DashText SparseVectorEncoder：优先本地缓存，未命中则从 source 拉取并落盘。

    Args:
        source: URL 或本地文件路径；默认读 DASHTEXT_BM25_MODEL_URL。
        cache_path: 缓存文件路径；默认 RAGWB_DATA_DIR/sparse_encoders/...。
    """
    from dashtext import SparseVectorEncoder

    source = (source or _dashtext_model_source()).strip()
    cache = Path(cache_path) if cache_path is not None else dashtext_cache_path()
    encoder = SparseVectorEncoder()

    if _is_usable_local_model(cache):
        logger.info("[稀疏编码] 从本地缓存加载 DashText BM25 path=%s", cache)
        encoder.load(str(cache))
        return encoder

    is_remote = source.startswith(("http://", "https://"))
    source_path = Path(source).expanduser() if not is_remote else None

    if source_path is not None and _is_usable_local_model(source_path):
        logger.info("[稀疏编码] 从本地路径加载 DashText BM25 path=%s", source_path)
        encoder.load(str(source_path.resolve()))
        already_at_cache = source_path.resolve() == cache.resolve()
    else:
        logger.info(
            "[稀疏编码] 首次下载 DashText BM25（约 81MB）source=%s → cache=%s",
            source, cache,
        )
        encoder.load(source)
        already_at_cache = False

    if already_at_cache:
        return encoder

    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        encoder.dump(str(cache))
        size_mb = cache.stat().st_size / (1024 * 1024)
        logger.info("[稀疏编码] 已缓存 DashText BM25 → %s (%.1f MB)", cache, size_mb)
    except Exception as exc:
        logger.warning(
            "[稀疏编码] 写入本地缓存失败 path=%s 错误=%s（仍可继续使用内存模型）",
            cache, exc,
        )

    return encoder


class DashTextSparseEncoder:
    """阿里云 DashText BM25 稀疏编码器（内置中文 Wiki + Jieba，带本地缓存）。"""

    def __init__(self, inner=None):
        if inner is None:
            inner = load_dashtext_vector_encoder()
        self._inner = inner

    @property
    def encoder_id(self) -> str:
        return DASHTEXT_ENCODER_ID

    @property
    def encoder_version(self) -> str:
        return DASHTEXT_ENCODER_VERSION

    def encode_document(self, text: str) -> Dict[int, float]:
        if not text or not str(text).strip():
            return {}
        return _normalize_sparse(self._inner.encode_documents(text))

    def encode_query(self, text: str) -> Dict[int, float]:
        if not text or not str(text).strip():
            return {}
        return _normalize_sparse(self._inner.encode_queries(text))


class LegacyTfSparseEncoder:
    """Legacy 纯 TF；文档/查询同编码（非真 BM25）。"""

    @property
    def encoder_id(self) -> str:
        return "legacy_tf"

    @property
    def encoder_version(self) -> str:
        return "tf-l1"

    def encode_document(self, text: str) -> Dict[int, float]:
        return encode_sparse_tf(text)

    def encode_query(self, text: str) -> Dict[int, float]:
        return encode_sparse_tf(text)


def reset_dashvector_sparse_encoder() -> None:
    """测试用：清空进程内单例。"""
    global _dashtext_encoder
    with _dashtext_lock:
        _dashtext_encoder = None


def get_dashvector_sparse_encoder() -> SparseEncoder:
    """进程内单例 DashText 编码器（懒加载，避免拖慢非 DashVector 启动）。"""
    global _dashtext_encoder
    if _dashtext_encoder is not None:
        return _dashtext_encoder
    with _dashtext_lock:
        if _dashtext_encoder is None:
            logger.info(
                "[稀疏编码] 初始化 DashText BM25 encoder_id=%s version=%s",
                DASHTEXT_ENCODER_ID, DASHTEXT_ENCODER_VERSION,
            )
            _dashtext_encoder = DashTextSparseEncoder()
        return _dashtext_encoder

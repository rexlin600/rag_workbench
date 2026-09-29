"""文档/内容身份工具（G1 收口 P0-16）。

- `derive_doc_id(source_identity)`：稳定文档标识，同源文档跨导入保持同一个 doc_id；
  改名/改路径 → doc_id 变化（视为新文档，与 flexible-graphrag 一致）。
- `content_hash_of_texts(texts)`：与 `content_hash_of_chunk_artifact` 同口径的内容哈希，
  用于切块产物变更检测（不含 metadata，时间戳变化不触发重抽）。
"""
from __future__ import annotations

import hashlib
import unicodedata
from typing import Iterable


def normalize_identity(raw: str) -> str:
    """文档身份归一化：NFKC（全角→半角）+ 去首尾空白 + 小写。"""
    return unicodedata.normalize("NFKC", str(raw or "").strip()).lower()


def derive_doc_id(source_identity: str) -> str:
    """稳定 doc_id = sha1(normalized source identity)[:32]。

    source_identity 一般是原始文件路径（保证跨导入稳定；同名不同路径不串）。
    """
    return hashlib.sha1(normalize_identity(source_identity).encode("utf-8")).hexdigest()[:32]


def content_hash_of_texts(texts: Iterable[str]) -> str:
    """sha256(内容序列，NUL 分隔)[:32]，与切块产物 content_hash 同口径。"""
    h = hashlib.sha256()
    for t in texts:
        h.update(str(t or "").encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()[:32]

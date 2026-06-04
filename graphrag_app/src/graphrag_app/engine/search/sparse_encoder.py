"""稀疏向量编码器：将文本映射为词槽 TF 向量。

适用范围：
    - DashVector 等需要客户端预计算稀疏向量的向量库（入库 + 查询双端共用）。
    - Milvus 2.5+ 使用服务端 BM25 Function 自动分词，不依赖本编码器。

设计约束：
    - 使用 hashlib.blake2b 做词槽哈希，跨进程/重启确定可重现，避免 Python
      hash() 受 PYTHONHASHSEED 影响导致入库与查询哈希错位。
    - 中英文混合分词依赖 jieba：纯 `\\w+` 正则对 CJK 文本会把整段中文当作单一
      token，本项目以小说为重点场景，必须显式分词。
    - 仅做 TF 频次 + L1 归一化，未做 IDF / 文档长度归一，函数命名故意避开
      "BM25" 防止误导；真正的 BM25 由 Milvus 服务端 Function 提供。

同步要求：
    - doc_studio/.../engine/sparse_encoder.py 必须保持算法完全一致，
      任何 VOCAB_SIZE / 哈希函数 / 分词规则的修改都必须两边同步，否则查询端命中率为零。
"""
from __future__ import annotations

import hashlib
import re
from typing import Dict, List

import jieba

# 约 1M 词槽，碰撞率 < 1%；与 doc_studio 入库端保持一致，禁止单方面修改
VOCAB_SIZE = 2 ** 20

_WORD_RE = re.compile(r"\w+", re.UNICODE)

# 关闭 jieba 默认 INFO 日志，避免每次首次调用打印词典加载提示
jieba.setLogLevel("ERROR")


def _hash_token(token: str) -> int:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % VOCAB_SIZE


def _tokenize(text: str) -> List[str]:
    """jieba 切分后只保留 \\w+ token 并 lower-case，过滤标点空白。"""
    return [
        t for t in (tok.lower() for tok in jieba.lcut(text, cut_all=False))
        if _WORD_RE.fullmatch(t)
    ]


def encode_sparse_tf(text: str) -> Dict[int, float]:
    """将文本编码为 L1 归一化的词频稀疏向量。

    Returns:
        Dict[词槽索引, 归一化频次]；空文本/无可识别 token 时返回空字典。
    """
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

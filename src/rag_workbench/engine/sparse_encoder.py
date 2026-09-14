"""稀疏向量编码器：将文本映射为词槽 TF 向量，并提供稀疏配额选词能力。

入库端实现，必须与 graphrag_app/.../engine/search/sparse_encoder.py 算法完全一致，
否则查询端命中率为零。修改 VOCAB_SIZE / 哈希函数 / 分词规则时两端必须同步更新。

仅用于 DashVector 一类需要客户端稀疏向量的向量库；Milvus 2.5+ 使用服务端 BM25
Function 自动生成稀疏向量，入库时无需调用本编码器。

中英文分词依赖 jieba：纯 `\\w+` 正则对 CJK 文本会把整段中文当作单一 token，
本项目以小说为重点场景，必须显式分词。

编码统一使用 encode_sparse_tf（纯 TF，L1 归一化），不读取集合级 DF/IDF 统计。
`pick_quota_terms` 只根据原始问题和改写问题确定性地选择查询锚点，召回结果的
相关性仍由下游精排判断。
"""
from __future__ import annotations

import hashlib
import re
from typing import Dict, List

import jieba

VOCAB_SIZE = 2 ** 20

_WORD_RE = re.compile(r"\w+", re.UNICODE)

# 查询锚点过滤词表：常见虚词、疑问词和代词信息量低，不适合作为独立召回锚点。
_LOW_INFO_TOKENS = frozenset({
    "的", "了", "是", "在", "就", "都", "也", "而", "但", "却", "又", "还", "并",
    "如何", "怎么", "怎样", "为什么", "为何", "什么", "哪", "哪里", "哪个", "谁",
    "吗", "呢", "啊", "呀", "吧", "嘛", "哦", "呗",
    "这", "那", "这个", "那个", "一个", "这些", "那些",
    "他", "她", "它", "我", "你", "我们", "你们", "他们", "咱们",
    "对", "把", "被", "给", "让", "跟", "向", "从", "到", "被",
})

# jieba 日志级别 + 冷启动预热由各服务 main.py 统一处理，本模块不重复设置


def _hash_token(token: str) -> int:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % VOCAB_SIZE


def _tokenize(text: str) -> List[str]:
    return [
        t for t in (tok.lower() for tok in jieba.lcut(text, cut_all=False))
        if _WORD_RE.fullmatch(t)
    ]


def encode_sparse_tf(text: str) -> Dict[int, float]:
    """将文本编码为 L1 归一化的词频稀疏向量（无 IDF，纯词频）。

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


def pick_quota_terms(
    original_text: str,
    rewritten_text: str | None = None,
    max_terms: int = 2,
) -> list[str]:
    """从查询中确定性地选择锚点，供稀疏配额机制逐词召回。

    仅从原始问题取候选；优先选择改写后仍被保留的内容词，然后按词长和
    原始出现顺序稳定排序。该过程不访问语料库或数据库。
    """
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

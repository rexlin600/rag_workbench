"""
父子切块（Small-to-Big）父块上下文注入服务

子块负责向量召回保证精度，本服务在 RRF / Rerank 之后将命中子块替换为其
父块（完整上下文）后再进入 prompt 构建：

1. 防御性剔除被召回的父块记录（chunk_level == "parent"）
2. 按 parent_id（父块 embedding_id）去重合并 —— 多个子块命中同一父块时取最高分代表
3. Redis 读穿缓存 → miss 走向量库批量反查（engine 能力矩阵 fetch_by_doc_id）
4. parent_max_tokens 总预算控制，超出截断
5. 父块去重导致条数收缩时，从候选池回补凑满目标条数
6. 全链路异常降级为子块直出，绝不阻断问答主流程
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.cache.cache import get_redis
from graphrag_app.core.config import (
    PARENT_CACHE_NEGATIVE_TTL_SECONDS,
    PARENT_CACHE_TTL_SECONDS,
)
from graphrag_app.engine.search.factory import VectorStoreStrategyFactory
from graphrag_app.engine.tokenizer.tokenizer_util import count_tokens, truncate_by_tokens
from graphrag_app.services.configuration.vector_database_crud_service import (
    VectorDatabaseCRUDService,
)
from graphrag_app.utils.parameter_util import parameters_to_dict

logger = logging.getLogger(__name__)

# 负缓存哨兵：向量库中不存在的 parent_id（防穿透）
_CACHE_MISS_SENTINEL = "__MISS__"


def _cache_key(provider: str, vector_db_name: str, collection_name: str, parent_id: str) -> str:
    return f"pc:{provider}:{vector_db_name}:{collection_name}:{parent_id}"


class ParentContextService:
    """检索后处理：父块替换 + 回补 + 缓存 + token 预算"""

    def __init__(self, session: Optional[AsyncSession] = None):
        self.session = session

    async def inject(
        self,
        results: List[Any],
        candidates: Optional[List[Any]],
        *,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        target_count: int,
        parent_max_tokens: int,
        llm_provider: Optional[str] = None,
        llm_model: Optional[str] = None,
    ) -> Tuple[List[Any], Dict[str, Any]]:
        """
        将命中子块替换为父块。

        Args:
            results: 检索/Rerank 后的最终结果（VectorSearchResultItem 或 RerankResultItem）
            candidates: 截断前的宽候选池（用于父块去重后的回补），可为 None
            target_count: 目标输出条数（rerank_top_n 或 top_k）
            parent_max_tokens: 单个父块注入的 token 上限
            llm_provider / llm_model: 用于 token 计数的应答 LLM（可选，缺省走字符估算）

        Returns:
            (替换后的结果列表, parent_stats 统计)
        """
        start = time.time()
        stats: Dict[str, Any] = {"parent_context_applied": False}

        try:
            pool = self._build_pool(results, candidates)
            stats["candidate_pool"] = len(pool)

            has_parent_link = any(
                (item.custom_fields or {}).get("parent_id") for item in pool
            )
            if not has_parent_link:
                # 非父子切块集合：原样返回，不计入 applied
                stats["reason"] = "no_parent_id_in_results"
                return results, stats

            groups, dedup_merged, backfilled = self._group_by_parent(pool, target_count)

            parent_ids = [g["parent_id"] for g in groups if g["parent_id"]]
            parent_contents, cache_stats = await self._fetch_parents(
                parent_ids, provider, vector_db_name, collection_name
            )
            stats.update(cache_stats)

            new_results, truncated, fallback_children, truncation_details = self._assemble(
                groups,
                parent_contents,
                parent_max_tokens=parent_max_tokens,
                llm_provider=llm_provider,
                llm_model=llm_model,
            )

            stats.update({
                "parent_context_applied": True,
                "unique_parents": len(parent_ids),
                "dedup_merged": dedup_merged,
                "backfilled": backfilled,
                "truncated": truncated,
                "truncation_details": truncation_details,
                "fallback_children": fallback_children,
                "injected": len(new_results),
                "latency_ms": round((time.time() - start) * 1000, 1),
            })
            logger.debug(
                "[父块注入] 完成 候选=%d 去重合并=%d 回补=%d 父块=%d 缓存命中=%d 反查=%d 截断=%d 降级子块=%d 耗时=%.1fms",
                len(pool), dedup_merged, backfilled, len(parent_ids),
                stats.get("cache_hits", 0), stats.get("fetched", 0),
                truncated, fallback_children, stats["latency_ms"],
            )
            return new_results, stats
        except Exception as e:
            logger.warning("[父块注入] 失败，降级为子块直出 错误=%s", str(e), exc_info=True)
            stats["reason"] = f"degraded: {e}"
            return results[:target_count] if target_count else results, stats

    # ── 内部步骤 ─────────────────────────────────────────────────────────

    @staticmethod
    def _build_pool(results: List[Any], candidates: Optional[List[Any]]) -> List[Any]:
        """结果优先 + 候选池补尾（按 id 去重），并防御性剔除父块命中"""
        pool: List[Any] = []
        seen_ids = set()
        for item in list(results) + list(candidates or []):
            item_id = str(getattr(item, "id", ""))
            if item_id in seen_ids:
                continue
            seen_ids.add(item_id)
            if (item.custom_fields or {}).get("chunk_level") == "parent":
                continue
            pool.append(item)
        return pool

    @staticmethod
    def _group_by_parent(pool: List[Any], target_count: int) -> Tuple[List[Dict[str, Any]], int, int]:
        """
        按候选顺序 group-by parent_id：同父取首个（分数最高）子块作代表，
        直到凑满 target_count 个组或候选耗尽。

        无 parent_id 的条目（旧数据混存）自成一组、保持子块直出。

        Returns:
            (组列表, 去重合并的子块数, 超出 results 范围回补的组数)
        """
        groups: List[Dict[str, Any]] = []
        group_index: Dict[str, Dict[str, Any]] = {}
        dedup_merged = 0
        backfilled = 0

        for pos, item in enumerate(pool):
            parent_id = (item.custom_fields or {}).get("parent_id") or None
            if parent_id and parent_id in group_index:
                group_index[parent_id]["child_count"] += 1
                dedup_merged += 1
                continue
            if len(groups) >= target_count:
                continue
            group = {"parent_id": parent_id, "item": item, "child_count": 1}
            groups.append(group)
            if parent_id:
                group_index[parent_id] = group
            # target_count 之外回补进来的条目（位置超出原 results 截断范围）
            if pos >= target_count:
                backfilled += 1

        return groups, dedup_merged, backfilled

    async def _fetch_parents(
        self,
        parent_ids: List[str],
        provider: str,
        vector_db_name: str,
        collection_name: str,
    ) -> Tuple[Dict[str, str], Dict[str, Any]]:
        """Redis 读穿缓存批量取父块内容；miss 走向量库批量反查并回填缓存"""
        contents: Dict[str, str] = {}
        cache_stats = {"cache_hits": 0, "fetched": 0, "fetch_missing": 0}
        if not parent_ids:
            return contents, cache_stats

        unique_ids = list(dict.fromkeys(parent_ids))
        keys = [_cache_key(provider, vector_db_name, collection_name, pid) for pid in unique_ids]

        redis = None
        cached_values: List[Optional[str]] = [None] * len(unique_ids)
        try:
            redis = get_redis()
            cached_values = await redis.mget(keys)
        except Exception as e:
            logger.warning("[父块注入] Redis 读取失败，直接走向量库 错误=%s", str(e))
            redis = None

        miss_ids: List[str] = []
        for pid, raw in zip(unique_ids, cached_values):
            if raw is None:
                miss_ids.append(pid)
            elif raw == _CACHE_MISS_SENTINEL:
                cache_stats["fetch_missing"] += 1
            else:
                try:
                    contents[pid] = json.loads(raw)["content"]
                    cache_stats["cache_hits"] += 1
                except (json.JSONDecodeError, KeyError, TypeError):
                    miss_ids.append(pid)

        if miss_ids:
            fetched = await self._fetch_from_vector_store(
                miss_ids, provider, vector_db_name, collection_name
            )
            cache_stats["fetched"] = len(fetched)
            cache_stats["fetch_missing"] += len(miss_ids) - len(fetched)
            for pid, content in fetched.items():
                contents[pid] = content

            if redis is not None:
                try:
                    pipe = redis.pipeline()
                    for pid in miss_ids:
                        key = _cache_key(provider, vector_db_name, collection_name, pid)
                        if pid in fetched:
                            pipe.setex(
                                key, PARENT_CACHE_TTL_SECONDS,
                                json.dumps({"content": fetched[pid]}, ensure_ascii=False),
                            )
                        else:
                            pipe.setex(key, PARENT_CACHE_NEGATIVE_TTL_SECONDS, _CACHE_MISS_SENTINEL)
                    await pipe.execute()
                except Exception as e:
                    logger.warning("[父块注入] Redis 回填失败（忽略） 错误=%s", str(e))

        return contents, cache_stats

    async def _fetch_from_vector_store(
        self,
        parent_ids: List[str],
        provider: str,
        vector_db_name: str,
        collection_name: str,
    ) -> Dict[str, str]:
        """按 embedding_id 批量反查父块记录（engine 能力矩阵分发）"""
        provider_config: Dict[str, Any] = {}
        if self.session is not None:
            try:
                svc = VectorDatabaseCRUDService(self.session)
                db_config = await svc.get_by_provider_and_name(provider, vector_db_name)
                if db_config:
                    provider_config = parameters_to_dict(db_config.parameters)
                    provider_config["hybrid_support"] = db_config.hybrid_support
            except Exception as e:
                logger.warning("[父块注入] 加载向量库配置失败 错误=%s", str(e))

        store = VectorStoreStrategyFactory.get_strategy(
            vector_db_name=vector_db_name,
            provider_config=provider_config,
        )
        if not store.get_capabilities().fetch_by_doc_id:
            logger.warning(
                "[父块注入] 向量库 %s 未声明 fetch_by_doc_id 能力，父块无法回捞", vector_db_name
            )
            return {}

        records = await asyncio.to_thread(
            store.get_vectors_by_doc_ids, collection_name, parent_ids
        )
        return {pid: record.content for pid, record in records.items() if record.content}

    @staticmethod
    def _assemble(
        groups: List[Dict[str, Any]],
        parent_contents: Dict[str, str],
        *,
        parent_max_tokens: int,
        llm_provider: Optional[str],
        llm_model: Optional[str],
    ) -> Tuple[List[Any], int, int]:
        """
        组装最终结果：父块内容替换子块内容，单个父块超过 parent_max_tokens 则截断。

        每个父块独立判断，不受其他父块影响；父块缺失时回退子块直出。

        Returns:
            (结果列表, 截断的父块数, 回退子块直出的组数, 截断详情列表)
        """
        new_results: List[Any] = []
        truncated = 0
        fallback_children = 0
        truncation_details: List[Dict[str, Any]] = []

        for group in groups:
            item = group["item"]
            parent_id = group["parent_id"]
            parent_content = parent_contents.get(parent_id) if parent_id else None

            if not parent_content:
                if parent_id:
                    fallback_children += 1
                new_results.append(item)
                continue

            tokens = count_tokens(parent_content, provider=llm_provider, model_name=llm_model)
            if tokens > parent_max_tokens:
                truncation_details.append({
                    "parent_id": parent_id,
                    "actual_tokens": tokens,
                    "parent_max_tokens": parent_max_tokens,
                })
                parent_content = truncate_by_tokens(
                    parent_content, parent_max_tokens, provider=llm_provider, model_name=llm_model
                )
                truncated += 1

            updated_fields = dict(item.custom_fields or {})
            updated_fields.update({
                "parent_injected": True,
                "parent_id": parent_id,
                "child_id": str(item.id),
                "child_content": item.content,
                "child_count": group["child_count"],
                "chunk_level": "child",
            })
            new_results.append(item.model_copy(update={
                "content": parent_content,
                "custom_fields": updated_fields,
            }))

        return new_results, truncated, fallback_children, truncation_details

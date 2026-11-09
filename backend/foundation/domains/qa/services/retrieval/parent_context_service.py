"""
父子切块（Small-to-Big）父块上下文注入服务

子块负责向量召回保证精度，本服务在 RRF / Rerank 之后将命中子块替换为其
父块（完整上下文）后再进入 prompt 构建：

1. 防御性剔除被召回的父块记录（chunk_level == "parent"）
2. 按 parent_id（父块 embedding_id）去重合并 —— 多个子块命中同一父块时取最高分代表
3. Redis 读穿缓存 → miss 走向量库批量反查（engine 能力矩阵 fetch_by_doc_id）
4. 按 parent_inject_mode 注入：window 截取窗口，full 注入全文（超长按 parent_max_tokens 从章首截断）
5. 父块去重导致条数收缩时，从候选池回补凑满目标条数
6. 全链路异常降级为子块直出，绝不阻断问答主流程
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.services.vector_database_crud_service import (
    VectorDatabaseCRUDService,
)
from foundation.engine.provider.vector.factory import VectorSearchStrategyFactory
from foundation.infra.cache import get_redis
from foundation.infra.config import (
    PARENT_CACHE_NEGATIVE_TTL_SECONDS,
    PARENT_CACHE_TTL_SECONDS,
)
from foundation.utils.parameter_util import parameters_to_dict
from foundation.utils.tokenizer_util import count_tokens, truncate_by_tokens

logger = logging.getLogger(__name__)

# 负缓存哨兵：向量库中不存在的 parent_id（防穿透）
_CACHE_MISS_SENTINEL = "__MISS__"


def _cache_key(provider: str, vector_db_name: str, collection_name: str, parent_id: str) -> str:
    return f"pc:{provider}:{vector_db_name}:{collection_name}:{parent_id}"


class ParentContextService:
    """检索后处理：父块替换 + 回补 + 缓存 + token 预算"""

    def __init__(self, session: AsyncSession | None = None):
        self.session = session

    async def expand_for_rerank(
        self,
        results: list[Any],
        *,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        window_tokens: int,
        llm_provider: str | None = None,
        llm_model: str | None = None,
    ) -> tuple[list[Any], dict[str, Any]]:
        """为 Rerank 构造父块局部窗口副本，不改变原始召回结果。"""
        parent_ids = [
            parent_id
            for item in results
            if (parent_id := (item.custom_fields or {}).get("parent_id"))
        ]
        try:
            parent_contents, fetch_stats = await self._fetch_parents(
                parent_ids,
                provider,
                vector_db_name,
                collection_name,
            )
        except Exception as exc:
            logger.warning("[Rerank上下文] 父块读取失败，全部回退子块: %s", exc)
            return results, {
                "contextualized": 0,
                "fallback": len(results),
                "head_fallback": 0,
                "reason": f"parent_fetch_degraded: {exc}",
            }

        expanded: list[Any] = []
        contextualized = 0
        head_fallback = 0
        for item in results:
            fields = item.custom_fields or {}
            parent_content = parent_contents.get(fields.get("parent_id"))
            if not parent_content:
                expanded.append(item)
                continue

            try:
                window, used_head_fallback = self._extract_window(
                    child_content=item.content or "",
                    parent_content=parent_content,
                    window_tokens=window_tokens,
                    llm_provider=llm_provider,
                    llm_model=llm_model,
                    child_start=fields.get("child_start"),
                    child_end=fields.get("child_end"),
                )
            except Exception as exc:
                logger.warning(
                    "[Rerank上下文] 父窗口构造失败，回退子块 child_id=%s: %s",
                    item.id,
                    exc,
                )
                expanded.append(item)
                continue

            # 仅替换临时副本正文；ID、metadata、custom_fields 均沿用原子块，
            # 避免父正文或 child_content 泄漏到最终检索结果。
            expanded.append(item.model_copy(update={"content": window}))
            contextualized += 1
            head_fallback += int(used_head_fallback)

        stats = {
            **fetch_stats,
            "contextualized": contextualized,
            "fallback": len(results) - contextualized,
            "head_fallback": head_fallback,
            "window_tokens": window_tokens,
        }
        logger.debug(
            "[Rerank上下文] 候选=%d 上下文化=%d 回退=%d 头部兜底=%d window_tokens=%d",
            len(results),
            stats["contextualized"],
            stats["fallback"],
            stats["head_fallback"],
            window_tokens,
        )
        return expanded, stats

    async def inject(
        self,
        results: list[Any],
        candidates: list[Any] | None,
        *,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        target_count: int,
        parent_max_tokens: int,
        window_tokens: int = 600,
        inject_mode: str = "window",
        llm_provider: str | None = None,
        llm_model: str | None = None,
    ) -> tuple[list[Any], dict[str, Any]]:
        """
        将命中子块替换为父块。

        Args:
            results: 检索/Rerank 后的最终结果（VectorSearchResultItem 或 RerankResultItem）
            candidates: 截断前的宽候选池（用于父块去重后的回补），可为 None
            target_count: 目标输出条数（最终 top_k）
            parent_max_tokens: full 模式单个父块注入的 token 上限
            window_tokens: window 模式以子块为中心的窗口大小
            inject_mode: window（默认）或 full
            llm_provider / llm_model: 用于 token 计数的应答 LLM（可选，缺省走字符估算）

        Returns:
            (替换后的结果列表, parent_stats 统计)
        """
        if inject_mode not in {"window", "full"}:
            inject_mode = "window"
        start = time.time()
        stats: dict[str, Any] = {"parent_context_applied": False}

        try:
            pool = self._build_pool(results, candidates)
            stats["candidate_pool"] = len(pool)

            # ── 诊断：检查 custom_fields 里是否有 parent_id ──────────────────
            chunks_with_parent = [(item.id, (item.custom_fields or {}).get("parent_id")) for item in pool]
            has_parent_link = any(pid for _, pid in chunks_with_parent)
            logger.info(
                "[父块注入][诊断] pool=%d条 有parent_id=%d条 无parent_id=%d条 示例=%s",
                len(pool),
                sum(1 for _, pid in chunks_with_parent if pid),
                sum(1 for _, pid in chunks_with_parent if not pid),
                [(str(cid)[:16], pid) for cid, pid in chunks_with_parent[:3]],
            )
            if not has_parent_link:
                # 非父子切块集合：原样返回，不计入 applied
                stats["reason"] = "no_parent_id_in_results"
                logger.warning(
                    "[父块注入][诊断] 所有 chunk 均无 parent_id，父块注入未触发。"
                    "可能原因：搜索结果未返回 custom_fields，或集合不含父子切块。"
                    "chunk IDs 示例=%s",
                    [str(item.id)[:24] for item in pool[:3]],
                )
                return results, stats

            groups, dedup_merged, backfilled = self._group_by_parent(pool, target_count)

            parent_ids = [g["parent_id"] for g in groups if g["parent_id"]]
            parent_contents, cache_stats = await self._fetch_parents(
                parent_ids, provider, vector_db_name, collection_name
            )
            stats.update(cache_stats)

            # ── 诊断：哪些 parent_id 取不到内容 ───────────────────────────────
            missing_parent_ids = [pid for pid in parent_ids if pid not in parent_contents]
            if missing_parent_ids:
                logger.warning(
                    "[父块注入][诊断] %d/%d 个父块未取到内容，将降级为子块直出。"
                    "缺失 parent_ids=%s",
                    len(missing_parent_ids), len(parent_ids),
                    missing_parent_ids[:5],
                )
            else:
                logger.info(
                    "[父块注入][诊断] 全部 %d 个父块内容取回成功", len(parent_ids)
                )

            # 对 parent_id 未命中的组，尝试用 ref_chunk_id 兜底取原始文本
            ref_fallback_ids = [
                (group["item"].custom_fields or {}).get("ref_chunk_id")
                for group in groups
                if group["parent_id"]
                and not parent_contents.get(group["parent_id"])
                and (group["item"].custom_fields or {}).get("ref_chunk_id")
            ]
            ref_contents: dict[str, str] = {}
            if ref_fallback_ids:
                ref_contents, _ = await self._fetch_parents(
                    ref_fallback_ids, provider, vector_db_name, collection_name
                )
                logger.info(
                    "[父块注入][诊断] ref_chunk_id 兜底：请求=%d 命中=%d 失败=%d",
                    len(ref_fallback_ids), len(ref_contents),
                    len(ref_fallback_ids) - len(ref_contents),
                )

            new_results, truncated, fallback_children, head_fallback, truncation_details = self._assemble(
                groups,
                parent_contents,
                inject_mode=inject_mode,
                window_tokens=window_tokens,
                parent_max_tokens=parent_max_tokens,
                llm_provider=llm_provider,
                llm_model=llm_model,
                ref_contents=ref_contents,
            )

            stats.update({
                "parent_context_applied": True,
                "inject_mode": inject_mode,
                "unique_parents": len(parent_ids),
                "dedup_merged": dedup_merged,
                "backfilled": backfilled,
                "truncated": truncated,
                "truncation_details": truncation_details,
                "fallback_children": fallback_children,
                "head_fallback": head_fallback,
                "injected": len(new_results),
                "latency_ms": round((time.time() - start) * 1000, 1),
            })
            if inject_mode == "window" and head_fallback:
                logger.warning(
                    "[父块注入][诊断] window 模式下 %d/%d 个子块未定位到精确位置，"
                    "降级为父块头部截取（多为旧数据缺少 child_start/child_end，"
                    "重新入库后可恢复精确定位）",
                    head_fallback, truncated,
                )
            logger.debug(
                "[父块注入] 完成 候选=%d 去重合并=%d 回补=%d 父块=%d 缓存命中=%d 反查=%d 截断=%d 头部兜底=%d 降级子块=%d 耗时=%.1fms",
                len(pool), dedup_merged, backfilled, len(parent_ids),
                stats.get("cache_hits", 0), stats.get("fetched", 0),
                truncated, head_fallback, fallback_children, stats["latency_ms"],
            )
            return new_results, stats
        except Exception as e:
            logger.warning("[父块注入] 失败，降级为子块直出 错误=%s", str(e), exc_info=True)
            stats["reason"] = f"degraded: {e}"
            return results[:target_count] if target_count else results, stats

    # ── 内部步骤 ─────────────────────────────────────────────────────────

    @staticmethod
    def _build_pool(results: list[Any], candidates: list[Any] | None) -> list[Any]:
        """结果优先 + 候选池补尾（按 id 去重），并防御性剔除父块命中"""
        pool: list[Any] = []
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
    def _group_by_parent(pool: list[Any], target_count: int) -> tuple[list[dict[str, Any]], int, int]:
        """
        按候选顺序 group-by parent_id：同父取首个（分数最高）子块作代表，
        直到凑满 target_count 个组或候选耗尽。

        无 parent_id 的条目（旧数据混存）自成一组、保持子块直出。

        Returns:
            (组列表, 去重合并的子块数, 超出 results 范围回补的组数)
        """
        groups: list[dict[str, Any]] = []
        group_index: dict[str, dict[str, Any]] = {}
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
        parent_ids: list[str],
        provider: str,
        vector_db_name: str,
        collection_name: str,
    ) -> tuple[dict[str, str], dict[str, Any]]:
        """Redis 读穿缓存批量取父块内容；miss 走向量库批量反查并回填缓存"""
        contents: dict[str, str] = {}
        cache_stats = {"cache_hits": 0, "fetched": 0, "fetch_missing": 0}
        if not parent_ids:
            return contents, cache_stats

        unique_ids = list(dict.fromkeys(parent_ids))
        keys = [_cache_key(provider, vector_db_name, collection_name, pid) for pid in unique_ids]

        redis = None
        cached_values: list[str | None] = [None] * len(unique_ids)
        try:
            redis = get_redis()
            cached_values = await redis.mget(keys)
        except Exception as e:
            logger.warning("[父块注入] Redis 读取失败，直接走向量库 错误=%s", str(e))
            redis = None

        miss_ids: list[str] = []
        # mget 契约保证与 keys 等长；strict=True 防御长度不齐时静默截断导致丢 id
        for pid, raw in zip(unique_ids, cached_values, strict=True):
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
        parent_ids: list[str],
        provider: str,
        vector_db_name: str,
        collection_name: str,
    ) -> dict[str, str]:
        """按 embedding_id 批量反查父块记录（engine 能力矩阵分发）"""
        provider_config: dict[str, Any] = {}
        engine_type: str | None = None
        if self.session is not None:
            try:
                svc = VectorDatabaseCRUDService(self.session)
                db_config = await svc.get_by_provider_and_name(provider, vector_db_name)
                if db_config:
                    provider_config = parameters_to_dict(db_config.parameters)
                    provider_config["hybrid_support"] = db_config.hybrid_support
                    provider_config["credential_id"] = db_config.credential_id
                    engine_type = db_config.engine_type
            except Exception as e:
                logger.warning("[父块注入] 加载向量库配置失败 错误=%s", str(e))

        if not engine_type:
            if self.session is None:
                # 无会话直连模式（脚本/测试注入）：按调用方声明的标识装配，
                # 工厂精确匹配 slug 兜底非法值
                engine_type = vector_db_name
            else:
                logger.warning(
                    "[父块注入] 向量库实例 %s/%s 未配置，无法解析引擎类型，跳过父块回捞",
                    provider, vector_db_name,
                )
                return {}

        store = VectorSearchStrategyFactory.get_strategy(
            engine_type=engine_type,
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
        result = {pid: record.content for pid, record in records.items() if record.content}

        # ── 诊断：向量库反查结果 ────────────────────────────────────────────
        found_ids = set(result.keys())
        missing_ids = [pid for pid in parent_ids if pid not in found_ids]
        empty_content_ids = [pid for pid, rec in records.items() if not rec.content]
        logger.info(
            "[父块注入][诊断] 向量库反查 请求=%d 命中=%d 未找到=%d 内容为空=%d"
            " 未找到IDs=%s 内容为空IDs=%s",
            len(parent_ids), len(result), len(missing_ids), len(empty_content_ids),
            missing_ids[:3], empty_content_ids[:3],
        )
        return result

    @staticmethod
    def _extract_window(
        child_content: str,
        parent_content: str,
        window_tokens: int,
        llm_provider: str | None = None,
        llm_model: str | None = None,
        child_start: int | None = None,
        child_end: int | None = None,
    ) -> tuple[str, bool]:
        """
        从父块中提取以子块命中位置为中心的窗口片段（Sentence-Window）。

        窗口分配：子块前 1/3，子块及后文 2/3（叙事文本中答案多在命中区域之后）。

        定位方式（优先级从高到低）：
        1. 精确偏移：切块阶段已算好 child_start/child_end（子块正文在父块全文中的
           字符区间），直接使用，不受入库后文本清洗/重写差异影响，100% 命中。
        2. 字符串查找兜底：仅当偏移缺失时（旧数据未带 child_start/child_end，或
           摘要型/改写型子块），退化为在父块中 find 子块原文定位。
        3. 头部截断兜底：以上两种都定位不到时，才退化为从父块头部截取——
           这是最后一道防线，不应作为常态命中路径。

        Returns:
            (窗口文本, 是否命中头部截断兜底)
        """
        pos: tuple[int, int] | None = None

        if (
            child_start is not None
            and child_end is not None
            and 0 <= child_start < child_end <= len(parent_content)
        ):
            pos = (child_start, child_end)
        else:
            child_stripped = child_content.strip() if child_content else ""
            child_pos = parent_content.find(child_stripped) if child_stripped else -1
            if child_pos != -1:
                pos = (child_pos, child_pos + len(child_stripped))

        if pos is None:
            window = truncate_by_tokens(
                parent_content, window_tokens,
                provider=llm_provider, model_name=llm_model,
            )
            return window, True

        hit_start, hit_end = pos
        # 中文约 1 char/token，窗口字符数 ≈ token 数
        before_chars = window_tokens // 3
        after_chars = window_tokens * 2 // 3

        start = max(0, hit_start - before_chars)
        end = min(len(parent_content), hit_end + after_chars)
        window = parent_content[start:end]

        # 精确 token 控制（字符估算有误差时兜底）
        if count_tokens(window, provider=llm_provider, model_name=llm_model) > window_tokens:
            window = truncate_by_tokens(
                window, window_tokens,
                provider=llm_provider, model_name=llm_model,
            )
        return window, False

    @staticmethod
    def _assemble(
        groups: list[dict[str, Any]],
        parent_contents: dict[str, str],
        *,
        inject_mode: str = "window",
        window_tokens: int = 600,
        parent_max_tokens: int = 8000,
        llm_provider: str | None,
        llm_model: str | None,
        ref_contents: dict[str, str] | None = None,
    ) -> tuple[list[Any], int, int, int, list[dict[str, Any]]]:
        """
        组装最终结果：父块内容替换子块内容。

        window：以子块命中位置为中心提取窗口。
        full：注入父块全文，超出 parent_max_tokens 时从章首截断。
        父块缺失时优先用 ref_chunk_id 兜底，仍缺失则回退子块直出。

        Returns:
            (结果列表, 截取/截断数, 回退子块直出的组数, 头部截断兜底数, 截取详情列表)
        """
        new_results: list[Any] = []
        truncated = 0
        fallback_children = 0
        head_fallback = 0
        truncation_details: list[dict[str, Any]] = []

        for group in groups:
            item = group["item"]
            parent_id = group["parent_id"]
            parent_content = parent_contents.get(parent_id) if parent_id else None

            if not parent_content and ref_contents:
                ref_id = (item.custom_fields or {}).get("ref_chunk_id")
                if ref_id:
                    parent_content = ref_contents.get(ref_id)

            if not parent_content:
                if parent_id:
                    fallback_children += 1
                    logger.debug(
                        "[父块注入] 父块未命中且兜底失败，降级子块直出 parent_id=%s", parent_id
                    )
                new_results.append(item)
                continue

            parent_tokens = count_tokens(
                parent_content, provider=llm_provider, model_name=llm_model
            )
            if inject_mode == "full":
                injected = parent_content
                injected_tokens = parent_tokens
                if parent_tokens > parent_max_tokens:
                    injected = truncate_by_tokens(
                        parent_content, parent_max_tokens,
                        provider=llm_provider, model_name=llm_model,
                    )
                    injected_tokens = count_tokens(
                        injected, provider=llm_provider, model_name=llm_model
                    )
                    truncated += 1
            else:
                child_fields = item.custom_fields or {}
                injected, used_head_fallback = ParentContextService._extract_window(
                    child_content=item.content or "",
                    parent_content=parent_content,
                    window_tokens=window_tokens,
                    llm_provider=llm_provider,
                    llm_model=llm_model,
                    child_start=child_fields.get("child_start"),
                    child_end=child_fields.get("child_end"),
                )
                injected_tokens = count_tokens(
                    injected, provider=llm_provider, model_name=llm_model
                )
                truncated += 1
                if used_head_fallback:
                    head_fallback += 1
                    logger.debug(
                        "[父块注入] 子块未定位到父块中的精确位置，降级为父块头部截取 "
                        "parent_id=%s child_id=%s",
                        parent_id, item.id,
                    )

            truncation_details.append({
                "parent_id": parent_id,
                "parent_tokens": parent_tokens,
                "window_tokens": injected_tokens,
                "inject_mode": inject_mode,
            })

            updated_fields = dict(item.custom_fields or {})
            updated_fields.update({
                "parent_injected": True,
                "parent_id": parent_id,
                "child_id": str(item.id),
                "child_content": item.content,
                "child_count": group["child_count"],
                "chunk_level": "child",
                "parent_inject_mode": inject_mode,
            })
            new_results.append(item.model_copy(update={
                "content": injected,
                "custom_fields": updated_fields,
            }))

        return new_results, truncated, fallback_children, head_fallback, truncation_details

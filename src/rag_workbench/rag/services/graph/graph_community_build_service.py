"""社区构建编排（G3）：P3.5 描述合并 → Leiden 检测 → 入图 → 多级摘要 → 双向量化。

一次构建产出四样东西：
1. 实体合并描述（回写图内，向量化的正文来源）；
2. 层次化社区与成员边（Neo4j Community/IN_COMMUNITY）；
3. 社区标题+综合摘要（回填社区节点，进 rag_llm_cache 幂等缓存）；
4. 摘要向量集合 ``{graph_id}_graphrag``（实体描述 + 社区摘要）。

摘要范围 = 指定层级（默认顶层）内成员数 ≥ min_community_size 的社区——
长尾小社区（新闻图谱 level 0 中位数仅 3）摘要信噪比低且向量空间噪声大，
其成员仍由实体描述向量覆盖。进度回调 progress(percent, message) 供任务面板。
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from rag_workbench.engine.graph.models import Community, Entity, Relation
from rag_workbench.rag.services.graph.community_detect import hierarchical_leiden
from rag_workbench.rag.services.graph.community_summary_service import (
    CommunitySummaryService,
)
from rag_workbench.rag.services.graph.description_merge import (
    DescriptionMerger,
    collect_entity_descriptions,
)
from rag_workbench.rag.services.graph.graph_vector_index import GraphVectorIndex

logger = logging.getLogger(__name__)

ProgressFn = Callable[[int, str], None]
DEFAULT_MAX_CLUSTER_SIZE = 100
DEFAULT_MIN_COMMUNITY_SIZE = 5


def graph_content_fingerprint(
    entities: Sequence[Entity], relations: Sequence[Relation]
) -> str:
    """上游图谱内容指纹：实体/关系 ID 排序聚合哈希。

    图谱任何重建/增量（含 GraphSync 与 clear_graph 重抽）都会改变 ID 集——
    社区状态行存此指纹作过期判定的事实依据（构建期算一次，状态页用快速
    口径比对 built_at/规模，不热路径重算）。
    """
    h = hashlib.sha256()
    h.update(b"E\x00")
    for eid in sorted(e.id for e in entities):
        h.update(eid.encode("utf-8"))
        h.update(b"\x1f")
    h.update(b"R\x00")
    for rid in sorted(r.id for r in relations):
        h.update(rid.encode("utf-8"))
        h.update(b"\x1e")
    return h.hexdigest()[:32]


def community_schema_version(
    *,
    max_cluster_size: int,
    min_community_size: int,
    summarize_levels: Sequence[int],
    template_id: Any = None,
    model_identity: str = "",
) -> str:
    """社区构建参数指纹：参数变化属重算口径（不构成上游过期）。"""
    base = "|".join([
        f"mcs{int(max_cluster_size)}",
        f"min{int(min_community_size)}",
        "lv" + ",".join(str(int(l)) for l in summarize_levels),
        f"t{template_id or 0}",
        str(model_identity or ""),
    ])
    return "c" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:24]


class GraphCommunityBuildService:
    def __init__(
        self,
        adapter: Any,
        summary_service: Optional[CommunitySummaryService] = None,
        merger: Optional[DescriptionMerger] = None,
        vector_index: Optional[GraphVectorIndex] = None,
        concurrency: int = 8,
    ):
        self.adapter = adapter
        self.summary_service = summary_service
        self.merger = merger
        self.vector_index = vector_index
        self.concurrency = max(1, int(concurrency))

    async def _summarize_with_retry(
        self, community: Community,
        member_entities: Sequence[Entity], internal: Sequence[Relation],
    ) -> Optional[Dict[str, str]]:
        """单社区摘要：失败重试一次（LLM 随机性/瞬时错误），仍失败返回 None。"""
        for attempt in range(2):
            try:
                result = await self.summary_service.summarize(
                    community, member_entities, internal
                )
                if result.get("summary"):
                    return result
                if attempt == 0:
                    continue
                return None
            except Exception as e:
                if attempt == 1:
                    logger.warning(
                        "[社区构建] 摘要失败跳过 community=%s level=%d size=%d 错误=%s",
                        community.id, community.level, len(community.entity_ids),
                        str(e)[:160],
                    )
                    return None
        return None

    async def build(
        self,
        graph_id: str,
        *,
        max_cluster_size: int = DEFAULT_MAX_CLUSTER_SIZE,
        min_community_size: int = DEFAULT_MIN_COMMUNITY_SIZE,
        summarize_levels: Sequence[int] = (0,),
        description_artifact_paths: Optional[Sequence[str]] = None,
        progress: Optional[ProgressFn] = None,
    ) -> Dict[str, Any]:
        started = time.time()

        def _report(pct: int, msg: str) -> None:
            if progress:
                progress(pct, msg)

        # ── 1. 全量快照 ────────────────────────────────────────────
        _report(5, "读取图谱快照")
        entities, relations = self.adapter.snapshot(graph_id)
        if not entities:
            raise ValueError(f"图作用域 {graph_id} 无实体：请先完成图谱构建（G1）")
        ent_map = {e.id: e for e in entities}
        rel_list: List[Relation] = list(relations)

        # ── 2. P3.5 描述合并（产物 JSONL 多源 → 单一描述，回写图）───
        merged_desc_count = 0
        if description_artifact_paths and self.merger is not None:
            _report(15, "合并实体多源描述")
            collected = collect_entity_descriptions(description_artifact_paths)
            multi = {
                eid: info for eid, info in collected.items()
                if len(info["descriptions"]) > 1 and eid in ent_map
            }
            sem = asyncio.Semaphore(self.concurrency)
            writebacks: List[Tuple[str, str]] = []

            async def _merge_one(eid: str, info: Dict[str, Any]) -> None:
                async with sem:
                    try:
                        merged = await self.merger.merge(
                            eid, info["name"], info["descriptions"]
                        )
                    except Exception as e:
                        # 内容审查拒绝/瞬时错误：降级为截断拼接（描述合并非关键路径）
                        logger.warning(
                            "[社区构建] 描述合并降级 entity=%s 错误=%s", eid, str(e)[:120]
                        )
                        merged = "；".join(info["descriptions"])[:4800]
                if merged:
                    writebacks.append((eid, merged))
                    ent_map[eid].props["description"] = merged

            await asyncio.gather(*(
                _merge_one(eid, info) for eid, info in multi.items()
            ))
            if writebacks:
                await asyncio.to_thread(
                    self.adapter.update_entity_descriptions, graph_id, writebacks
                )
            merged_desc_count = len(writebacks)
            logger.info(
                "[社区构建] P3.5 描述合并: 多源实体 %d, 合并回写 %d",
                len(multi), merged_desc_count,
            )

        # ── 3. Leiden 层次化检测 + 社区入图 ────────────────────────
        _report(30, "Leiden 层次化社区检测")
        content_hash = graph_content_fingerprint(entities, relations)
        communities = await asyncio.to_thread(
            hierarchical_leiden,
            entities,
            relations,
            max_cluster_size=max_cluster_size,
        )
        await asyncio.to_thread(self.adapter.delete_communities, graph_id)
        await asyncio.to_thread(self.adapter.upsert_communities, graph_id, communities)
        _report(45, f"检测到 {len(communities)} 个社区（{len({c.level for c in communities})} 层）")

        # ── 4. 社区摘要（默认顶层；≥ min_community_size）──────────
        summarized: List[Community] = []
        summary_failed: List[str] = []
        if self.summary_service is not None:
            targets = [
                c for c in communities
                if c.level in set(summarize_levels)
                and len(c.entity_ids) >= min_community_size
            ]
            total = len(targets)
            done = 0
            sem = asyncio.Semaphore(self.concurrency)

            async def _summarize_one(community: Community) -> None:
                nonlocal done
                async with sem:
                    member_entities = [ent_map[e] for e in community.entity_ids if e in ent_map]
                    member_set = set(community.entity_ids)
                    internal = [
                        r for r in rel_list
                        if r.from_entity_id in member_set and r.to_entity_id in member_set
                    ]
                    result = await self._summarize_with_retry(
                        community, member_entities, internal
                    )
                done += 1
                if done % 20 == 0 or done == total:
                    _report(
                        45 + int(35 * done / max(total, 1)),
                        f"社区摘要 {done}/{total}",
                    )
                if result is None:
                    # 单社区失败不炸构建（内容审查拒绝/瞬时错误）：该社区无摘要，
                    # 不进向量集合；其成员仍由实体描述向量覆盖
                    summary_failed.append(community.id)
                    return
                community.title = result["title"]
                community.summary = result["summary"]
                summarized.append(community)
                await asyncio.to_thread(
                    self.adapter.update_community_summary,
                    graph_id, community.id, community.title, community.summary,
                )

            if targets:
                await asyncio.gather(*(_summarize_one(c) for c in targets))
            logger.info(
                "[社区构建] 摘要: 目标 %d, 成功 %d, 失败 %d (levels=%s, min_size=%d)",
                total, len(summarized), len(summary_failed),
                list(summarize_levels), min_community_size,
            )
        _report(82, f"社区摘要完成 {len(summarized)} 个")

        # ── 5. 双向量化入库（实体描述全量 + 社区摘要）──────────────
        vector_stats: Dict[str, Any] = {}
        if self.vector_index is not None:
            _report(85, "实体描述与社区摘要向量化")
            vector_stats = await self.vector_index.rebuild(
                graph_id, entities, summarized,
                progress=lambda done, total, msg: _report(
                    85 + int(13 * done / max(total, 1)), msg
                ),
            )

        stats = self.adapter.community_stats(graph_id)
        result = {
            "graph_id": graph_id,
            "entities": len(entities),
            "relations": len(relations),
            "communities": stats.get("communities", len(communities)),
            "levels": stats.get("levels") or {},
            "summarized": len(summarized),
            "summary_failed": len(summary_failed),
            "merged_descriptions": merged_desc_count,
            "max_cluster_size": max_cluster_size,
            "min_community_size": min_community_size,
            "summarize_levels": list(summarize_levels),
            "vector": vector_stats,
            "content_hash": content_hash,
            "duration_seconds": round(time.time() - started, 1),
        }
        _report(100, "社区构建完成")
        return result

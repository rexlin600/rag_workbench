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
                    merged = await self.merger.merge(
                        eid, info["name"], info["descriptions"]
                    )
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
                    result = await self.summary_service.summarize(
                        community, member_entities, internal
                    )
                done += 1
                if done % 20 == 0 or done == total:
                    _report(
                        45 + int(35 * done / max(total, 1)),
                        f"社区摘要 {done}/{total}",
                    )
                if result.get("summary"):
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
                "[社区构建] 摘要: 目标 %d, 成功 %d (levels=%s, min_size=%d)",
                total, len(summarized), list(summarize_levels), min_community_size,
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
            "merged_descriptions": merged_desc_count,
            "max_cluster_size": max_cluster_size,
            "min_community_size": min_community_size,
            "summarize_levels": list(summarize_levels),
            "vector": vector_stats,
            "duration_seconds": round(time.time() - started, 1),
        }
        _report(100, "社区构建完成")
        return result

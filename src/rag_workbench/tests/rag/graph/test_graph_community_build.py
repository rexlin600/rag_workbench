"""社区构建编排单测（G3）：单社区摘要失败 fail-open / 描述合并降级 / 进度与统计。"""
from typing import Dict

import pytest

from rag_workbench.engine.graph.domain_adapter import GraphDomainAdapter
from rag_workbench.engine.graph.models import Community, Entity, Relation, Source
from rag_workbench.rag.services.graph.graph_community_build_service import (
    GraphCommunityBuildService,
)
from rag_workbench.tests.engine.graph.storage_fake import InMemoryGraphStorage

SRC = Source(doc_id="d1", chunk_id="c1", quote="依据")


def _adapter_with_clusters(n_per: int = 5):
    """两个稠密簇 + 弱跨边，min_community_size=3 时两簇都会被摘要。"""
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    entities, relations = [], []
    for base in (0, n_per):
        for i in range(n_per):
            eid = f"e{base + i}"
            entities.append(Entity(id=eid, name=f"实体{base + i}", type="人物",
                                   props={"description": f"{eid} 的描述"}, sources=[SRC]))
        for i in range(n_per):
            for j in range(i + 1, n_per):
                rid = f"r{base}{i}{j}"
                relations.append(Relation(id=rid, type="同盟",
                                          from_entity_id=f"e{base + i}",
                                          to_entity_id=f"e{base + j}", sources=[SRC]))
    relations.append(Relation(id="rcross", type="往来", from_entity_id="e0",
                              to_entity_id=f"e{n_per}", sources=[SRC], props={"strength": 0.1}))
    adapter.upsert_entities("kb1", entities)
    adapter.upsert_relations("kb1", relations)
    return adapter


class _SummaryService:
    """第一个社区摘要成功，其余抛错（模拟内容审查拒绝）。"""

    def __init__(self):
        self.calls = 0

    async def summarize(self, community, member_entities, internal_relations):
        self.calls += 1
        if community.entity_ids[0].startswith("e0"):
            return {"title": "簇A", "summary": "簇A 摘要"}
        raise RuntimeError("DataInspectionFailed: 输出数据可能包含不当内容")


class _AlwaysFailSummary:
    async def summarize(self, community, member_entities, internal_relations):
        raise RuntimeError("审查拒绝")


class _Merger:
    def __init__(self, fail: bool = False):
        self.fail = fail

    async def merge(self, entity_id, name, descriptions):
        if self.fail:
            raise RuntimeError("审查拒绝")
        return "；".join(descriptions)


async def test_summary_failure_fails_open_per_community(tmp_path):
    adapter = _adapter_with_clusters()
    service = GraphCommunityBuildService(
        adapter=adapter,
        summary_service=_SummaryService(),
        merger=_Merger(),
        vector_index=None,
    )
    result = await service.build(
        "kb1", max_cluster_size=4, min_community_size=3, summarize_levels=(0,),
        description_artifact_paths=[],
    )
    # 两簇社区：一簇摘要成功、一簇被拒跳过——构建不炸，失败计数透出
    assert result["summarized"] >= 1
    assert result["summary_failed"] >= 1
    assert result["communities"] >= 2
    # 被拒社区不入摘要社区集（向量侧行数按 summarized 统计）
    summarized_rows = adapter.get_communities("kb1")
    with_summary = [c for c in summarized_rows if c.summary]
    assert len(with_summary) == result["summarized"]


async def test_all_summaries_failed_still_completes_with_stats():
    adapter = _adapter_with_clusters()
    service = GraphCommunityBuildService(
        adapter=adapter,
        summary_service=_AlwaysFailSummary(),
        merger=_Merger(),
        vector_index=None,
    )
    result = await service.build(
        "kb1", max_cluster_size=4, min_community_size=3, summarize_levels=(0,),
        description_artifact_paths=[],
    )
    assert result["summarized"] == 0
    assert result["summary_failed"] >= 2  # 两簇全拒也不抛
    assert result["content_hash"]  # 指纹始终产出（状态行事实依据）


async def test_description_merge_degrades_to_concat(tmp_path):
    adapter = _adapter_with_clusters()
    service = GraphCommunityBuildService(
        adapter=adapter,
        summary_service=None,  # 跳过摘要阶段
        merger=_Merger(fail=True),
        vector_index=None,
    )
    # 构造多源描述产物：e0 两来源
    art = tmp_path / "g.jsonl"
    import json as _json
    with open(art, "w", encoding="utf-8") as fh:
        fh.write(_json.dumps({"type": "metadata", "id": "a"}) + "\n")
        fh.write(_json.dumps({"type": "entity", "id": "e0", "name": "实体0",
                              "description": "描述一"}) + "\n")
        fh.write(_json.dumps({"type": "entity", "id": "e0", "name": "实体0",
                              "description": "描述二"}) + "\n")

    result = await service.build(
        "kb1", max_cluster_size=4, min_community_size=3, summarize_levels=(0,),
        description_artifact_paths=[str(art)],
    )
    # LLM 合并被拒 → 降级拼接仍回写
    assert result["merged_descriptions"] == 1
    node = adapter.storage.get_node("kb1", "e0")
    assert node["props"]["description"] == "描述一；描述二"


def test_summary_retry_helper_returns_none_after_two_failures():
    import asyncio

    service = GraphCommunityBuildService(
        adapter=_adapter_with_clusters(), summary_service=_AlwaysFailSummary(),
    )
    out = asyncio.run(service._summarize_with_retry(
        Community(id="c", level=0, entity_ids=["e0"]), [], []
    ))
    assert out is None

"""图检索前置步骤单测：默认关闭 / 实体链接 / fail-open / trace / 延迟埋点。"""
import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from rag_workbench.engine.graph.domain_adapter import GraphDomainAdapter
from rag_workbench.engine.graph.models import Entity, Relation, Source
from rag_workbench.rag.services.retrieval.graph_retrieve import (
    extract_entity_candidates,
    link_query_entities,
    resolve_graph_id,
    retrieve_graph_evidence,
)
from rag_workbench.tests.engine.graph.storage_fake import InMemoryGraphStorage

SRC = Source(doc_id="d1", chunk_id="c1", quote="原文依据")


def _retrieval_config(**overrides):
    base = {
        "enable_graph_retrieve": True,
        "graph_max_hops": 2,
        "graph_result_limit": 20,
        "graph_edge_type_allowlist": [],
        "graph_id": None,
        "graph_store": "neo4j",
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _adapter_with_triangle() -> GraphDomainAdapter:
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities(
        "kb1",
        [
            Entity(id="a", name="张三丰", type="人物", sources=[SRC]),
            Entity(id="b", name="张翠山", type="人物", sources=[SRC]),
        ],
    )
    adapter.upsert_relations(
        "kb1",
        [Relation(id="r1", type="师承", from_entity_id="a", to_entity_id="b", sources=[SRC])],
    )
    return adapter


async def test_disabled_by_default_returns_skipped():
    items, trace = await retrieve_graph_evidence(
        "张三丰的徒弟是谁", _retrieval_config(enable_graph_retrieve=False)
    )
    assert items == []
    assert trace == {"status": "skipped"}


async def test_linked_query_returns_must_recall_items():
    items, trace = await retrieve_graph_evidence(
        "张三丰的徒弟是谁", _retrieval_config(graph_id="kb1"), adapter=_adapter_with_triangle()
    )
    assert trace["status"] == "ok"
    assert len(items) == 1
    item = items[0]
    assert item.id == "graph:r1"
    assert item.custom_fields["source"] == "graph"
    assert item.custom_fields["must_recall"] is True
    assert item.custom_fields["doc_id"] == "d1"
    assert "张三丰 -[师承]-> 张翠山" in item.content


async def test_no_linked_entity_returns_no_link():
    items, trace = await retrieve_graph_evidence(
        "爱因斯坦提出了相对论", _retrieval_config(graph_id="kb1"), adapter=_adapter_with_triangle()
    )
    assert items == []
    assert trace["status"] == "no_link"


async def test_adapter_failure_fails_open():
    broken = MagicMock(spec=GraphDomainAdapter)
    broken.link_entities.side_effect = RuntimeError("neo4j down")
    items, trace = await retrieve_graph_evidence(
        "张三丰的徒弟是谁", _retrieval_config(), adapter=broken
    )
    assert items == []
    assert trace["status"] == "error"
    assert "neo4j down" in trace["error"]


async def test_graph_id_resolution_priority():
    explicit = _retrieval_config(graph_id="g_explicit")
    assert resolve_graph_id(explicit, {"collection_name": "kb_snapshot"}) == "g_explicit"
    assert resolve_graph_id(_retrieval_config(), {"collection_name": "kb_snapshot"}) == "kb_snapshot"
    assert resolve_graph_id(_retrieval_config(), {"collection_id": "cid"}) == "cid"
    assert resolve_graph_id(_retrieval_config(), None) == "default"


async def test_explicit_graph_id_scopes_lookup():
    # 图数据挂在 kb1；显式指定其他作用域应链接不到
    items, trace = await retrieve_graph_evidence(
        "张三丰的徒弟是谁",
        _retrieval_config(graph_id="kb_other"),
        adapter=_adapter_with_triangle(),
    )
    assert items == []
    assert trace["status"] == "no_link"


def test_extract_entity_candidates_dedupes_and_caps():
    candidates = extract_entity_candidates("张三丰的徒弟是谁")
    assert "张三丰" in candidates  # 无分隔中文问句也能抽出实体子串
    assert candidates[0] == "张三丰的徒弟是谁"  # 首位长串优先
    assert len(candidates) == len(set(candidates))
    assert len(candidates) <= 96
    assert extract_entity_candidates("english only text") == []


def test_extract_entity_candidates_early_position_preferred():
    # 长问句中靠前出现的实体名不会被后面的子串挤出名额
    candidates = extract_entity_candidates("武当派结盟了哪些门派以及还和谁有往来")
    assert "武当派" in candidates


def test_extract_entity_candidates_substring_semantics():
    # 重复子串只保留一次；跨段去重
    candidates = extract_entity_candidates("武当派与少林派，武当派在湖北")
    assert candidates.count("武当派") == 1
    assert "少林派" in candidates


def test_result_limit_caps_blocks():
    # 武当派 → 少林派/峨眉派/昆仑派 3 条关系，limit=2 只保留 2 块
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities(
        "kb1",
        [
            Entity(id="wd", name="武当派", type="门派", sources=[SRC]),
            Entity(id="sl", name="少林派", type="门派", sources=[SRC]),
            Entity(id="em", name="峨眉派", type="门派", sources=[SRC]),
            Entity(id="kl", name="昆仑派", type="门派", sources=[SRC]),
        ],
    )
    adapter.upsert_relations(
        "kb1",
        [
            Relation(id=f"r{i}", type="结盟", from_entity_id="wd", to_entity_id=t, sources=[SRC])
            for i, t in enumerate(["sl", "em", "kl"])
        ],
    )
    items, trace = asyncio.run(
        retrieve_graph_evidence(
            "武当派结盟了哪些门派", _retrieval_config(graph_result_limit=2, graph_id="kb1"), adapter=adapter
        )
    )
    assert len(items) == 2
    assert trace["block_count"] == 2


def _adapter_with_entities(graph_id: str, names: list[tuple[str, str, list[str]]]) -> GraphDomainAdapter:
    """按 (id, name, aliases) 批量建实体。"""
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities(
        graph_id,
        [Entity(id=eid, name=name, type="人物", aliases=aliases, sources=[SRC]) for eid, name, aliases in names],
    )
    return adapter


def test_link_deoverlap_prefers_longer_span():
    # 「张三」与「张三丰」都在图中且都能命中：同一起点的重叠跨度只留长者
    adapter = _adapter_with_entities(
        "kb1", [("zs", "张三", []), ("zsf", "张三丰", [])]
    )
    selected, trace = link_query_entities(adapter, "kb1", "张三丰的徒弟是谁")
    assert [e.name for e in selected] == ["张三丰"]
    assert trace["linked"] == 2 and trace["selected"][0]["id"] == "zsf"


def test_link_keeps_non_overlapping_entities():
    adapter = _adapter_with_entities(
        "kb1", [("zsf", "张三丰", []), ("ls", "李四", [])]
    )
    selected, _ = link_query_entities(adapter, "kb1", "张三丰和李四是什么关系")
    assert {e.name for e in selected} == {"张三丰", "李四"}


def test_link_early_position_preferred_under_cap():
    # 配额 2：位置靠前的实体优先占据名额，靠后的被挤出
    names = [("e1", "武当派", []), ("e2", "少林派", []), ("e3", "峨眉派", [])]
    adapter = _adapter_with_entities("kb1", names)
    selected, _ = link_query_entities(
        adapter, "kb1", "武当派少林派峨眉派谁更早成立", max_entities=2
    )
    assert [e.name for e in selected] == ["武当派", "少林派"]


def test_link_matches_via_alias():
    # name 不在问句中，但别名「康熙」在——按别名命中并取别名跨度
    adapter = _adapter_with_entities("kb1", [("xy", "玄烨", ["康熙", "清圣祖"])])
    selected, trace = link_query_entities(adapter, "kb1", "康熙做了什么事")
    assert [e.name for e in selected] == ["玄烨"]
    assert trace["selected"][0]["id"] == "xy"


def test_trace_carries_latency_timings():
    # G2 收尾埋点：总耗时 + link/expand/serialize 分相耗时（毫秒）
    items, trace = asyncio.run(
        retrieve_graph_evidence(
            "张三丰的徒弟是谁",
            _retrieval_config(graph_id="kb1"),
            adapter=_adapter_with_triangle(),
        )
    )
    assert trace["status"] == "ok"
    assert trace["elapsed_ms"] >= 0
    timings = trace["link"]["timings"]
    assert timings["link_ms"] >= 0
    assert timings["expand_ms"] >= 0
    assert timings["serialize_ms"] >= 0

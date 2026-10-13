"""graph_global 检索路径单测（轻图内核）：双路召回/扩展/降级/fail-open。"""
import asyncio
from types import SimpleNamespace
from typing import Any, Dict, List

from foundation.engine.provider.graph.domain_adapter import GraphDomainAdapter
from foundation.engine.provider.graph.models import Entity, Relation, Source
from foundation.domains.qa.services.retrieval.graph_global_retrieve import (
    retrieve_global_evidence,
)
from tests.foundation.engine.provider.graph.storage_fake import InMemoryGraphStorage

SRC = Source(doc_id="d1", chunk_id="c1", quote="韩立放出辟邪神雷灭掉了墨大夫")


def _setup_graph() -> GraphDomainAdapter:
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    entities = [
        Entity(id="e1", name="韩立", type="人物", sources=[SRC]),
        Entity(id="e2", name="墨大夫", type="人物",
               props={"description": "七玄门医师"}, sources=[SRC]),
    ]
    relations = [
        Relation(id="r1", type="击杀", from_entity_id="e1", to_entity_id="e2",
                 sources=[SRC]),
    ]
    adapter.upsert_entities("kb1", entities)
    adapter.upsert_relations("kb1", relations)
    return adapter


class _Hit:
    def __init__(self, content: str, score: float, fields: Dict[str, Any]):
        self.content = content
        self.score = score
        self.custom_fields = fields


class _Resp:
    def __init__(self, results: List[_Hit]):
        self.results = results


class _FakeStore:
    """按 expr 的 ref_type 返回预设命中。"""

    def __init__(self, entity_hits=None, relation_hits=None):
        self.entity_hits = entity_hits or []
        self.relation_hits = relation_hits or []
        self.queries: List[Dict[str, Any]] = []

    def similarity_search(self, collection, vector, top_k=10, expr=None):
        self.queries.append({"collection": collection, "expr": expr})
        hits = (
            self.entity_hits if (expr or "").find("entity") >= 0
            else self.relation_hits
        )
        return _Resp(list(hits[:top_k]))


class _KeywordService:
    def __init__(self, result: Dict[str, List[str]] = None, raise_exc: Exception = None):
        self.result = result if result is not None else {
            "ll_keywords": ["韩立"], "hl_keywords": ["击杀"],
        }
        self.raise_exc = raise_exc
        self.calls: List[str] = []

    async def extract(self, query_text: str):
        self.calls.append(query_text)
        if self.raise_exc:
            raise self.raise_exc
        return self.result


async def _embed(texts: List[str]) -> List[List[float]]:
    return [[0.1, 0.2, 0.3, 0.4] for _ in texts]


def _config(**over):
    base = {
        "enable_graph_retrieve": True,
        "graph_id": "kb1",
        "graph_store": "neo4j",
        "graph_source_enrich": False,
        "graph_global_result_limit": 8,
        "graph_global_vector_top_k": 16,
    }
    base.update(over)
    return SimpleNamespace(**base)


async def test_skipped_when_disabled():
    items, trace = await retrieve_global_evidence(
        "q", _config(enable_graph_retrieve=False))
    assert items == [] and trace["status"] == "skipped"


async def test_full_flow_relation_block_produced():
    adapter = _setup_graph()
    store = _FakeStore(
        entity_hits=[_Hit("韩立（人物）", 0.9, {"ref_type": "entity", "ref_id": "e1"})],
        relation_hits=[_Hit("韩立 -[击杀]-> 墨大夫：…", 0.85,
                            {"ref_type": "relation", "ref_id": "r1",
                             "from_id": "e1", "to_id": "e2"})],
    )
    kw = _KeywordService()
    items, trace = await retrieve_global_evidence(
        "韩立如何击杀墨大夫", _config(), keyword_service=kw,
        embed_fn=_embed, store=store, adapter=adapter,
    )
    assert trace["status"] == "ok"
    assert kw.calls == ["韩立如何击杀墨大夫"]
    # 关系块在前（向量分 0.85），实体行补充在后
    rel_items = [i for i in items if i.custom_fields["ref_type"] == "relation"]
    ent_items = [i for i in items if i.custom_fields["ref_type"] == "entity"]
    assert rel_items and rel_items[0].id == "graph:grel:r1"
    assert "韩立 -[击杀]-> 墨大夫" in rel_items[0].content
    assert ent_items and ent_items[0].id == "graph:gent:e1"
    # 双路向量查询打到同一集合并按 ref_type 过滤
    assert {q["expr"] for q in store.queries} == {
        'ref_type == "entity"', 'ref_type == "relation"'}
    assert trace["keywords"] == {"ll": ["韩立"], "hl": ["击杀"], "degraded": False}


async def test_keyword_failure_degrades_to_query_text():
    adapter = _setup_graph()
    store = _FakeStore(
        entity_hits=[_Hit("韩立（人物）", 0.9, {"ref_type": "entity", "ref_id": "e1"})],
    )
    kw = _KeywordService(raise_exc=RuntimeError("LLM 超时"))
    embedded: List[List[str]] = []

    async def embed(texts):
        embedded.append(list(texts))
        return [[0.1, 0.2, 0.3, 0.4] for _ in texts]

    items, trace = await retrieve_global_evidence(
        "韩立如何击杀墨大夫", _config(), keyword_service=kw,
        embed_fn=embed, store=store, adapter=adapter,
    )
    assert trace["keywords"]["degraded"] is True
    # 降级后两路都用检索句原文
    assert embedded[0] == ["韩立如何击杀墨大夫", "韩立如何击杀墨大夫"]
    assert items  # 实体路仍产出


async def test_keyword_timeout_degrades_without_blocking_global_path(monkeypatch):
    class _SlowKeywordService:
        async def extract(self, query_text: str):
            await asyncio.sleep(0.05)
            return {"ll_keywords": ["韩立"], "hl_keywords": ["击杀"]}

    monkeypatch.setenv("GRAPH_GLOBAL_KEYWORD_TIMEOUT_SECONDS", "0.001")
    store = _FakeStore(
        entity_hits=[_Hit("韩立（人物）", 0.9, {"ref_type": "entity", "ref_id": "e1"})],
    )
    items, trace = await retrieve_global_evidence(
        "韩立如何击杀墨大夫", _config(), keyword_service=_SlowKeywordService(),
        embed_fn=_embed, store=store, adapter=_setup_graph(),
    )
    assert items
    assert trace["keywords"]["degraded"] is True
    assert trace["keywords"]["timeout"] is True


async def test_embedding_timeout_returns_a_stage_specific_fail_open_trace(monkeypatch):
    async def _slow_embed(_texts):
        await asyncio.sleep(0.05)
        return [[0.1] for _ in range(2)]

    monkeypatch.setenv("GRAPH_GLOBAL_EMBED_TIMEOUT_SECONDS", "0.001")
    items, trace = await retrieve_global_evidence(
        "q", _config(), keyword_service=_KeywordService(),
        embed_fn=_slow_embed, store=_FakeStore(), adapter=_setup_graph(),
    )
    assert items == []
    assert trace["status"] == "timeout"
    assert trace["stage"] == "query_embedding"


async def test_no_vector_hits_returns_no_link():
    adapter = _setup_graph()
    store = _FakeStore()
    items, trace = await retrieve_global_evidence(
        "q", _config(), keyword_service=_KeywordService(),
        embed_fn=_embed, store=store, adapter=adapter,
    )
    assert items == [] and trace["status"] == "no_link"


async def test_relation_hit_without_expansion_object_via_pair_edges():
    """关系向量命中但展开未覆盖时，种子对直达边补齐关系对象。"""
    adapter = _setup_graph()
    store = _FakeStore(
        relation_hits=[_Hit("韩立 -[击杀]-> 墨大夫：…", 0.9,
                            {"ref_type": "relation", "ref_id": "r1",
                             "from_id": "e1", "to_id": "e2"})],
    )
    items, trace = await retrieve_global_evidence(
        "韩立如何击杀墨大夫", _config(), keyword_service=_KeywordService(),
        embed_fn=_embed, store=store, adapter=adapter,
    )
    assert trace["status"] == "ok"
    assert any(i.id == "graph:grel:r1" for i in items)


async def test_store_exception_fails_open():
    class _BoomStore:
        def similarity_search(self, *a, **kw):
            raise RuntimeError("向量库不可用")

    items, trace = await retrieve_global_evidence(
        "q", _config(), keyword_service=_KeywordService(),
        embed_fn=_embed, store=_BoomStore(), adapter=_setup_graph(),
    )
    assert items == [] and trace["status"] == "error"


async def test_missing_embed_fn_reports_error():
    items, trace = await retrieve_global_evidence(
        "q", _config(), keyword_service=_KeywordService(),
        embed_fn=None, store=_FakeStore(), adapter=_setup_graph(),
    )
    assert items == [] and trace["status"] == "error"
    assert "embed_fn" in trace["error"]

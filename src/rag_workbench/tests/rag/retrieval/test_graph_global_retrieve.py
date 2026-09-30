"""graph_global 检索路径单测（G3）：选择/下钻/补充/状态/fail-open。"""
from types import SimpleNamespace

from rag_workbench.rag.services.retrieval.graph_global_retrieve import (
    retrieve_global_evidence,
    _select_community_blocks,
)


def _cfg(**overrides):
    base = {
        "enable_graph_retrieve": True,
        "graph_id": "kb1",
        "graph_store": "neo4j",
        "graph_global_result_limit": 8,
        "graph_global_top_communities": 5,
        "graph_global_entity_supplement": 3,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _hit(ref_id, score, ref_type="community", level=0, parent_id="", title="t"):
    return SimpleNamespace(
        id=f"row-{ref_id}",
        content=f"内容-{ref_id}",
        score=score,
        custom_fields={
            "ref_type": ref_type, "ref_id": ref_id, "level": level,
            "parent_id": parent_id, "title": title,
        },
    )


class _Store:
    def __init__(self, community_hits, entity_hits, error=None):
        self.community_hits = community_hits
        self.entity_hits = entity_hits
        self.error = error
        self.calls = []

    def similarity_search(self, collection, vector, top_k=10, expr=None, output_fields=None, **kw):
        from types import SimpleNamespace as NS

        self.calls.append((collection, expr, top_k))
        if self.error:
            raise RuntimeError(self.error)
        hits = self.community_hits if "community" in expr else self.entity_hits
        return NS(results=hits[:top_k])


async def _embed(texts):
    return [[0.0] * 4 for _ in texts]


def test_selection_prefers_coarsest_and_drills():
    hits = [
        _hit("child1", 0.9, level=1, parent_id="top1"),
        _hit("top1", 0.8, level=0),
        _hit("top2", 0.7, level=0),
        _hit("deep", 0.99, level=2),
    ]
    picked, trace = _select_community_blocks(hits, top_communities=5, slots=8)
    ids = [h.custom_fields["ref_id"] for h in picked]
    # 最粗层（level 0）优先；顶级最优 top1 的最优子社区 child1 随行（下钻）
    assert ids[0] == "top1" and "child1" in ids and "top2" in ids
    assert trace["drilled"] == 1


async def test_retrieve_ok_builds_items_with_trace():
    store = _Store(
        community_hits=[_hit("top1", 0.9), _hit("top2", 0.8)],
        entity_hits=[_hit("e1", 0.7, ref_type="entity")],
    )
    items, trace = await retrieve_global_evidence(
        "中美经贸关系", _cfg(), {"collection_name": "kb1"}, embed_fn=_embed, store=store
    )
    assert trace["status"] == "ok"
    assert trace["collection"] == "kb1_graphrag"
    assert trace["elapsed_ms"] >= 0 and trace["timings"]["embed_ms"] >= 0
    assert items[0].id == "graph:gcom:top1"
    assert items[0].custom_fields["source"] == "graph"
    assert items[0].custom_fields["ref_type"] == "community"
    assert items[-1].id == "graph:gent:e1"
    assert {c[1] for c in store.calls} == {'ref_type == "community"', 'ref_type == "entity"'}


async def test_no_hits_returns_no_link():
    store = _Store(community_hits=[], entity_hits=[])
    items, trace = await retrieve_global_evidence(
        "问题", _cfg(), None, embed_fn=_embed, store=store
    )
    assert items == [] and trace["status"] == "no_link"


async def test_disabled_returns_skipped():
    items, trace = await retrieve_global_evidence(
        "问题", _cfg(enable_graph_retrieve=False), None, embed_fn=_embed, store=_Store([], [])
    )
    assert items == [] and trace == {"status": "skipped"}


async def test_store_error_fails_open():
    store = _Store([], [], error="collection not found")
    items, trace = await retrieve_global_evidence(
        "问题", _cfg(), None, embed_fn=_embed, store=store
    )
    assert items == [] and trace["status"] == "error"
    assert "collection not found" in trace["error"]


async def test_missing_embed_fn_reports_error():
    items, trace = await retrieve_global_evidence(
        "问题", _cfg(), None, embed_fn=None, store=_Store([], [])
    )
    assert items == [] and trace["status"] == "error"
    assert "embed_fn" in trace["error"]

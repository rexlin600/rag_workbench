"""G4 P0-A 图证据源文回捞单测：引用收集 / 拼接去重 / 旋钮 / fail-open。"""
from types import SimpleNamespace

from rag_workbench.rag.services.retrieval.graph_source_enrich import (
    collect_source_refs,
    enrich_graph_items,
    enrich_with_source_text,
    fetch_source_texts,
)
from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem


def _item(rank: int, chunk_id: str = "", content: str = "") -> VectorSearchResultItem:
    return VectorSearchResultItem(
        id=f"graph:r{rank}",
        content=content or f"块{rank}",
        score=0.0,
        rank=rank,
        custom_fields={"source": "graph", "chunk_id": chunk_id},
    )


def _config(**overrides):
    base = {
        "graph_source_enrich": True,
        "graph_source_enrich_top_k": 8,
        "graph_source_enrich_max_chars": 800,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


class _FakeStore:
    def __init__(self, texts=None, fetch_by_doc_id=True):
        self._texts = texts or {}
        self.caps = SimpleNamespace(fetch_by_doc_id=fetch_by_doc_id)

    def get_capabilities(self):
        return self.caps

    def get_vectors_by_doc_ids(self, collection, doc_ids):
        return {
            cid: SimpleNamespace(content=text)
            for cid, text in self._texts.items()
            if cid in doc_ids
        }


def test_collect_source_refs_dedup_and_order():
    items = [_item(1, "c2"), _item(2, "c1"), _item(3, "c2"), _item(4, ""), _item(5, "c1")]
    assert collect_source_refs(items, top_k=5) == ["c2", "c1"]
    # top_k 截断作用于块序
    assert collect_source_refs(items, top_k=1) == ["c2"]


def test_enrich_appends_source_text_once_per_chunk():
    items = [_item(1, "c1", "韩立 -[击杀]-> 墨大夫"), _item(2, "c1", "韩立 -[修炼]-> 长春功")]
    items, stats = enrich_graph_items(
        items, {"c1": "韩立以一缕寒光迅猛刺向墨大夫小腹将其击杀。"}, top_k=8, max_chars=800
    )
    assert "\n原文：韩立以一缕寒光" in items[0].content
    assert items[0].custom_fields["source_enriched"] is True
    # 同 chunk 第二个引用块不重复注入
    assert "\n原文：" not in items[1].content
    assert stats == {
        "enriched": 1, "dup_skipped": 1, "missing": 0, "chars_appended": 21,
    }


def test_enrich_truncates_to_max_chars():
    items = [_item(1, "c1")]
    items, stats = enrich_graph_items(items, {"c1": "长" * 2000}, top_k=8, max_chars=500)
    assert len(items[0].content) == len("块1\n原文：") + 500
    assert stats["chars_appended"] == 500


def test_enrich_missing_text_keeps_block_intact():
    items = [_item(1, "cX"), _item(2, "")]
    items, stats = enrich_graph_items(items, {"cY": "别的块"}, top_k=8, max_chars=800)
    assert items[0].content == "块1"
    assert stats["enriched"] == 0 and stats["missing"] == 1


def test_fetch_source_texts_respects_capability_and_missing():
    store = _FakeStore({"c1": "原文一"}, fetch_by_doc_id=False)
    assert fetch_source_texts(store, "kb1", ["c1"]) == {}
    store2 = _FakeStore({"c1": "原文一"})
    assert fetch_source_texts(store2, "kb1", ["c1", "cX"]) == {"c1": "原文一"}


async def test_enrich_with_source_text_disabled_and_error_paths():
    items = [_item(1, "c1")]
    # 旋钮关闭
    out, trace = await enrich_with_source_text(
        items, _config(graph_source_enrich=False), store=_FakeStore({"c1": "文"}), collection="kb1"
    )
    assert trace == {"status": "disabled"} and out[0].content == "块1"
    # store 缺席 / 集合为空 → skipped
    _, trace = await enrich_with_source_text(items, _config(), store=None, collection="kb1")
    assert trace == {"status": "skipped"}
    _, trace = await enrich_with_source_text(items, _config(), store=_FakeStore(), collection="")
    assert trace == {"status": "skipped"}
    # 反查抛错 → fail-open 保原块
    class _Boom:
        def get_vectors_by_doc_ids(self, *a, **k):
            raise RuntimeError("milvus down")

        def get_capabilities(self):
            return SimpleNamespace(fetch_by_doc_id=True)

    out, trace = await enrich_with_source_text(items, _config(), store=_Boom(), collection="kb1")
    assert trace["status"] == "error" and out[0].content == "块1"


async def test_enrich_with_source_text_happy_path():
    items = [_item(1, "c1", "三元组一"), _item(2, "c2", "三元组二"), _item(3, "c3", "三元组三")]
    out, trace = await enrich_with_source_text(
        items, _config(graph_source_enrich_top_k=2), store=_FakeStore({"c1": "文一", "c3": "文三"}), collection="kb1"
    )
    assert trace["status"] == "ok" and trace["refs"] == 2
    assert "文一" in out[0].content
    # top_k=2：第三块不参与富化
    assert "文三" not in out[2].content

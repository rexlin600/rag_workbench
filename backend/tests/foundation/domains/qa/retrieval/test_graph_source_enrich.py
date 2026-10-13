"""图证据源文回捞单测：引用收集 / 拼接去重 / 旋钮 / fail-open。"""
from types import SimpleNamespace

from foundation.domains.qa.services.retrieval.graph_source_enrich import (
    _item_quote,
    _quote_fragments,
    _window_around,
    collect_source_refs,
    enrich_graph_items,
    enrich_with_source_text,
    fetch_source_texts,
    text_unit_supplement,
)
from foundation.domains.qa.services.retrieval.search_types import VectorSearchResultItem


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
        "anchor_hit": 0,
    }


def test_enrich_truncates_to_max_chars():
    items = [_item(1, "c1")]
    items, stats = enrich_graph_items(items, {"c1": "长" * 2000}, top_k=8, max_chars=500)
    assert len(items[0].content) == len("块1\n原文：") + 500
    assert stats["anchor_hit"] == 0  # 无引文 → 头部截断
    assert stats["chars_appended"] == 500


def test_enrich_missing_text_keeps_block_intact():
    items = [_item(1, "cX"), _item(2, "")]
    items, stats = enrich_graph_items(items, {"cY": "别的块"}, top_k=8, max_chars=800)
    assert items[0].content == "块1"
    assert stats["enriched"] == 0 and stats["missing"] == 1


def test_fetch_source_texts_prefers_ref_chunk_id_join():
    """图溯源键连接：优先 get_vectors_by_ref_chunk_ids（跨产物 ID 不同源）。"""

    class _RefStore:
        def __init__(self):
            self.ref_called = False
            self.doc_called = False

        def get_vectors_by_ref_chunk_ids(self, collection, refs):
            self.ref_called = True
            return {"c1": SimpleNamespace(content="经 ref 的原文")}

        def get_capabilities(self):
            return SimpleNamespace(fetch_by_doc_id=True)

        def get_vectors_by_doc_ids(self, collection, ids):
            self.doc_called = True
            return {"c1": SimpleNamespace(content="经 embedding_id 的原文")}

    store = _RefStore()
    assert fetch_source_texts(store, "kb1", ["c1"]) == {"c1": "经 ref 的原文"}
    assert store.ref_called and not store.doc_called
    # ref 通道未命中 → 回退 embedding_id 通道（旧集合兼容）

    class _RefMissStore(_RefStore):
        def get_vectors_by_ref_chunk_ids(self, collection, refs):
            return {}

    store2 = _RefMissStore()
    assert fetch_source_texts(store2, "kb1", ["c1"]) == {"c1": "经 embedding_id 的原文"}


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


def test_window_around_anchor_covers_deep_answer_span():
    """引文锚点开窗：答案句在深处的 parent 块不再被头部截断丢弃。"""
    text = "起" * 1200 + "一缕寒光迅猛刺向他小腹将其击杀" + "尾" * 700
    # 锚点=引文片段，窗口 = 锚点前 200 + 后 600 → 击杀句必在窗口内
    win = _window_around(text, "一缕寒光迅猛刺向他小腹", 800)
    assert len(win) == 800
    assert "一缕寒光迅猛刺向他小腹将其击杀" in win
    # 锚点未命中 / 空锚点 → 头部截断（旧兜底）
    assert _window_around(text, "不存在的锚点", 800) == text[:800]
    assert _window_around(text, "", 800) == text[:800]


def test_quote_fragments_and_item_quote_parsing():
    item = _item(1, "c1", "韩立 -[击杀]-> 墨大夫\n依据：一缕寒光...迅猛的刺向他小腹...差点大出血")
    assert _item_quote(item) == "一缕寒光...迅猛的刺向他小腹...差点大出血"
    frags = _quote_fragments(_item_quote(item))
    assert frags[0] == "迅猛的刺向他小腹"  # 最长片段优先
    assert _item_quote(_item(2, "c2", "无引文块")) == ""


def test_enrich_uses_anchor_window_for_long_parent_chunk():
    """富化走锚点窗口：parent 长块的深处证据段进入注入内容。"""
    parent = "铺垫" * 600 + "。寒光一闪刺穿小腹完成击杀。" + "后文" * 400
    item = _item(1, "c1", "甲 -[击杀]-> 乙\n依据：寒光一闪刺穿小腹")
    items, stats = enrich_graph_items(
        items=[item], texts={"c1": parent}, top_k=8, max_chars=400
    )
    assert "寒光一闪刺穿小腹完成击杀" in items[0].content
    assert stats["anchor_hit"] == 1


def _hit(cid: str, content: str, score: float = 0.8):
    return SimpleNamespace(
        content=content, score=score,
        custom_fields={"ref_chunk_id": cid},
    )


class _SearchStore:
    def __init__(self, hits):
        self._hits = hits
        self.calls = []

    def similarity_search(self, collection, query_vector, top_k=10, expr=None, **kw):
        self.calls.append({"collection": collection, "expr": expr, "top_k": top_k})
        return SimpleNamespace(results=self._hits)


async def test_text_unit_supplement_selects_and_marks_ref_type():
    store = _SearchStore([_hit("c1", "印度大米出口禁令内容", 0.9), _hit("c2", "无关", 0.3)])

    async def embed(texts):
        return [[0.1, 0.2]]

    items, trace = await text_unit_supplement(
        "印度出台了哪项禁令", embed, store, "kb1", ["c1", "c2", "c9"],
        top_k=2, max_chars=800,
    )
    assert trace["status"] == "ok" and trace["selected"] == 2
    assert items[0].id == "graph:text:c1"
    assert items[0].custom_fields["ref_type"] == "text_unit"
    assert items[0].custom_fields["must_recall"] is True
    # 候选限定在实体关联块集合内（expr 过滤）
    assert 'ref_chunk_id in' in store.calls[0]["expr"]
    assert '"c1"' in store.calls[0]["expr"] and '"c9"' in store.calls[0]["expr"]


async def test_text_unit_supplement_skips_when_disabled_or_missing_deps():
    async def embed(texts):
        return [[0.1]]

    # top_k=0 / 空 chunk / 无 store / 无 embed → skipped
    for kwargs in (
        dict(top_k=0, store=None, embed_fn=None, chunk_ids=["c1"]),
        dict(top_k=6, store=None, embed_fn=embed, chunk_ids=["c1"]),
        dict(top_k=6, store=_SearchStore([]), embed_fn=None, chunk_ids=["c1"]),
        dict(top_k=6, store=_SearchStore([]), embed_fn=embed, chunk_ids=[]),
    ):
        items, trace = await text_unit_supplement(
            "q", kwargs["embed_fn"], kwargs["store"], "kb1", kwargs["chunk_ids"],
            top_k=kwargs["top_k"], max_chars=800,
        )
        assert items == [] and trace["status"] == "skipped"

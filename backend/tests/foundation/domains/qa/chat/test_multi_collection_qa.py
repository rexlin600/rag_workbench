"""同租户多 Collection 问答（路径 A）：集合组并行召回 + RRF 融合 + 来源透传。"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from foundation.domains.qa.schemas.chat.req.document_qa_req import DocumentQARequest
from foundation.domains.qa.services.chat import qa_service as qa_module
from foundation.domains.qa.services.chat.qa_service import DocumentQAService
from foundation.domains.qa.services.retrieval import graph_orchestrator
from foundation.domains.qa.services.retrieval.rrf import fuse_multi_collection
from foundation.domains.qa.services.retrieval.search_types import (
    VectorSearchResponseData,
    VectorSearchResultItem,
)


def _retrieval_config(**overrides):
    base = {
        "adaptive_routing": None,
        "retrieval_mode": "hybrid",
        "enable_hybrid_search": True,
        "enable_rerank": False,
        "enable_parent_context": False,
        "similarity_threshold": None,
        "top_k": 6,
        "retrieve_n": 50,
        "rerank_top_n": 6,
        "rerank_threshold": 0.5,
        "hybrid_fallback_strategy": "dense_only",
        "sparse_quota_terms": 0,
        "sparse_quota_top_k": 3,
        "enable_graph_retrieve": False,
        "graph_max_hops": 2,
        "graph_result_limit": 20,
        "graph_edge_type_allowlist": [],
        "graph_id": None,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _request(question: str, **overrides) -> DocumentQARequest:
    payload = {
        "provider": "Milvus",
        "vector_db_name": "db",
        "collection_name": "kb_main",
        "question": question,
        "embedding_provider": "Alibaba",
        "embedding_model": "text-embedding-v4",
    }
    payload.update(overrides)
    return DocumentQARequest(**payload)


def _response(items):
    return VectorSearchResponseData(results=items, total=len(items))


def _item(item_id: str, content: str = "") -> VectorSearchResultItem:
    return VectorSearchResultItem(
        id=item_id, content=content or f"内容-{item_id}", score=0.9, rank=1
    )


def _install(monkeypatch, search_impl):
    """安装 _prepare_qa_context 依赖桩：图路关闭，检索执行可编程。"""
    service = DocumentQAService(AsyncMock())

    async def _no_snapshot(request):
        return None

    monkeypatch.setattr(service, "_apply_session_kb_snapshot", _no_snapshot)

    resolver = MagicMock()
    resolver.resolve_for_agent = AsyncMock(
        return_value=SimpleNamespace(
            retrieval_config=_retrieval_config(),
            rewrite_llm=None,
            rewrite_scene=None,
            rewrite_prompt_template=None,
            intent_llm=None,
            intent_llm_config=SimpleNamespace(llm_parameters={}),
            intent_prompt_template=None,
            rerank_model=None,
        )
    )
    monkeypatch.setattr(qa_module, "QAConfigResolver", MagicMock(return_value=resolver))
    monkeypatch.setattr(graph_orchestrator, "graph_paths_available", AsyncMock(return_value=set()))

    search_mock = AsyncMock(side_effect=search_impl)
    monkeypatch.setattr(qa_module, "_search_service", SimpleNamespace(search=search_mock))
    return service, search_mock


async def test_multi_collection_fanout_fuses_and_stamps_source(monkeypatch):
    """主集合 + 副集合各一路召回：RRF 融合、id 防撞前缀、来源集合透传。"""

    async def search_impl(request, session=None, recorder=None, must_recall_items=None):
        if request.collection_name == "kb_main":
            return _response([_item("1", "主集合证据甲"), _item("2", "主集合证据乙")])
        return _response([_item("1", "副集合证据丙"), _item("9", "副集合证据丁")])

    service, search_mock = _install(monkeypatch, search_impl)
    ctx = await service._prepare_qa_context(
        _request("量子计算进展", collection_names=["kb_other"])
    )

    assert search_mock.await_count == 2, "主/副集合应各调用一次检索"
    called_collections = [c.args[0].collection_name for c in search_mock.await_args_list]
    assert sorted(called_collections) == ["kb_main", "kb_other"]
    ids = [item.id for item in ctx.search_results.results]
    # 跨集合同主键（"1"）不互相吞并：前缀区分
    assert "kb_main::1" in ids and "kb_other::1" in ids
    stamps = {
        item.id: (item.custom_fields or {}).get("collection_name")
        for item in ctx.search_results.results
    }
    assert stamps["kb_other::1"] == "kb_other"
    assert stamps["kb_main::2"] == "kb_main"


async def test_multi_collection_extra_failure_fails_open(monkeypatch):
    """副集合检索失败 fail-open 跳过；主集合结果不受影响。"""

    async def search_impl(request, session=None, recorder=None, must_recall_items=None):
        if request.collection_name == "kb_main":
            return _response([_item("1", "主集合证据甲")])
        raise RuntimeError("milvus down")

    service, search_mock = _install(monkeypatch, search_impl)
    ctx = await service._prepare_qa_context(
        _request("量子计算进展", collection_names=["kb_bad"])
    )
    ids = [item.id for item in ctx.search_results.results]
    assert ids == ["kb_main::1"], "副集合失败应跳过，主集合证据保留"


async def test_multi_collection_primary_failure_raises(monkeypatch):
    """主集合失败不降级吞错：与单集合语义一致（如实报错）。"""

    async def search_impl(request, session=None, recorder=None, must_recall_items=None):
        if request.collection_name == "kb_main":
            raise RuntimeError("primary down")
        return _response([_item("9", "副集合证据")])

    service, _ = _install(monkeypatch, search_impl)
    import pytest

    with pytest.raises(RuntimeError, match="primary down"):
        await service._prepare_qa_context(
            _request("量子计算进展", collection_names=["kb_other"])
        )


async def test_single_collection_request_skips_fanout(monkeypatch):
    """未传 collection_names：单次检索（现状行为零改动）。"""

    async def search_impl(request, session=None, recorder=None, must_recall_items=None):
        return _response([_item("1", "主集合证据甲")])

    service, search_mock = _install(monkeypatch, search_impl)
    ctx = await service._prepare_qa_context(_request("量子计算进展"))
    assert search_mock.await_count == 1
    assert search_mock.await_args.args[0].collection_name == "kb_main"
    # 单集合不过融合层：id 不加前缀（现状行为零改动）
    assert [i.id for i in ctx.search_results.results] == ["1"]


def test_fuse_multi_collection_dedup_across_collections():
    """融合层：前缀防撞 + 等权 RRF 交错 + 单集合透传。"""
    a_items = [_item("1", "A1"), _item("2", "A2")]
    b_items = [_item("1", "B1"), _item("2", "B2")]
    fused = fuse_multi_collection(
        [("kb_a", a_items), ("kb_b", b_items)], limit=4
    )
    ids = [i.id for i in fused]
    assert len(fused) == 4, "跨集合同主键不得互吞"
    assert set(ids) == {"kb_a::1", "kb_a::2", "kb_b::1", "kb_b::2"}
    # 单集合输入：透传截断，不加前缀扰动
    single = fuse_multi_collection([("kb_a", a_items)], limit=1)
    assert [i.id for i in single] == ["kb_a::1"]

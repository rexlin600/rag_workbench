"""QA 服务级 global / graph 模式端到端：纯图双路契约 + 回退泛化。"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from foundation.domains.qa.services.chat import qa_service as qa_module
from foundation.domains.qa.services.retrieval import graph_orchestrator
from foundation.domains.qa.services.chat.qa_service import DocumentQAService
from foundation.domains.qa.services.retrieval.search_types import VectorSearchResultItem
from foundation.domains.qa.schemas.chat.req.document_qa_req import DocumentQARequest

from tests.foundation.domains.qa.chat.test_qa_local_mode import (
    _request,
    _retrieval_config,
    _search_response,
    _vector_item,
)


def _install(
    monkeypatch, graph_paths, search_results, global_items=None, global_error=False,
    retrieval_config=None,
):
    """依赖桩：可用路径集合 / 检索执行 / global 检索 / 嵌入通道。"""
    service = DocumentQAService(AsyncMock())

    async def _no_snapshot(request):
        return None

    monkeypatch.setattr(service, "_apply_session_kb_snapshot", _no_snapshot)

    resolver = MagicMock()
    resolver.resolve_active = AsyncMock(
        return_value=SimpleNamespace(
            retrieval_config=retrieval_config or _retrieval_config(),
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
    monkeypatch.setattr(
        graph_orchestrator, "graph_paths_available", AsyncMock(return_value=set(graph_paths))
    )
    search_mock = AsyncMock(return_value=_search_response(search_results))
    monkeypatch.setattr(qa_module, "_search_service", SimpleNamespace(search=search_mock))

    if global_items is None:
        global_items = []
    global_trace = (
        {"status": "error", "error": "boom"} if global_error
        else {
            "status": "ok" if global_items else "no_link",
            "graph_id": "kb1",
            "collection": "kb1_graphrag",
            "block_count": len(global_items),
            "elapsed_ms": 12.0,
        }
    )
    global_mock = AsyncMock(return_value=(global_items, global_trace))
    monkeypatch.setattr(graph_orchestrator, "retrieve_global_evidence", global_mock)
    embed_mock = AsyncMock(return_value=AsyncMock())
    monkeypatch.setattr(graph_orchestrator, "create_embed_fn", embed_mock)
    return service, search_mock, global_mock


def _community_item() -> VectorSearchResultItem:
    return VectorSearchResultItem(
        id="graph:gcom:c0",
        content="中美经贸摩擦\n该社区围绕中美经贸议题…",
        score=0.9,
        rank=1,
        custom_fields={"source": "graph", "ref_type": "community", "ref_id": "c0",
                       "must_recall": True},
    )


async def test_global_hit_builds_pure_graph_request(monkeypatch):
    service, search_mock, global_mock = _install(
        monkeypatch, ["graph_global"], [_vector_item("v1")], global_items=[_community_item()]
    )
    ctx = await service._prepare_qa_context(
        _request("中美经贸的整体态势如何", retrieval_mode="global")
    )
    assert ctx.requested_mode == "global" and ctx.effective_mode == "global"
    request = search_mock.await_args.args[0]
    assert request.graph_only is True
    assert request.enable_hybrid_search is False
    assert request.rerank_provider is None
    # 社区证据块经 must-recall 进池
    assert search_mock.await_args.kwargs["must_recall_items"] == [_community_item()]
    # global 检索拿到了嵌入通道
    assert global_mock.await_args.kwargs["embed_fn"] is not None


async def test_global_no_hit_falls_back_to_hybrid(monkeypatch):
    service, search_mock, _ = _install(
        monkeypatch, ["graph_global"], [_vector_item("v1")], global_items=[]
    )
    ctx = await service._prepare_qa_context(
        _request("随便问问", retrieval_mode="global")
    )
    assert ctx.requested_mode == "global" and ctx.effective_mode == "hybrid"
    assert search_mock.await_args.args[0].graph_only is False
    assert search_mock.await_args.args[0].enable_hybrid_search is True


async def test_global_error_falls_back_to_hybrid(monkeypatch):
    service, search_mock, _ = _install(
        monkeypatch, ["graph_global"], [_vector_item("v1")], global_error=True
    )
    ctx = await service._prepare_qa_context(
        _request("中美经贸", retrieval_mode="global")
    )
    assert ctx.effective_mode == "hybrid"


async def test_graph_mode_runs_both_paths_and_merges(monkeypatch):
    """graph 模式（纯图双路）：local + global 证据块合并入池，不触发回退。"""
    local_item = VectorSearchResultItem(
        id="graph:r1", content="甲 -[同盟]-> 乙", score=0.0, rank=1,
        custom_fields={"source": "graph", "must_recall": True},
    )

    async def _local_hit(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return [local_item], {"status": "ok", "graph_id": "kb1", "block_count": 1, "elapsed_ms": 5.0}

    monkeypatch.setattr(graph_orchestrator, "retrieve_graph_evidence", _local_hit)
    service, search_mock, global_mock = _install(
        monkeypatch, ["graph_local", "graph_global"], [_vector_item("v1")],
        global_items=[_community_item()],
    )
    ctx = await service._prepare_qa_context(
        _request("中美经贸与相关人物", retrieval_mode="graph")
    )
    assert ctx.requested_mode == "graph" and ctx.effective_mode == "graph"
    request = search_mock.await_args.args[0]
    assert request.graph_only is True
    pool = search_mock.await_args.kwargs["must_recall_items"]
    assert local_item in pool and _community_item() in pool


async def test_graph_mode_both_empty_falls_back(monkeypatch):
    async def _local_no(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return [], {"status": "no_link", "graph_id": "kb1", "block_count": 0}

    monkeypatch.setattr(graph_orchestrator, "retrieve_graph_evidence", _local_no)
    service, search_mock, _ = _install(
        monkeypatch, ["graph_local", "graph_global"], [_vector_item("v1")], global_items=[]
    )
    ctx = await service._prepare_qa_context(
        _request("无关问题", retrieval_mode="graph")
    )
    assert ctx.effective_mode == "hybrid"


async def test_graph_mode_local_only_path_partial(monkeypatch):
    """仅图谱产物（无社区产物）：graph 收缩为 local 半边执行。"""
    async def _local_hit(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return [_vector_item("graph:r1")], {"status": "ok", "block_count": 1}

    monkeypatch.setattr(graph_orchestrator, "retrieve_graph_evidence", _local_hit)
    service, search_mock, global_mock = _install(
        monkeypatch, ["graph_local"], [_vector_item("v1")]
    )
    ctx = await service._prepare_qa_context(
        _request("人物关系", retrieval_mode="graph")
    )
    assert ctx.requested_mode == "graph" and ctx.effective_mode == "local"
    global_mock.assert_not_awaited()


async def test_graph_mode_dual_path_quota_merge(monkeypatch):
    """：双路并跑时 global 摘要块保底注入配额（防被 local 挤占）。"""
    local_items = [
        _vector_item(f"graph:r{i}") for i in range(20)
    ]

    async def _local_hit(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return local_items, {"status": "ok", "graph_id": "kb1", "block_count": 20}

    monkeypatch.setattr(graph_orchestrator, "retrieve_graph_evidence", _local_hit)
    global_items = [_community_item() for _ in range(11)]
    service, search_mock, _ = _install(
        monkeypatch, ["graph_local", "graph_global"], [_vector_item("v1")],
        global_items=global_items,
        retrieval_config=_retrieval_config(graph_global_inject_quota=6),
    )
    ctx = await service._prepare_qa_context(
        _request("中美经贸与相关人物", retrieval_mode="graph")
    )
    assert ctx.effective_mode == "graph"
    pool = search_mock.await_args.kwargs["must_recall_items"]
    # top_k=15、配额 6：local 保 9 席 + global 保 6 席，总长不超 top_k
    assert len(pool) == 15
    assert sum(1 for i in pool if str(i.id).startswith("graph:gcom:")) == 6
    assert sum(1 for i in pool if not str(i.id).startswith("graph:gcom:")) == 9
    # local（直达证据）在前，global 摘要在后
    assert str(pool[0].id).startswith("graph:r")
    assert str(pool[-1].id).startswith("graph:gcom:")


async def test_graph_mode_quota_disabled_keeps_legacy_merge(monkeypatch):
    """配额 0 = 关闭配比：local 全量优先截断（旧行为）。"""
    local_items = [_vector_item(f"graph:r{i}") for i in range(20)]

    async def _local_hit(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return local_items, {"status": "ok", "graph_id": "kb1", "block_count": 20}

    monkeypatch.setattr(graph_orchestrator, "retrieve_graph_evidence", _local_hit)
    service, search_mock, _ = _install(
        monkeypatch, ["graph_local", "graph_global"], [_vector_item("v1")],
        global_items=[_community_item() for _ in range(11)],
        retrieval_config=_retrieval_config(graph_global_inject_quota=0),
    )
    ctx = await service._prepare_qa_context(
        _request("中美经贸与相关人物", retrieval_mode="graph")
    )
    pool = search_mock.await_args.kwargs["must_recall_items"]
    assert len(pool) == 31  # 不做配比，全量拼接（下游截断决定）


async def test_graph_mode_three_pool_quota_merge(monkeypatch):
    """三池配比——关系块 / text units / global 各自保底席位。"""
    rel_items = [_vector_item(f"graph:r{i}") for i in range(20)]
    text_items = [
        VectorSearchResultItem(
            id=f"graph:text:t{i}", content="文本单元", score=0.8, rank=0,
            custom_fields={"source": "graph", "ref_type": "text_unit", "must_recall": True},
        )
        for i in range(6)
    ]

    async def _local_hit(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return [*rel_items, *text_items], {
            "status": "ok", "graph_id": "kb1", "block_count": 26,
        }

    monkeypatch.setattr(graph_orchestrator, "retrieve_graph_evidence", _local_hit)
    global_items = [_community_item() for _ in range(11)]
    service, search_mock, _ = _install(
        monkeypatch, ["graph_local", "graph_global"], [_vector_item("v1")],
        global_items=global_items,
        retrieval_config=_retrieval_config(
            graph_global_inject_quota=6, graph_text_unit_top_k=6,
        ),
    )
    await service._prepare_qa_context(_request("中美经贸", retrieval_mode="graph"))
    pool = search_mock.await_args.kwargs["must_recall_items"]
    # top_k=15：关系块保 3（15-6-6）+ text 6 + global 6
    assert len(pool) == 15
    kinds = [
        "text" if str(i.id).startswith("graph:text:") else
        ("gcom" if str(i.id).startswith("graph:gcom:") else "rel")
        for i in pool
    ]
    assert kinds.count("rel") == 3 and kinds.count("text") == 6 and kinds.count("gcom") == 6
    # 关系块在前、text 居中、global 殿后
    assert kinds[0] == "rel" and kinds[-1] == "gcom"


async def test_local_mode_text_units_get_reserved_slots(monkeypatch):
    """local 模式：text units 保底席位不被关系块挤占（top_k 截断线外）。"""
    rel_items = [_vector_item(f"graph:r{i}") for i in range(20)]
    text_items = [
        VectorSearchResultItem(
            id=f"graph:text:t{i}", content="文本单元", score=0.8, rank=0,
            custom_fields={"source": "graph", "ref_type": "text_unit", "must_recall": True},
        )
        for i in range(6)
    ]

    async def _local_hit(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return [*rel_items, *text_items], {"status": "ok", "block_count": 26}

    monkeypatch.setattr(graph_orchestrator, "retrieve_graph_evidence", _local_hit)
    service, search_mock, _ = _install(
        monkeypatch, ["graph_local"], [_vector_item("v1")],
        retrieval_config=_retrieval_config(graph_text_unit_top_k=6),
    )
    await service._prepare_qa_context(_request("某问题", retrieval_mode="local"))
    pool = search_mock.await_args.kwargs["must_recall_items"]
    # top_k=15：关系 9 + text 6
    assert len(pool) == 15
    assert sum(1 for i in pool if str(i.id).startswith("graph:text:")) == 6

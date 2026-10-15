"""QA 服务级 local 模式端到端：纯图路契约 + no_link fail-open 回退 hybrid。

行为验收：
- local 模式图路命中 → 纯图检索请求（graph_only、must_recall 保送；开精排时
  保留 rerank 但阈值置空——见 test_retrieval_modes 的纯图精排契约）；
- local 模式链接失败 → fail-open 回退 hybrid（检索请求含 dense+sparse，
  effective_mode=hybrid 且 requested_mode 保留用户请求）。
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from foundation.domains.qa.schemas.chat.req.document_qa_req import DocumentQARequest
from foundation.domains.qa.services.chat import qa_service as qa_module
from foundation.domains.qa.services.chat.qa_service import DocumentQAService
from foundation.domains.qa.services.retrieval import graph_orchestrator
from foundation.domains.qa.services.retrieval.search_types import VectorSearchResultItem


def _retrieval_config(**overrides):
    base = {
        "adaptive_routing": None,
        "retrieval_mode": "hybrid",
        "enable_hybrid_search": True,
        "enable_rerank": False,
        "enable_parent_context": False,
        "similarity_threshold": None,
        "top_k": 15,
        "retrieve_n": 50,
        "rerank_top_n": 15,
        "rerank_threshold": 0.5,
        "hybrid_fallback_strategy": "rrf",
        "sparse_quota_terms": 3,
        "sparse_quota_top_k": 20,
        "enable_graph_retrieve": True,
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
        "collection_name": "kb1",
        "question": question,
        "embedding_provider": "Zhipu",
        "embedding_model": "text-embedding-v4",
    }
    payload.update(overrides)
    return DocumentQARequest(**payload)


def _search_response(results):
    resp = MagicMock()
    resp.results = results
    resp.execution_time = 12.0
    resp.rerank_tokens = 0
    return resp


def _vector_item(item_id: str) -> VectorSearchResultItem:
    return VectorSearchResultItem(id=item_id, content="候选内容", score=0.9, rank=1)


def _graph_item() -> VectorSearchResultItem:
    return VectorSearchResultItem(
        id="graph:r1",
        content="张三丰 -[师承]-> 张翠山",
        score=0.0,
        rank=1,
        custom_fields={"source": "graph", "doc_id": "d1", "chunk_id": "c1", "must_recall": True},
    )


def _install(monkeypatch, graph_evidence, search_results):
    """安装 _prepare_qa_context 依赖桩：配置解析 / 图可用性 / 图检索 / 检索执行。"""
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
    monkeypatch.setattr(graph_orchestrator, "graph_paths_available", AsyncMock(return_value=True))
    monkeypatch.setattr(graph_orchestrator, "retrieve_graph_evidence", graph_evidence)

    search_mock = AsyncMock(return_value=_search_response(search_results))
    monkeypatch.setattr(qa_module, "_search_service", SimpleNamespace(search=search_mock))
    return service, search_mock


async def test_local_hit_builds_pure_graph_request(monkeypatch):
    async def _graph_hit(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return [_graph_item()], {
            "status": "ok",
            "graph_id": "kb1",
            "block_count": 1,
            "elapsed_ms": 8.0,
        }

    service, search_mock = _install(monkeypatch, _graph_hit, [_vector_item("v1")])
    ctx = await service._prepare_qa_context(_request("张三丰的徒弟是谁", retrieval_mode="local"))

    assert ctx.requested_mode == "local" and ctx.effective_mode == "local"
    request = search_mock.await_args.args[0]
    # 纯图路契约：跳过向量/稀疏；本夹具 enable_rerank=False 故无精排
    assert request.graph_only is True
    assert request.enable_hybrid_search is False
    assert request.rerank_provider is None and request.rerank_model is None
    # 图证据块经 must-recall 通道进入候选池
    assert search_mock.await_args.kwargs["must_recall_items"] == [_graph_item()]


async def test_local_no_link_falls_back_to_hybrid(monkeypatch):
    async def _graph_no_link(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return [], {"status": "no_link", "graph_id": "kb1", "block_count": 0}

    service, search_mock = _install(monkeypatch, _graph_no_link, [_vector_item("v1")])
    ctx = await service._prepare_qa_context(_request("今天有什么新闻", retrieval_mode="local"))

    # fail-open：requested 保留 local，effective 收缩为 hybrid
    assert ctx.requested_mode == "local" and ctx.effective_mode == "hybrid"
    request = search_mock.await_args.args[0]
    assert request.graph_only is False
    assert request.enable_hybrid_search is True
    assert search_mock.await_args.kwargs["must_recall_items"] == []


async def test_local_graph_error_falls_back_to_hybrid(monkeypatch):
    async def _graph_error(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return [], {"status": "error", "error": "neo4j down"}

    service, search_mock = _install(monkeypatch, _graph_error, [_vector_item("v1")])
    ctx = await service._prepare_qa_context(_request("张三丰的徒弟是谁", retrieval_mode="local"))

    assert ctx.effective_mode == "hybrid"
    assert search_mock.await_args.args[0].graph_only is False


async def test_local_all_empty_returns_no_hit(monkeypatch):
    """回退 hybrid 后仍空池：如实走「未命中知识库」提前返回，不伪造答案。"""

    async def _graph_no_link(query_text, retrieval_config, kb_snapshot, adapter=None, **kwargs):
        return [], {"status": "no_link", "graph_id": "kb1", "block_count": 0}

    service, search_mock = _install(monkeypatch, _graph_no_link, [])
    ctx = await service._prepare_qa_context(_request("今天有什么新闻", retrieval_mode="local"))

    assert ctx.early_reason == "no_retrieval_hit"
    assert search_mock.await_args.args[0].graph_only is False

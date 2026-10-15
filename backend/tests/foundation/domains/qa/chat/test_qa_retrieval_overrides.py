"""QA 服务级检索快照覆盖 + force_rag 契约（评测与问答编排解耦）。

覆盖两条行为：
- retrieval_overrides（评测按 run 快照传入）合并后生效：检索请求按快照参数
  执行，且不污染 resolve_active 返回的共享缓存对象（模块级 TTL 缓存）；
- force_rag 落地 schema 契约：跳过意图分类与自适应早退，编排开启自适应路由
  时评测题也不会因 no_retrieval 意图得到空上下文（此前为死标志）。
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from foundation.domains.qa.schemas.chat.req.document_qa_req import DocumentQARequest
from foundation.domains.qa.services.chat import qa_service as qa_module
from foundation.domains.qa.services.chat.qa_service import (
    DocumentQAService,
    _merge_retrieval_overrides,
)
from foundation.domains.qa.services.retrieval import graph_orchestrator
from foundation.domains.qa.services.retrieval.search_types import VectorSearchResultItem


def _retrieval_config(**overrides):
    # hybrid_fallback_strategy 用 DTO 合法值：快照合并会整体过 RetrievalConfig 校验
    base = {
        "adaptive_routing": None,
        "retrieval_mode": "hybrid",
        "enable_hybrid_search": True,
        "enable_rerank": False,
        "enable_parent_context": False,
        "similarity_threshold": 0.0,
        "top_k": 15,
        "retrieve_n": 50,
        "rerank_top_n": 15,
        "rerank_threshold": 0.5,
        "hybrid_fallback_strategy": "dense_only",
        "sparse_quota_terms": 2,
        "sparse_quota_top_k": 3,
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


def _install(monkeypatch, *, adaptive_routing=None):
    """安装 _prepare_qa_context 依赖桩，返回 (service, search_mock, resolved桩)。"""
    service = DocumentQAService(AsyncMock())

    async def _no_snapshot(request):
        return None

    monkeypatch.setattr(service, "_apply_session_kb_snapshot", _no_snapshot)

    resolved_stub = SimpleNamespace(
        retrieval_config=_retrieval_config(adaptive_routing=adaptive_routing),
        rewrite_llm=None,
        rewrite_scene=None,
        rewrite_prompt_template=None,
        intent_llm=None,
        intent_llm_config=SimpleNamespace(llm_parameters={}),
        intent_prompt_template=None,
        rerank_model=None,
    )
    resolver = MagicMock()
    resolver.resolve_for_agent = AsyncMock(return_value=resolved_stub)
    monkeypatch.setattr(qa_module, "QAConfigResolver", MagicMock(return_value=resolver))
    monkeypatch.setattr(graph_orchestrator, "graph_paths_available", AsyncMock(return_value=True))
    monkeypatch.setattr(
        graph_orchestrator, "retrieve_graph_evidence", AsyncMock(return_value=([], {"status": "skip"}))
    )

    resp = MagicMock()
    resp.results = [
        VectorSearchResultItem(id="v1", content="候选内容", score=0.9, rank=1)
    ]
    resp.execution_time = 12.0
    resp.rerank_tokens = 0
    search_mock = AsyncMock(return_value=resp)
    monkeypatch.setattr(qa_module, "_search_service", SimpleNamespace(search=search_mock))
    return service, search_mock, resolved_stub


class TestRetrievalOverridesMerge:
    async def test_overrides_take_effect_in_search_request(self, monkeypatch):
        service, search_mock, resolved_stub = _install(monkeypatch)
        await service._prepare_qa_context(
            _request("韩立是谁", retrieval_overrides={"top_k": 7, "retrieve_n": 40})
        )
        req = search_mock.await_args.args[0]
        assert req.top_k == 7
        # hybrid 开宽召回：recall_top_k 取快照 retrieve_n
        assert req.recall_top_k == 40
        # 编排桩（缓存共享对象）不被污染
        assert resolved_stub.retrieval_config.top_k == 15
        assert resolved_stub.retrieval_config.retrieve_n == 50

    async def test_no_overrides_keeps_orchestration_values(self, monkeypatch):
        service, search_mock, _ = _install(monkeypatch)
        await service._prepare_qa_context(_request("韩立是谁"))
        req = search_mock.await_args.args[0]
        assert req.top_k == 15
        assert req.recall_top_k == 50

    async def test_rerank_override_reloads_rerank_model(self, monkeypatch):
        service, search_mock, _ = _install(monkeypatch)
        fake_rerank = SimpleNamespace(
            id=9, provider="Jina", model_name="rerank-v2", parameters={},
            is_enabled=True, deleted_flag=False, model_display_name="Jina Rerank",
        )

        async def fake_get_by_id(self, rid):
            return fake_rerank if rid == 9 else None

        monkeypatch.setattr(
            "foundation.domains.ai_config.services.rerank_config_service"
            ".RerankConfigService.get_by_id",
            fake_get_by_id,
        )
        await service._prepare_qa_context(
            _request("韩立是谁", retrieval_overrides={"enable_rerank": True, "rerank_model_id": 9})
        )
        req = search_mock.await_args.args[0]
        assert req.rerank_provider == "Jina"
        assert req.rerank_model == "rerank-v2"

    async def test_rerank_disabled_by_override_clears_model(self, monkeypatch):
        service, search_mock, resolved_stub = _install(monkeypatch)
        resolved_stub.rerank_model = SimpleNamespace(id=1, provider="X", model_name="m")
        await service._prepare_qa_context(
            _request("韩立是谁", retrieval_overrides={"enable_rerank": False})
        )
        req = search_mock.await_args.args[0]
        assert req.rerank_provider is None
        assert req.rerank_model is None


class TestMergeRetrievalOverridesUnit:
    def test_merges_and_keeps_base_intact(self):
        from foundation.domains.qa.schemas.dto.qa_config_sections_dto import (
            RetrievalConfig,
        )

        base = RetrievalConfig.model_validate({"top_k": 10})
        merged = _merge_retrieval_overrides(base, {"top_k": 3, "graph_max_hops": 1})
        assert merged.top_k == 3
        assert merged.graph_max_hops == 1
        assert base.top_k == 10  # 原实例不被修改

    def test_unknown_field_rejected(self):
        from foundation.domains.qa.schemas.dto.qa_config_sections_dto import (
            RetrievalConfig,
        )

        base = RetrievalConfig.model_validate({})
        with pytest.raises(Exception):
            _merge_retrieval_overrides(base, {"bogus_field": 1})

    def test_no_overrides_returns_same_object(self):
        obj = object()
        assert _merge_retrieval_overrides(obj, None) is obj
        assert _merge_retrieval_overrides(obj, {}) is obj


class TestForceRagSkipsAdaptiveRouting:
    async def test_force_rag_skips_intent_classification_and_early_exit(self, monkeypatch):
        service, search_mock, _ = _install(
            monkeypatch, adaptive_routing=SimpleNamespace(enabled=True)
        )
        classify = AsyncMock(return_value="no_retrieval")
        monkeypatch.setattr(service, "_classify_intent", classify)

        # 评测请求：意图恒为 rag，仍执行检索，contexts 不为空
        ctx = await service._prepare_qa_context(_request("今天天气如何", force_rag=True))
        classify.assert_not_awaited()
        assert ctx.search_results is not None
        assert ctx.early_reason != "no_retrieval_hit"

        # 普通请求：自适应早退正常生效（对照，证明门控只作用于 force_rag）
        ctx2 = await service._prepare_qa_context(_request("今天天气如何"))
        classify.assert_awaited_once()
        assert ctx2.search_results is None

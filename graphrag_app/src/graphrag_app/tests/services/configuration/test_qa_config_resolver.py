import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from graphrag_app.models.qa_config_defaults import QAConfigDefaults
from graphrag_app.schemas.common.runtime_config import LLMRuntimeConfig, RerankRuntimeConfig
from graphrag_app.services.configuration.qa_config_resolver import (
    QAConfigResolver,
    ResolvedQAConfig,
    invalidate_qa_config_cache,
)
from graphrag_app.services.configuration import qa_config_resolver as _module


@pytest.fixture(autouse=True)
def clear_resolver_cache():
    invalidate_qa_config_cache()
    yield
    invalidate_qa_config_cache()


@pytest.fixture
def mock_session():
    return AsyncMock()


def _make_llm_runtime(llm_id=1, provider="openai", model_name="gpt-4"):
    runtime = LLMRuntimeConfig(
        id=llm_id,
        provider=provider,
        model_name=model_name,
        model_display_name="GPT-4",
        base_url=None,
        api_key_env="OPENAI_API_KEY",
        max_input_tokens=None,
        max_output_tokens=None,
        context_window=None,
        supports_reasoning=False,
        supports_streaming=True,
        supports_vision=False,
        supports_function=False,
        default_parameters={},
        provider_extra={},
        extra_headers=None,
        is_enabled=True,
        deleted_flag=False,
    )
    return runtime


def _make_qa_defaults(cfg_id=1, with_rerank=False, with_expansion=False):
    cfg = MagicMock(spec=QAConfigDefaults)
    cfg.id = cfg_id
    cfg.is_active = True
    cfg.deleted_flag = False
    cfg.updated_at = datetime(2024, 1, 1)
    cfg.answer_llm_config = {"llm_config_id": 1, "prompt_template_mode": "system"}
    cfg.retrieval_config = {
        "retrieve_n": 100, "top_k": 10, "similarity_threshold": 0.0,
        "enable_rerank": with_rerank,
        "rerank_model_id": 1 if with_rerank else None,
        "rerank_top_n": 5, "rerank_threshold": 0.0,
        "enable_hybrid_search": False, "hybrid_fallback_strategy": "dense_only",
        "query_expansion_enabled": with_expansion, "query_expansion_count": 2,
        "expansion_scene": {"llm_config_id": 2, "llm_parameters": {}} if with_expansion else None,
        "rewrite_scene": None,
    }
    cfg.memory_config = {
        "enabled": True, "related_top_n": 3, "scan_limit_turns": 3,
        "denoise_enabled": True, "dedup_threshold": 0.9, "relevance_min_score": 0.5,
        "coreference_detection_enabled": True, "rewrite_context_min_score": 0.3,
        "session_history_scan_enabled": False, "session_history_max_messages": 2000,
        "summary_scene": None,
    }
    cfg.intent_llm_config = {}
    cfg.fast_llm_config = None
    return cfg


def _mock_exec(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    return r


class TestQAConfigResolver:
    async def test_resolve_active_returns_resolved_config(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))
        llm_runtime = _make_llm_runtime()

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert isinstance(result, ResolvedQAConfig)
        assert result.answer_llm is llm_runtime

    async def test_resolve_active_context_reorder_default_on(self, mock_session):
        # 配置中未声明 context_reorder 时，解析器默认开启（min_chunks=3）
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))
        llm_runtime = _make_llm_runtime()

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst
            result = await resolver.resolve_active()

        assert result.context_reorder is not None
        assert result.context_reorder.enabled is True
        assert result.context_reorder.min_chunks == 3
        # 未启用 self_check 时为 None
        assert result.self_check_cfg is None
        assert result.self_check_llm is None

    async def test_resolve_active_self_check_enabled_loads_llm(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        qa_defaults.retrieval_config["self_check"] = {
            "enabled": True, "llm_config_id": 9, "llm_parameters": {}, "max_retries": 2,
        }
        qa_defaults.retrieval_config["context_reorder"] = {"enabled": False, "min_chunks": 4}
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))
        llm_runtime = _make_llm_runtime()

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst
            result = await resolver.resolve_active()

        assert result.self_check_cfg is not None
        assert result.self_check_cfg.enabled is True
        assert result.self_check_cfg.max_retries == 2
        assert result.self_check_llm is llm_runtime
        # 显式关闭重排
        assert result.context_reorder.enabled is False
        assert result.context_reorder.min_chunks == 4

    async def test_resolve_active_uses_cache_on_second_call(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))
        llm_runtime = _make_llm_runtime()

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            await resolver.resolve_active()
            await resolver.resolve_active()

        assert mock_session.execute.await_count == 1

    async def test_resolve_active_raises_when_no_config(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_exec(None))

        with pytest.raises(ValueError, match="未找到激活的 QA 默认配置"):
            await resolver.resolve_active()

    async def test_resolve_active_with_rerank(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults(with_rerank=True)
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))
        llm_runtime = _make_llm_runtime()
        rerank_runtime = RerankRuntimeConfig(
            id=1, provider="cohere", model_name="rerank-v3",
            model_display_name="Rerank v3", parameters={},
            is_enabled=True, deleted_flag=False
        )

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ) as mock_rerank_cls:
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            mock_rerank_inst = AsyncMock()
            mock_rerank_inst.get_by_id = AsyncMock(return_value=rerank_runtime)
            mock_rerank_cls.return_value = mock_rerank_inst

            result = await resolver.resolve_active()

        assert result.rerank_model is rerank_runtime

    async def test_resolve_active_with_expansion_scene(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults(with_expansion=True)
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))

        answer_llm = _make_llm_runtime(1)
        expansion_llm = _make_llm_runtime(2, model_name="gpt-3.5-turbo")

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(side_effect=[answer_llm, expansion_llm])
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.expansion_llm is expansion_llm

    def test_invalidate_cache_clears_resolved_cache(self):
        _module._resolved_cache = (MagicMock(), 9999999.0)
        invalidate_qa_config_cache()
        assert _module._resolved_cache is None

    async def test_resolve_active_retrieval_config_top_k(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))
        llm_runtime = _make_llm_runtime()

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.retrieval_config.top_k == 10
        assert result.retrieval_config.retrieve_n == 100

    async def test_resolve_active_with_prompt_template(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        qa_defaults.answer_llm_config = {
            "llm_config_id": 1,
            "prompt_template_mode": "system",
            "prompt_template_id": 10,
        }

        mock_template = MagicMock()
        mock_template.id = 10
        mock_template.template_code = "rag_qa"
        mock_template.template_name = "RAG QA"
        mock_template.template_type = 1
        mock_template.language = 1
        mock_template.version = "v1.0"
        mock_template.system_prompt = "You are a helpful assistant."
        mock_template.user_prompt_template = "{question} {context}"
        mock_template.variables = {}
        mock_template.description = None
        mock_template.is_enabled = True
        mock_template.deleted_flag = False

        llm_runtime = _make_llm_runtime()
        exec_results = [_mock_exec(qa_defaults), _mock_exec(mock_template)]
        mock_session.execute = AsyncMock(side_effect=exec_results)

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.prompt_template is not None
        assert result.prompt_template.id == 10

    async def test_resolve_active_prompt_template_wrong_type_returns_none(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        qa_defaults.answer_llm_config = {
            "llm_config_id": 1,
            "prompt_template_mode": "system",
            "prompt_template_id": 10,
        }

        mock_template = MagicMock()
        mock_template.id = 10
        mock_template.template_type = 2
        mock_template.is_enabled = True
        mock_template.deleted_flag = False

        exec_results = [_mock_exec(qa_defaults), _mock_exec(mock_template)]
        mock_session.execute = AsyncMock(side_effect=exec_results)
        llm_runtime = _make_llm_runtime()

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.prompt_template is None

    async def test_resolve_active_prompt_template_not_found_returns_none(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        qa_defaults.answer_llm_config = {
            "llm_config_id": 1,
            "prompt_template_mode": "system",
            "prompt_template_id": 99,
        }

        exec_results = [_mock_exec(qa_defaults), _mock_exec(None)]
        mock_session.execute = AsyncMock(side_effect=exec_results)
        llm_runtime = _make_llm_runtime()

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.prompt_template is None

    async def test_resolve_active_with_summary_scene(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        qa_defaults.memory_config = {
            "enabled": True, "related_top_n": 3, "scan_limit_turns": 3,
            "denoise_enabled": True, "dedup_threshold": 0.9, "relevance_min_score": 0.5,
            "coreference_detection_enabled": True, "rewrite_context_min_score": 0.3,
            "session_history_scan_enabled": False, "session_history_max_messages": 2000,
            "summary_scene": {"enabled": True, "llm_config_id": 3, "llm_parameters": {}},
        }
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))

        answer_llm = _make_llm_runtime(1)
        summary_llm = _make_llm_runtime(3, model_name="gpt-3.5-turbo")

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(side_effect=[answer_llm, summary_llm])
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.summary_llm is summary_llm

    async def test_resolve_active_with_rewrite_scene(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        qa_defaults.retrieval_config = {
            "retrieve_n": 100, "top_k": 10, "similarity_threshold": 0.0,
            "enable_rerank": False, "rerank_model_id": None, "rerank_top_n": 5,
            "rerank_threshold": 0.0, "enable_hybrid_search": False,
            "hybrid_fallback_strategy": "dense_only", "query_expansion_enabled": False,
            "query_expansion_count": 2, "expansion_scene": None,
            "rewrite_scene": {"enabled": True, "llm_config_id": 4, "llm_parameters": {}},
        }
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))

        answer_llm = _make_llm_runtime(1)
        rewrite_llm = _make_llm_runtime(4, model_name="gpt-3.5-turbo")

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(side_effect=[answer_llm, rewrite_llm])
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.rewrite_llm is rewrite_llm

    def test_resolved_config_fast_llm_property_returns_rewrite_llm(self):
        from graphrag_app.services.configuration.qa_config_resolver import ResolvedQAConfig
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, IntentLLMConfig, MemoryConfig, RetrievalConfig
        rewrite_llm = _make_llm_runtime(1)
        cfg = ResolvedQAConfig(
            answer_llm_config=AnswerLLMConfig(),
            intent_llm_config=IntentLLMConfig(),
            retrieval_config=RetrievalConfig(),
            memory_config=MemoryConfig(),
            prompt_template=None,
            answer_llm=rewrite_llm,
            intent_llm=None,
            summary_llm=None,
            rewrite_llm=rewrite_llm,
            expansion_llm=None,
            grading_llm=None,
            summary_scene=None,
            rewrite_scene=None,
            grading_scene=None,
            crag_config=None,
            rerank_model=None,
            compression_llm=None,
            compression_scene=None,
        )
        assert cfg.fast_llm is rewrite_llm

    def test_resolved_config_fast_llm_config_with_rewrite_scene(self):
        from graphrag_app.services.configuration.qa_config_resolver import ResolvedQAConfig, RewriteSceneConfig
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, IntentLLMConfig, MemoryConfig, RetrievalConfig
        rewrite_scene = RewriteSceneConfig(enabled=True, llm_config_id=1, llm_parameters={"temperature": 0.5})
        cfg = ResolvedQAConfig(
            answer_llm_config=AnswerLLMConfig(),
            intent_llm_config=IntentLLMConfig(),
            retrieval_config=RetrievalConfig(),
            memory_config=MemoryConfig(),
            prompt_template=None,
            answer_llm=None,
            intent_llm=None,
            summary_llm=None,
            rewrite_llm=None,
            expansion_llm=None,
            grading_llm=None,
            summary_scene=None,
            rewrite_scene=rewrite_scene,
            grading_scene=None,
            crag_config=None,
            rerank_model=None,
            compression_llm=None,
            compression_scene=None,
        )
        fast_llm_config = cfg.fast_llm_config
        assert fast_llm_config.llm_parameters == {"temperature": 0.5}
        assert fast_llm_config.prompt_template_config == []

    def test_resolved_config_fast_llm_config_no_scene_returns_empty(self):
        from graphrag_app.services.configuration.qa_config_resolver import ResolvedQAConfig
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, IntentLLMConfig, MemoryConfig, RetrievalConfig
        cfg = ResolvedQAConfig(
            answer_llm_config=AnswerLLMConfig(),
            intent_llm_config=IntentLLMConfig(),
            retrieval_config=RetrievalConfig(),
            memory_config=MemoryConfig(),
            prompt_template=None,
            answer_llm=None,
            intent_llm=None,
            summary_llm=None,
            rewrite_llm=None,
            expansion_llm=None,
            grading_llm=None,
            summary_scene=None,
            rewrite_scene=None,
            grading_scene=None,
            crag_config=None,
            rerank_model=None,
            compression_llm=None,
            compression_scene=None,
        )
        fast_llm_config = cfg.fast_llm_config
        assert fast_llm_config.llm_parameters == {}

    async def test_resolve_active_with_grading_scene(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        qa_defaults.retrieval_config = {
            "retrieve_n": 100, "top_k": 10, "similarity_threshold": 0.0,
            "enable_rerank": False, "rerank_model_id": None, "rerank_top_n": 5,
            "rerank_threshold": 0.0, "enable_hybrid_search": False,
            "hybrid_fallback_strategy": "dense_only", "query_expansion_enabled": False,
            "query_expansion_count": 2, "expansion_scene": None, "rewrite_scene": None,
            "grading_scene": {
                "enabled": True, "llm_config_id": 5,
                "llm_parameters": {},
            },
        }
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))

        answer_llm = _make_llm_runtime(1)
        grading_llm = _make_llm_runtime(5, model_name="gpt-3.5-turbo")

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(side_effect=[answer_llm, grading_llm])
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.grading_llm is grading_llm
        assert result.grading_scene is not None
        assert result.grading_scene.enabled is True

    async def test_resolve_active_with_crag_config(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        qa_defaults.retrieval_config = {
            "retrieve_n": 100, "top_k": 10, "similarity_threshold": 0.0,
            "enable_rerank": False, "rerank_model_id": None, "rerank_top_n": 5,
            "rerank_threshold": 0.0, "enable_hybrid_search": False,
            "hybrid_fallback_strategy": "dense_only", "query_expansion_enabled": False,
            "query_expansion_count": 2, "expansion_scene": None, "rewrite_scene": None,
            "grading_scene": None,
            "crag_config": {
                "enabled": True,
                "max_correction_rounds": 3,
            },
        }
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))

        answer_llm = _make_llm_runtime(1)

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=answer_llm)
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.crag_config is not None
        assert result.crag_config.enabled is True
        assert result.crag_config.max_correction_rounds == 3

    async def test_resolve_active_crag_disabled_returns_disabled_config(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        qa_defaults.retrieval_config = {
            "retrieve_n": 100, "top_k": 10, "similarity_threshold": 0.0,
            "enable_rerank": False, "rerank_model_id": None, "rerank_top_n": 5,
            "rerank_threshold": 0.0, "enable_hybrid_search": False,
            "hybrid_fallback_strategy": "dense_only", "query_expansion_enabled": False,
            "query_expansion_count": 2, "expansion_scene": None, "rewrite_scene": None,
            "grading_scene": None,
            "crag_config": {
                "enabled": False,
                "max_correction_rounds": 2,
            },
        }
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))

        answer_llm = _make_llm_runtime(1)

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=answer_llm)
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.crag_config is not None
        assert result.crag_config.enabled is False

    async def test_resolve_active_no_crag_config_returns_none(self, mock_session):
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))

        answer_llm = _make_llm_runtime(1)

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=answer_llm)
            mock_llm_cls.return_value = mock_llm_inst

            result = await resolver.resolve_active()

        assert result.crag_config is None

    async def test_resolve_active_cache_expired_reloads(self, mock_session):
        import time
        resolver = QAConfigResolver(mock_session)
        qa_defaults = _make_qa_defaults()
        mock_session.execute = AsyncMock(return_value=_mock_exec(qa_defaults))
        llm_runtime = _make_llm_runtime()

        with patch(
            "graphrag_app.services.configuration.qa_config_resolver.LLMConfigService"
        ) as mock_llm_cls, patch(
            "graphrag_app.services.configuration.qa_config_resolver.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            _module._resolved_cache = (MagicMock(), time.monotonic() - 1.0)
            result = await resolver.resolve_active()

        assert isinstance(result, ResolvedQAConfig)

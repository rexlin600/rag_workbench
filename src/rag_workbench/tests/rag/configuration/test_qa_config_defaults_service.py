"""QAConfigDefaultsService 父块上下文一致性检查单元测试"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag_workbench.rag.services.configuration.qa_config_defaults_service import (
    QAConfigDefaultsService,
)


def _make_service() -> QAConfigDefaultsService:
    return QAConfigDefaultsService(MagicMock())


_KB = {
    "provider": "Zilliz",
    "vector_db_name": "Milvus",
    "collection_name": "knowledge_news",
    "embedding_config_id": 1,
}


def _patch_metadata(enabled: bool):
    mock_meta = MagicMock()
    mock_meta.is_parent_child_enabled = AsyncMock(return_value=enabled)
    return patch(
        "rag_workbench.studio.services.pipeline.collection_resource_service.CollectionMetadataService",
        return_value=mock_meta,
    )


async def test_returns_none_when_parent_context_disabled():
    retrieval = MagicMock(enable_parent_context=False)
    assert await _make_service()._check_parent_context_warning(retrieval, _KB) is None


async def test_returns_none_when_collection_is_parent_child():
    retrieval = MagicMock(enable_parent_context=True)
    with _patch_metadata(enabled=True):
        assert await _make_service()._check_parent_context_warning(retrieval, _KB) is None


async def test_warns_when_collection_not_parent_child():
    retrieval = MagicMock(enable_parent_context=True)
    with _patch_metadata(enabled=False):
        warning = await _make_service()._check_parent_context_warning(retrieval, _KB)
    assert warning is not None
    assert "knowledge_news" in warning
    assert "父子切块" in warning


async def test_returns_none_when_metadata_lookup_fails():
    retrieval = MagicMock(enable_parent_context=True)
    with patch(
        "rag_workbench.studio.services.pipeline.collection_resource_service.CollectionMetadataService",
        side_effect=RuntimeError("boom"),
    ):
        assert await _make_service()._check_parent_context_warning(retrieval, _KB) is None


async def test_skips_when_knowledge_base_incomplete():
    retrieval = MagicMock(enable_parent_context=True)
    assert await _make_service()._check_parent_context_warning(retrieval, {"provider": "Zilliz"}) is None
    assert await _make_service()._check_parent_context_warning(retrieval, None) is None


# ── 评测 LLM 分区（fast_llm_config.eval） ────────────────────────────────────


def _sections_dicts():
    answer = {"llm_config_id": 16, "prompt_template_id": 5}
    retrieval = {"top_k": 10, "retrieve_n": 100, "rerank_top_n": 10}
    fast = {
        "intent": {"llm_config_id": 16},
        "eval": {"llm_config_id": 15, "llm_parameters": {"temperature": 0}},
    }
    return answer, retrieval, fast


def test_parse_sections_reads_eval_section():
    svc = _make_service()
    answer, retrieval, fast = _sections_dicts()
    _, _, eval_llm, _ = svc._parse_sections(answer, retrieval, fast_llm_config=fast)
    assert eval_llm.llm_config_id == 15
    assert eval_llm.llm_parameters == {"temperature": 0}


def test_parse_sections_defaults_eval_when_missing():
    svc = _make_service()
    answer, retrieval, _ = _sections_dicts()
    _, _, eval_llm, _ = svc._parse_sections(answer, retrieval, fast_llm_config={})
    assert eval_llm.llm_config_id is None


async def test_validate_refs_requires_eval_llm():
    from types import SimpleNamespace

    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import EvalLLMConfig

    svc = _make_service()
    answer_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=5)
    intent_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=12)
    retrieval = SimpleNamespace(
        rewrite_scene=None,
        adaptive_routing=None,
        enable_rerank=False,
        enable_parent_context=False,
    )
    with patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
    ) as llm_svc_cls, patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.require_prompt_template"
    ):
        llm_svc_cls.return_value.get_orm_by_id = AsyncMock(
            return_value=SimpleNamespace(deleted_flag=False, is_enabled=True)
        )
        with pytest.raises(ValueError, match="评测 LLM 必须选择 LLM 配置"):
            await svc._validate_refs(
                answer_llm, intent_llm, retrieval,
                fast_llm_config={}, eval_llm=EvalLLMConfig(),
            )


async def test_validate_refs_requires_eval_prompt_template():
    from types import SimpleNamespace

    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import EvalLLMConfig

    svc = _make_service()
    answer_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=5)
    intent_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=12)
    retrieval = SimpleNamespace(
        rewrite_scene=None,
        adaptive_routing=None,
        enable_rerank=False,
        enable_parent_context=False,
    )
    with patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
    ) as llm_svc_cls, patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.require_prompt_template"
    ):
        llm_svc_cls.return_value.get_orm_by_id = AsyncMock(
            return_value=SimpleNamespace(deleted_flag=False, is_enabled=True)
        )
        with pytest.raises(ValueError, match="评测 LLM 必须选择 RAGAS 评测提示词模板"):
            await svc._validate_refs(
                answer_llm, intent_llm, retrieval,
                fast_llm_config={}, eval_llm=EvalLLMConfig(llm_config_id=15, prompt_template_id=None),
            )


async def test_validate_refs_accepts_configured_eval_llm():
    from types import SimpleNamespace

    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import EvalLLMConfig

    svc = _make_service()
    answer_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=5)
    intent_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=12)
    retrieval = SimpleNamespace(
        rewrite_scene=None,
        adaptive_routing=None,
        enable_rerank=False,
        enable_parent_context=False,
    )
    with patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
    ) as llm_svc_cls, patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.require_prompt_template"
    ) as mock_require_prompt:
        llm_svc_cls.return_value.get_orm_by_id = AsyncMock(
            return_value=SimpleNamespace(deleted_flag=False, is_enabled=True)
        )
        await svc._validate_refs(
            answer_llm, intent_llm, retrieval,
            fast_llm_config={},
            eval_llm=EvalLLMConfig(llm_config_id=15, prompt_template_id=71),
        )
        mock_require_prompt.assert_any_await(
            svc.session,
            template_id=71,
            expected_type=20,
            scene_name="评测 LLM ",
        )


# ── 图谱抽取分区（fast_llm_config.graph_extract） ────────────────────────────


def test_parse_graph_extract_reads_section():
    svc = _make_service()
    fast = {
        "intent": {"llm_config_id": 16},
        "graph_extract": {
            "llm_config_id": 9,
            "prompt_template_id": 72,
            "llm_parameters": {"temperature": 0},
        },
    }
    scene = svc._parse_graph_extract(fast)
    assert scene.llm_config_id == 9
    assert scene.prompt_template_id == 72
    assert scene.llm_parameters == {"temperature": 0}


def test_parse_graph_extract_defaults_when_missing():
    assert _make_service()._parse_graph_extract({}).llm_config_id is None


def _graph_extract_retrieval_stub():
    from types import SimpleNamespace

    return SimpleNamespace(
        rewrite_scene=None,
        adaptive_routing=None,
        enable_rerank=False,
        enable_parent_context=False,
    )


async def test_validate_refs_requires_graph_extract_prompt_template():
    from types import SimpleNamespace

    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
        GraphExtractLLMConfig,
    )

    svc = _make_service()
    answer_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=5)
    intent_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=12)
    with patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
    ) as llm_svc_cls, patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.require_prompt_template"
    ):
        llm_svc_cls.return_value.get_orm_by_id = AsyncMock(
            return_value=SimpleNamespace(deleted_flag=False, is_enabled=True)
        )
        with pytest.raises(ValueError, match="图谱抽取 LLM 必须选择图谱抽取提示词模板"):
            await svc._validate_refs(
                answer_llm, intent_llm, _graph_extract_retrieval_stub(),
                fast_llm_config={},
                graph_extract=GraphExtractLLMConfig(llm_config_id=9, prompt_template_id=None),
            )


async def test_validate_refs_accepts_configured_graph_extract():
    from types import SimpleNamespace

    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
        GraphExtractLLMConfig,
    )

    svc = _make_service()
    answer_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=5)
    intent_llm = SimpleNamespace(llm_config_id=16, prompt_template_id=12)
    with patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
    ) as llm_svc_cls, patch(
        "rag_workbench.rag.services.configuration.qa_config_defaults_service.require_prompt_template"
    ) as mock_require_prompt:
        llm_svc_cls.return_value.get_orm_by_id = AsyncMock(
            return_value=SimpleNamespace(deleted_flag=False, is_enabled=True)
        )
        await svc._validate_refs(
            answer_llm, intent_llm, _graph_extract_retrieval_stub(),
            fast_llm_config={},
            graph_extract=GraphExtractLLMConfig(llm_config_id=9, prompt_template_id=72),
        )
        mock_require_prompt.assert_any_await(
            svc.session,
            template_id=72,
            expected_type=19,
            scene_name="图谱抽取 LLM ",
        )

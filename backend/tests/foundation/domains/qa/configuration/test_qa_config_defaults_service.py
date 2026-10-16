"""QAConfigDefaultsService 父块上下文一致性检查单元测试。

阶段 6a：eval / graph_extract / prompt_optimize 三分区已迁 ai_llm_tasks
（系统设置 → 任务模型），本服务的分区解析与校验随之下线，此处仅保留
问答编排自身（应答 / 意图 / 检索场景）的行为测试。
"""
from unittest.mock import AsyncMock, MagicMock, patch

from foundation.domains.qa.services.qa_config_defaults_service import (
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


def _patch_facts(enabled: bool):
    mock_facts_svc = MagicMock()
    mock_facts_svc.is_parent_child_enabled = AsyncMock(return_value=enabled)
    return patch(
        "foundation.domains.pipeline.services.collection_facts_service.CollectionFactsService",
        return_value=mock_facts_svc,
    )


async def test_returns_none_when_parent_context_disabled():
    retrieval = MagicMock(enable_parent_context=False)
    assert await _make_service()._check_parent_context_warning(retrieval, _KB) is None


async def test_returns_none_when_collection_is_parent_child():
    retrieval = MagicMock(enable_parent_context=True)
    with _patch_facts(enabled=True):
        assert await _make_service()._check_parent_context_warning(retrieval, _KB) is None


async def test_warns_when_collection_not_parent_child():
    retrieval = MagicMock(enable_parent_context=True)
    with _patch_facts(enabled=False):
        warning = await _make_service()._check_parent_context_warning(retrieval, _KB)
    assert warning is not None
    assert "knowledge_news" in warning
    assert "父子切块" in warning


async def test_returns_none_when_metadata_lookup_fails():
    retrieval = MagicMock(enable_parent_context=True)
    with patch(
        "foundation.domains.pipeline.services.collection_facts_service.CollectionFactsService",
        side_effect=RuntimeError("boom"),
    ):
        assert await _make_service()._check_parent_context_warning(retrieval, _KB) is None


async def test_skips_when_knowledge_base_incomplete():
    retrieval = MagicMock(enable_parent_context=True)
    assert await _make_service()._check_parent_context_warning(retrieval, {"provider": "Zilliz"}) is None
    assert await _make_service()._check_parent_context_warning(retrieval, None) is None


# ── fast_llm_config 三分区退役（阶段 6a）───────────────────────────────────────


def test_parse_sections_returns_three_tuple_without_eval():
    """_parse_sections 不再解析 eval 分区（评测任务已迁 ai_llm_tasks）。"""
    svc = _make_service()
    answer = {"llm_config_id": 16, "prompt_template_id": 5}
    retrieval = {"top_k": 10, "retrieve_n": 100, "rerank_top_n": 10}
    fast = {
        "intent": {"llm_config_id": 16},
        "eval": {"llm_config_id": 15},  # 存量残留键：解析侧忽略
    }
    result = svc._parse_sections(answer, retrieval, fast_llm_config=fast)
    assert len(result) == 3
    answer_llm, intent_llm, parsed_retrieval = result
    assert intent_llm.llm_config_id == 16
    assert answer_llm.llm_config_id == 16
    assert parsed_retrieval.top_k == 10

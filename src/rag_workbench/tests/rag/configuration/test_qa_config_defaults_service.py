"""QAConfigDefaultsService 父块上下文一致性检查单元测试"""
from unittest.mock import AsyncMock, MagicMock, patch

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

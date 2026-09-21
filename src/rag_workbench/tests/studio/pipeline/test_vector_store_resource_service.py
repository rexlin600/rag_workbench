"""
测试向量数据管理资源服务

验证场景：
- query_vectors 调用策略 query_vectors 方法
- get_vector_by_id 调用策略 get_vector_by_id 方法
- delete_vectors 调用策略 delete_vectors 方法并返回删除数量
- _get_strategy 向量库不存在时抛出 ValueError
- _get_strategy 向量库未启用时抛出 ValueError
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_vector_db_record(enabled=True):
    record = MagicMock()
    record.enable = enabled
    record.provider = "Milvus"
    record.vector_db_name = "Milvus"
    record.parameters = [{"name": "host", "value": "localhost"}]
    return record


class TestGetStrategy:
    @pytest.mark.asyncio
    async def test_raises_when_vector_db_not_found(self):
        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute.return_value = mock_result

        from rag_workbench.studio.services.pipeline.vector_store_resource_service import (
            VectorDataManageService,
        )

        svc = VectorDataManageService(session=session)
        with pytest.raises(ValueError, match="未找到向量数据库"):
            await svc._get_strategy("Milvus", "Milvus")

    @pytest.mark.asyncio
    async def test_raises_when_vector_db_disabled(self):
        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = _make_vector_db_record(enabled=False)
        session.execute.return_value = mock_result

        from rag_workbench.studio.services.pipeline.vector_store_resource_service import (
            VectorDataManageService,
        )

        svc = VectorDataManageService(session=session)
        with pytest.raises(ValueError, match="未启用"):
            await svc._get_strategy("Milvus", "Milvus")


class TestQueryVectors:
    @pytest.mark.asyncio
    async def test_query_vectors_delegates_to_strategy(self):
        mock_list_response = MagicMock()
        mock_strategy = MagicMock()
        mock_strategy.query_vectors.return_value = mock_list_response

        from rag_workbench.studio.services.pipeline.vector_store_resource_service import (
            VectorDataManageService,
        )

        svc = VectorDataManageService(session=AsyncMock())
        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            result = await svc.query_vectors(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                page=1,
                page_size=20,
            )

        assert result is mock_list_response
        mock_strategy.query_vectors.assert_called_once_with(
            collection_name="test_col",
            page=1,
            page_size=20,
            expr=None,
        )

    @pytest.mark.asyncio
    async def test_query_vectors_with_filter_expression(self):
        mock_strategy = MagicMock()
        mock_strategy.query_vectors.return_value = MagicMock()

        from rag_workbench.studio.services.pipeline.vector_store_resource_service import (
            VectorDataManageService,
        )

        svc = VectorDataManageService(session=AsyncMock())
        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            await svc.query_vectors(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="col",
                expr="category == 'news'",
            )

        mock_strategy.query_vectors.assert_called_once_with(
            collection_name="col",
            page=1,
            page_size=20,
            expr="category == 'news'",
        )


class TestGetVectorById:
    @pytest.mark.asyncio
    async def test_get_vector_by_id_returns_result(self):
        mock_query_result = MagicMock()
        mock_strategy = MagicMock()
        mock_strategy.get_vector_by_id.return_value = mock_query_result

        from rag_workbench.studio.services.pipeline.vector_store_resource_service import (
            VectorDataManageService,
        )

        svc = VectorDataManageService(session=AsyncMock())
        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            result = await svc.get_vector_by_id(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                vector_id="vid_001",
            )

        assert result is mock_query_result
        mock_strategy.get_vector_by_id.assert_called_once_with(
            collection_name="test_col",
            vector_id="vid_001",
        )

    @pytest.mark.asyncio
    async def test_get_vector_by_id_returns_none_for_missing(self):
        mock_strategy = MagicMock()
        mock_strategy.get_vector_by_id.return_value = None

        from rag_workbench.studio.services.pipeline.vector_store_resource_service import (
            VectorDataManageService,
        )

        svc = VectorDataManageService(session=AsyncMock())
        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            result = await svc.get_vector_by_id(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="col",
                vector_id="nonexistent",
            )

        assert result is None


class TestDeleteVectors:
    @pytest.mark.asyncio
    async def test_delete_vectors_returns_count(self):
        mock_strategy = MagicMock()
        mock_strategy.delete_vectors.return_value = 3

        from rag_workbench.studio.services.pipeline.vector_store_resource_service import (
            VectorDataManageService,
        )

        svc = VectorDataManageService(session=AsyncMock())
        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            result = await svc.delete_vectors(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="col",
                ids=["id1", "id2", "id3"],
            )

        assert result == 3
        mock_strategy.delete_vectors.assert_called_once_with(
            collection_name="col",
            ids=["id1", "id2", "id3"],
        )

    @pytest.mark.asyncio
    async def test_delete_vectors_with_empty_ids(self):
        mock_strategy = MagicMock()
        mock_strategy.delete_vectors.return_value = 0

        from rag_workbench.studio.services.pipeline.vector_store_resource_service import (
            VectorDataManageService,
        )

        svc = VectorDataManageService(session=AsyncMock())
        with patch.object(svc, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            result = await svc.delete_vectors(
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="col",
                ids=[],
            )

        assert result == 0

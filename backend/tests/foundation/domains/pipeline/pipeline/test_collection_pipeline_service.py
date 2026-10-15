"""
测试集合管理服务

验证场景：
- create_collection 调用策略并返回 CollectionInfo
- create_collection 启用混合检索时写入 metadata
- create_collection 写入 metadata 失败时回滚并抛出 RuntimeError
- list_collections 返回 CollectionListResponse 并附加 metadata
- get_collection 返回 CollectionInfo 并附加 metadata
- get_collection 不存在时返回 None
- delete_collection 调用策略并删除 metadata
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


def _make_collection_info(name="test_col"):
    info = MagicMock()
    info.name = name
    info.embedding_models_used = None
    info.recommended_query_model = None
    return info


def _make_collection_list_response(items=None):
    resp = MagicMock()
    resp.items = items or []
    return resp


def _make_collection_create_request(
    name="test_col", dimension=1536, enable_hybrid=False, enable_parent_child=False
):
    req = MagicMock()
    req.name = name
    req.dimension = dimension
    req.enable_hybrid_search = enable_hybrid
    req.enable_parent_child = enable_parent_child
    req.embedding_provider = "Alibaba"
    req.embedding_model = "text-embedding-v4"
    req.parameters = {}
    req.schema_fields = []
    return req


class TestGetStrategy:
    @pytest.mark.asyncio
    async def test_raises_when_vector_db_not_found(self):
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        svc = CollectionService(session=mock_session)
        with pytest.raises(ValueError, match="未找到向量数据库"):
            await svc._get_strategy("Milvus", "Milvus")

    @pytest.mark.asyncio
    async def test_raises_when_vector_db_disabled(self):
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = _make_vector_db_record(enabled=False)
        mock_session.execute.return_value = mock_result

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        svc = CollectionService(session=mock_session)
        with pytest.raises(ValueError, match="未启用"):
            await svc._get_strategy("Milvus", "Milvus")


class TestCreateCollection:
    @pytest.mark.asyncio
    async def test_create_collection_always_adds_nullable_parent_child_fields(self):
        collection_info = _make_collection_info()
        req = _make_collection_create_request()
        mock_strategy = MagicMock()
        mock_strategy.create_collection.return_value = collection_info

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        mock_metadata_svc = AsyncMock()
        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService", return_value=mock_metadata_svc):
            await CollectionService(session=AsyncMock()).create_collection("Milvus", "Milvus", req)

        fields = {field["name"]: field for field in req.schema_fields}
        assert fields["chunk_level"] == {"name": "chunk_level", "type": "string", "nullable": True}
        assert fields["parent_id"] == {"name": "parent_id", "type": "string", "nullable": True}
        assert fields["child_start"] == {"name": "child_start", "type": "int64", "nullable": True}
        assert fields["child_end"] == {"name": "child_end", "type": "int64", "nullable": True}

    @pytest.mark.asyncio
    async def test_create_collection_returns_collection_info(self):
        collection_info = _make_collection_info()
        req = _make_collection_create_request(enable_hybrid=False)

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        mock_strategy = MagicMock()
        mock_strategy.create_collection.return_value = collection_info

        mock_metadata_svc = AsyncMock()
        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService", return_value=mock_metadata_svc):
            svc = CollectionService(session=AsyncMock())
            result = await svc.create_collection("Milvus", "Milvus", req)

        assert result is collection_info
        mock_metadata_svc.upsert_collection_metadata.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_collection_writes_metadata_and_binding_when_enabled(self):
        collection_info = _make_collection_info()
        req = _make_collection_create_request(enable_hybrid=True)

        mock_strategy = MagicMock()
        mock_strategy.create_collection.return_value = collection_info

        mock_metadata_svc = AsyncMock()

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService", return_value=mock_metadata_svc):
            svc = CollectionService(session=AsyncMock())
            await svc.create_collection("Milvus", "Milvus", req)

        mock_metadata_svc.upsert_collection_metadata.assert_awaited_once_with(
            provider="Milvus",
            vector_db_name="Milvus",
            collection_name="test_col",
            embedding_provider="Alibaba",
            embedding_model="text-embedding-v4",
            embedding_model_name="text-embedding-v4",
            dimension=1536,
            enable_hybrid_search=True,
            enable_parent_child=False,
        )

    @pytest.mark.asyncio
    async def test_create_collection_rollback_on_metadata_failure(self):
        collection_info = _make_collection_info("rollback_col")
        req = _make_collection_create_request(name="rollback_col", enable_hybrid=True)

        mock_strategy = MagicMock()
        mock_strategy.create_collection.return_value = collection_info
        mock_strategy.delete_collection.return_value = True

        mock_metadata_svc = AsyncMock()
        mock_metadata_svc.upsert_collection_metadata.side_effect = RuntimeError("db write failed")

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService", return_value=mock_metadata_svc):
            svc = CollectionService(session=AsyncMock())
            with pytest.raises(RuntimeError, match="元数据或知识库绑定写入失败已回滚"):
                await svc.create_collection("Milvus", "Milvus", req)

        mock_strategy.delete_collection.assert_called_once_with("rollback_col")


class TestListCollections:
    @pytest.mark.asyncio
    async def test_list_collections_returns_response(self):
        items = [_make_collection_info("col1"), _make_collection_info("col2")]
        response = _make_collection_list_response(items=items)

        mock_strategy = MagicMock()
        mock_strategy.list_collections.return_value = response

        mock_metadata_svc = AsyncMock()
        mock_metadata_svc.attach_metadata_to_collections.return_value = None

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService", return_value=mock_metadata_svc):
            svc = CollectionService(session=AsyncMock())
            result = await svc.list_collections("Milvus", "Milvus", page=1, page_size=20)

        assert result is response
        mock_strategy.list_collections.assert_called_once_with(1, 20, include_stats=False)
        mock_metadata_svc.attach_metadata_to_collections.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_collections_forwards_include_stats(self):
        response = _make_collection_list_response(items=[])
        mock_strategy = MagicMock()
        mock_strategy.list_collections.return_value = response
        mock_metadata_svc = AsyncMock()
        mock_metadata_svc.attach_metadata_to_collections.return_value = None

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService", return_value=mock_metadata_svc):
            svc = CollectionService(session=AsyncMock())
            await svc.list_collections("Milvus", "Milvus", page=1, page_size=20, include_stats=True)

        mock_strategy.list_collections.assert_called_once_with(1, 20, include_stats=True)


class TestGetCollection:
    @pytest.mark.asyncio
    async def test_get_collection_returns_info(self):
        collection_info = _make_collection_info("target_col")

        mock_strategy = MagicMock()
        mock_strategy.get_collection.return_value = collection_info

        mock_metadata_svc = AsyncMock()
        mock_metadata_svc.attach_metadata_to_collection.return_value = collection_info

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService", return_value=mock_metadata_svc):
            svc = CollectionService(session=AsyncMock())
            result = await svc.get_collection("Milvus", "Milvus", "target_col")

        assert result is collection_info

    @pytest.mark.asyncio
    async def test_get_collection_returns_none_when_not_found(self):
        mock_strategy = MagicMock()
        mock_strategy.get_collection.return_value = None

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            svc = CollectionService(session=AsyncMock())
            result = await svc.get_collection("Milvus", "Milvus", "nonexistent")

        assert result is None


class TestDeleteCollection:
    @pytest.mark.asyncio
    async def test_delete_collection_returns_true_and_deletes_metadata(self):
        mock_strategy = MagicMock()
        mock_strategy.delete_collection.return_value = True

        mock_metadata_svc = AsyncMock()
        mock_metadata_svc.delete_collection_metadata.return_value = True

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService", return_value=mock_metadata_svc):
            svc = CollectionService(session=AsyncMock())
            result = await svc.delete_collection("Milvus", "Milvus", "col_to_delete")

        assert result is True
        mock_metadata_svc.delete_collection_metadata.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_collection_returns_false_when_not_deleted(self):
        mock_strategy = MagicMock()
        mock_strategy.delete_collection.return_value = False

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)):
            svc = CollectionService(session=AsyncMock())
            result = await svc.delete_collection("Milvus", "Milvus", "nonexistent_col")

        assert result is False

    @pytest.mark.asyncio
    async def test_delete_collection_metadata_failure_does_not_raise(self):
        mock_strategy = MagicMock()
        mock_strategy.delete_collection.return_value = True

        mock_metadata_svc = AsyncMock()
        mock_metadata_svc.delete_collection_metadata.side_effect = RuntimeError("metadata db error")

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService", return_value=mock_metadata_svc):
            svc = CollectionService(session=AsyncMock())
            result = await svc.delete_collection("Milvus", "Milvus", "col_with_meta_fail")

        assert result is True


class TestGetStrategyParametersParsing:
    @pytest.mark.asyncio
    async def test_get_strategy_with_list_parameters_uses_default_value(self):
        mock_session = AsyncMock()
        vdb = MagicMock()
        vdb.enable = True
        vdb.provider = "Milvus"
        vdb.vector_db_name = "Milvus"
        vdb.parameters = [
            {"name": "host", "value": "localhost"},
            {"name": "port", "value": None, "default": "19530"},
            {"name": "token", "value": "", "default": "secret"},
        ]
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = vdb
        mock_session.execute.return_value = mock_result

        mock_strategy = MagicMock()

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionStrategyFactory.get_strategy",
                   return_value=mock_strategy):
            svc = CollectionService(session=mock_session)
            result = await svc._get_strategy("Milvus", "Milvus")

        assert result is mock_strategy

    @pytest.mark.asyncio
    async def test_get_strategy_with_dict_parameters(self):
        mock_session = AsyncMock()
        vdb = MagicMock()
        vdb.enable = True
        vdb.provider = "Milvus"
        vdb.vector_db_name = "Milvus"
        vdb.parameters = {"host": "remote", "port": "19530"}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = vdb
        mock_session.execute.return_value = mock_result

        mock_strategy = MagicMock()

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionStrategyFactory.get_strategy",
                   return_value=mock_strategy):
            svc = CollectionService(session=mock_session)
            result = await svc._get_strategy("Milvus", "Milvus")

        assert result is mock_strategy


class TestCreateCollectionRollbackFailure:
    @pytest.mark.asyncio
    async def test_create_collection_rollback_delete_fails_still_raises(self):
        collection_info = _make_collection_info("rollback_fail_col")
        req = _make_collection_create_request(name="rollback_fail_col", enable_hybrid=True)

        mock_strategy = MagicMock()
        mock_strategy.create_collection.return_value = collection_info
        mock_strategy.delete_collection.side_effect = RuntimeError("cannot delete")

        mock_metadata_svc = AsyncMock()
        mock_metadata_svc.upsert_collection_metadata.side_effect = RuntimeError("metadata write failed")

        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=mock_strategy)), \
             patch("foundation.domains.pipeline.services.collection_pipeline_service.CollectionMetadataService",
                   return_value=mock_metadata_svc):
            svc = CollectionService(session=AsyncMock())
            with pytest.raises(RuntimeError, match="元数据或知识库绑定写入失败已回滚"):
                await svc.create_collection("Milvus", "Milvus", req)

        mock_strategy.delete_collection.assert_called_once_with("rollback_fail_col")


class TestListCollectionsGraphDerivedFilter:
    """知识库选择场景：exclude_graph_derived 剔除 {graph_id}_graphrag 摘要集合。

    管理页默认不开启该参数（保持全量）；开启时 total 按本页剔除数扣减。
    """

    def _make_strategy(self, items, total):
        resp = _make_collection_list_response(items)
        resp.pagination.total = total
        strategy = MagicMock()
        strategy.list_collections = MagicMock(return_value=resp)
        return strategy

    @pytest.mark.asyncio
    async def test_excludes_graphrag_collections_and_adjusts_total(self):
        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        items = [
            _make_collection_info("knowledge_news"),
            _make_collection_info("knowledge_news_graphrag"),
            _make_collection_info("story_fanren"),
        ]
        strategy = self._make_strategy(items, total=3)
        metadata_svc = AsyncMock()

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=strategy)), \
             patch(
                 "foundation.domains.pipeline.services.collection_pipeline_service"
                 ".CollectionMetadataService",
                 return_value=metadata_svc,
             ):
            result = await CollectionService(session=AsyncMock()).list_collections(
                "Milvus", "Milvus", exclude_graph_derived=True
            )

        assert [c.name for c in result.items] == ["knowledge_news", "story_fanren"]
        assert result.pagination.total == 2

    @pytest.mark.asyncio
    async def test_default_keeps_all_collections(self):
        from foundation.domains.pipeline.services.collection_pipeline_service import (
            CollectionService,
        )

        items = [
            _make_collection_info("knowledge_news"),
            _make_collection_info("knowledge_news_graphrag"),
        ]
        strategy = self._make_strategy(items, total=2)
        metadata_svc = AsyncMock()

        with patch.object(CollectionService, "_get_strategy", new=AsyncMock(return_value=strategy)), \
             patch(
                 "foundation.domains.pipeline.services.collection_pipeline_service"
                 ".CollectionMetadataService",
                 return_value=metadata_svc,
             ):
            result = await CollectionService(session=AsyncMock()).list_collections(
                "Milvus", "Milvus"
            )

        assert [c.name for c in result.items] == ["knowledge_news", "knowledge_news_graphrag"]
        assert result.pagination.total == 2

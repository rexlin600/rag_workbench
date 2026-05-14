"""Unit tests for CollectionManageService."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.schemas.document.collection import (
    CollectionCreate,
    CollectionInfo,
    CollectionListResponse,
    CollectionPagination,
)
from src.services.resource.collection_manage_service import CollectionManageService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service(mock_session):
    return CollectionManageService(mock_session)


def _make_vector_db(
    provider="milvus",
    vector_db_name="milvus",
    enable=True,
    parameters=None,
):
    vdb = MagicMock()
    vdb.provider = provider
    vdb.vector_db_name = vector_db_name
    vdb.enable = enable
    if parameters is None:
        vdb.parameters = [
            {"name": "host", "value": "localhost", "default": "127.0.0.1"},
            {"name": "port", "value": "19530", "default": "19530"},
        ]
    else:
        vdb.parameters = parameters
    return vdb


def _setup_vector_db_query(mock_session, vector_db):
    """Configure mock_session.execute to return the vector_db object."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = vector_db
    mock_session.execute.return_value = mock_result


# ---------------------------------------------------------------------------
# _get_strategy
# ---------------------------------------------------------------------------

class TestGetStrategy:
    @pytest.mark.asyncio
    async def test_success_list_parameters(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            strategy = await service._get_strategy("milvus", "milvus")

        assert strategy is mock_strategy

    @pytest.mark.asyncio
    async def test_success_dict_parameters(self, service, mock_session):
        vdb = _make_vector_db(parameters={"host": "localhost"})
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            strategy = await service._get_strategy("milvus", "milvus")

        assert strategy is mock_strategy

    @pytest.mark.asyncio
    async def test_not_found_raises(self, service, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        with pytest.raises(ValueError, match="未找到向量数据库配置"):
            await service._get_strategy("milvus", "milvus")

    @pytest.mark.asyncio
    async def test_disabled_raises(self, service, mock_session):
        vdb = _make_vector_db(enable=False)
        _setup_vector_db_query(mock_session, vdb)

        with pytest.raises(ValueError, match="未启用"):
            await service._get_strategy("milvus", "milvus")

    @pytest.mark.asyncio
    async def test_parameter_fallback_to_default(self, service, mock_session):
        """When value is None or empty, default should be used."""
        vdb = _make_vector_db(
            parameters=[
                {"name": "host", "value": None, "default": "fallback_host"},
                {"name": "port", "value": "", "default": "fallback_port"},
            ]
        )
        _setup_vector_db_query(mock_session, vdb)

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=MagicMock(),
        ) as mock_factory:
            await service._get_strategy("milvus", "milvus")
            call_config = mock_factory.call_args[0][1]
            assert call_config["host"] == "fallback_host"
            assert call_config["port"] == "fallback_port"


# ---------------------------------------------------------------------------
# create_collection
# ---------------------------------------------------------------------------

class TestCreateCollection:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        collection_info = CollectionInfo(
            name="test_col", dimension=128, description="test"
        )
        mock_strategy.create_collection.return_value = collection_info

        data = CollectionCreate(
            name="test_col", dimension=128, description="test"
        )

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            result = await service.create_collection("milvus", "milvus", data)

        assert result.name == "test_col"
        mock_strategy.create_collection.assert_called_once()

    @pytest.mark.asyncio
    async def test_with_index_type(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.create_collection.return_value = MagicMock()

        data = CollectionCreate(
            name="test_col",
            dimension=128,
            parameters={"index_type": "IVF_FLAT"},
        )

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            await service.create_collection("milvus", "milvus", data)

        call_kwargs = mock_strategy.create_collection.call_args
        assert call_kwargs[1].get("index_type") == "IVF_FLAT" or call_kwargs[0][0] is data

    @pytest.mark.asyncio
    async def test_no_parameters(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.create_collection.return_value = MagicMock()

        data = CollectionCreate(name="test_col", dimension=128)

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            await service.create_collection("milvus", "milvus", data)

        mock_strategy.create_collection.assert_called_once()


# ---------------------------------------------------------------------------
# list_collections
# ---------------------------------------------------------------------------

class TestListCollections:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        collection_items = [
            CollectionInfo(name="col1", dimension=128),
        ]
        mock_list_response = CollectionListResponse(
            items=collection_items,
            pagination=CollectionPagination(page=1, page_size=20, total=1, total_pages=1),
        )

        mock_strategy = MagicMock()
        mock_strategy.list_collections.return_value = mock_list_response

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            with patch(
                "src.services.resource.collection_manage_service.CollectionMetadataService"
            ) as MockMetadataSvc:
                mock_metadata_svc_instance = AsyncMock()
                MockMetadataSvc.return_value = mock_metadata_svc_instance

                result = await service.list_collections("milvus", "milvus")

        mock_metadata_svc_instance.attach_metadata_to_collections.assert_called_once()
        assert result is mock_list_response


# ---------------------------------------------------------------------------
# get_collection
# ---------------------------------------------------------------------------

class TestGetCollection:
    @pytest.mark.asyncio
    async def test_found(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_collection = MagicMock()
        mock_collection.name = "test_col"

        mock_strategy = MagicMock()
        mock_strategy.get_collection.return_value = mock_collection

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            with patch(
                "src.services.resource.collection_manage_service.CollectionMetadataService"
            ) as MockMetadataSvc:
                mock_metadata_svc_instance = AsyncMock()
                mock_metadata_svc_instance.attach_metadata_to_collection.return_value = mock_collection
                MockMetadataSvc.return_value = mock_metadata_svc_instance

                result = await service.get_collection("milvus", "milvus", "test_col")

        assert result is mock_collection
        mock_metadata_svc_instance.attach_metadata_to_collection.assert_called_once()

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.get_collection.return_value = None

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            result = await service.get_collection("milvus", "milvus", "nonexistent")

        assert result is None


# ---------------------------------------------------------------------------
# delete_collection
# ---------------------------------------------------------------------------

class TestDeleteCollection:
    @pytest.mark.asyncio
    async def test_delete_success_with_metadata_cleanup(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.delete_collection.return_value = True

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            with patch(
                "src.services.resource.collection_manage_service.CollectionMetadataService"
            ) as MockMetadataSvc:
                mock_metadata_svc_instance = AsyncMock()
                mock_metadata_svc_instance.delete_collection_metadata.return_value = True
                MockMetadataSvc.return_value = mock_metadata_svc_instance

                result = await service.delete_collection("milvus", "milvus", "test_col")

        assert result is True
        mock_metadata_svc_instance.delete_collection_metadata.assert_called_once_with(
            "milvus", "milvus", "test_col"
        )

    @pytest.mark.asyncio
    async def test_delete_success_metadata_failure_logged(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.delete_collection.return_value = True

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            with patch(
                "src.services.resource.collection_manage_service.CollectionMetadataService"
            ) as MockMetadataSvc:
                mock_metadata_svc_instance = AsyncMock()
                mock_metadata_svc_instance.delete_collection_metadata.side_effect = Exception("db err")
                MockMetadataSvc.return_value = mock_metadata_svc_instance

                result = await service.delete_collection("milvus", "milvus", "test_col")

        # Should still return True even if metadata deletion fails
        assert result is True

    @pytest.mark.asyncio
    async def test_delete_returns_false_from_strategy(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.delete_collection.return_value = False

        with patch(
            "src.services.resource.collection_manage_service.CollectionStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            result = await service.delete_collection("milvus", "milvus", "test_col")

        assert result is False

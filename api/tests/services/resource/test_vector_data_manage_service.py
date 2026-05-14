"""Unit tests for VectorDataManageService."""

from unittest.mock import MagicMock, patch

import pytest

from src.services.resource.vector_data_manage_service import VectorDataManageService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def service(mock_session):
    return VectorDataManageService(mock_session)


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
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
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
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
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
        vdb = _make_vector_db(
            parameters=[
                {"name": "host", "value": None, "default": "fallback"},
                {"name": "port", "value": "", "default": "1234"},
            ]
        )
        _setup_vector_db_query(mock_session, vdb)

        with patch(
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
            return_value=MagicMock(),
        ) as mock_factory:
            await service._get_strategy("milvus", "milvus")
            config = mock_factory.call_args[0][1]
            assert config["host"] == "fallback"
            assert config["port"] == "1234"

    @pytest.mark.asyncio
    async def test_parameter_skips_nameless(self, service, mock_session):
        vdb = _make_vector_db(
            parameters=[
                {"name": "", "value": "v1"},
                {"value": "v2"},
            ]
        )
        _setup_vector_db_query(mock_session, vdb)

        with patch(
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
            return_value=MagicMock(),
        ) as mock_factory:
            await service._get_strategy("milvus", "milvus")
            config = mock_factory.call_args[0][1]
            assert len(config) == 0


# ---------------------------------------------------------------------------
# query_vectors
# ---------------------------------------------------------------------------


class TestQueryVectors:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_response = MagicMock()
        mock_strategy = MagicMock()
        mock_strategy.query_vectors.return_value = mock_response

        with patch(
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            result = await service.query_vectors(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="test_col",
                page=1,
                page_size=10,
            )

        assert result is mock_response
        mock_strategy.query_vectors.assert_called_once_with(
            collection_name="test_col",
            page=1,
            page_size=10,
            expr=None,
        )

    @pytest.mark.asyncio
    async def test_with_expr(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.query_vectors.return_value = MagicMock()

        with patch(
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            await service.query_vectors(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="test_col",
                expr="id > 100",
            )

        mock_strategy.query_vectors.assert_called_once_with(
            collection_name="test_col",
            page=1,
            page_size=20,
            expr="id > 100",
        )

    @pytest.mark.asyncio
    async def test_raises_when_vector_db_not_found(self, service, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        with pytest.raises(ValueError, match="未找到向量数据库配置"):
            await service.query_vectors(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="test_col",
            )


# ---------------------------------------------------------------------------
# get_vector_by_id
# ---------------------------------------------------------------------------


class TestGetVectorById:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_vector = MagicMock()
        mock_strategy = MagicMock()
        mock_strategy.get_vector_by_id.return_value = mock_vector

        with patch(
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            result = await service.get_vector_by_id(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="test_col",
                vector_id="vec-001",
            )

        assert result is mock_vector
        mock_strategy.get_vector_by_id.assert_called_once_with(
            collection_name="test_col",
            vector_id="vec-001",
        )

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.get_vector_by_id.return_value = None

        with patch(
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            result = await service.get_vector_by_id(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="test_col",
                vector_id="missing",
            )

        assert result is None


# ---------------------------------------------------------------------------
# delete_vectors
# ---------------------------------------------------------------------------


class TestDeleteVectors:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.delete_vectors.return_value = 5

        with patch(
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            result = await service.delete_vectors(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="test_col",
                ids=["id1", "id2", "id3", "id4", "id5"],
            )

        assert result == 5
        mock_strategy.delete_vectors.assert_called_once_with(
            collection_name="test_col",
            ids=["id1", "id2", "id3", "id4", "id5"],
        )

    @pytest.mark.asyncio
    async def test_empty_ids(self, service, mock_session):
        vdb = _make_vector_db()
        _setup_vector_db_query(mock_session, vdb)

        mock_strategy = MagicMock()
        mock_strategy.delete_vectors.return_value = 0

        with patch(
            "src.services.resource.vector_data_manage_service.VectorStoreStrategyFactory.get_strategy",
            return_value=mock_strategy,
        ):
            result = await service.delete_vectors(
                provider="milvus",
                vector_db_name="milvus",
                collection_name="test_col",
                ids=[],
            )

        assert result == 0

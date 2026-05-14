"""
Tests for SimilaritySearchService async methods:
_get_strategy, _get_embedding_model, _text_to_vector, _get_rerank_config, search
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.workflow.similarity_search_service import SimilaritySearchService


@pytest.fixture
def svc(mock_session):
    SimilaritySearchService._cache.clear()
    return SimilaritySearchService(mock_session)


# ---------------------------------------------------------------------------
# _get_strategy
# ---------------------------------------------------------------------------

class TestGetStrategy:
    @pytest.mark.asyncio
    async def test_raises_when_vector_db_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="未找到向量数据库配置"):
            await svc._get_strategy("p", "vdb")

    @pytest.mark.asyncio
    async def test_raises_when_disabled(self, svc, mock_session):
        mock_vdb = MagicMock()
        mock_vdb.enable = False
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_vdb
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="未启用"):
            await svc._get_strategy("p", "vdb")

    @pytest.mark.asyncio
    async def test_returns_strategy_with_list_params(self, svc, mock_session):
        mock_vdb = MagicMock()
        mock_vdb.enable = True
        mock_vdb.parameters = [
            {"name": "host", "value": "localhost", "default": "127.0.0.1"},
            {"name": "port", "value": "", "default": "19530"},
            {"name": "token", "value": None, "default": ""},
        ]
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_vdb
        mock_session.execute = AsyncMock(return_value=mock_result)

        mock_strategy = MagicMock()
        with patch(
            "src.services.workflow.similarity_search_service.VectorStoreStrategyFactory"
        ) as factory_cls:
            factory_cls.get_strategy.return_value = mock_strategy
            result = await svc._get_strategy("p", "Milvus")

        assert result is mock_strategy
        call_config = factory_cls.get_strategy.call_args[0][1]
        assert call_config["host"] == "localhost"
        assert call_config["port"] == "19530"  # fallback to default

    @pytest.mark.asyncio
    async def test_returns_strategy_with_dict_params(self, svc, mock_session):
        mock_vdb = MagicMock()
        mock_vdb.enable = True
        mock_vdb.parameters = {"host": "127.0.0.1"}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_vdb
        mock_session.execute = AsyncMock(return_value=mock_result)

        mock_strategy = MagicMock()
        with patch(
            "src.services.workflow.similarity_search_service.VectorStoreStrategyFactory"
        ) as factory_cls:
            factory_cls.get_strategy.return_value = mock_strategy
            result = await svc._get_strategy("p", "Milvus")

        assert result is mock_strategy


# ---------------------------------------------------------------------------
# _get_embedding_model
# ---------------------------------------------------------------------------

class TestGetEmbeddingModel:
    @pytest.mark.asyncio
    async def test_raises_when_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="未找到嵌入模型"):
            await svc._get_embedding_model("p", "m")

    @pytest.mark.asyncio
    async def test_raises_when_disabled(self, svc, mock_session):
        mock_model = MagicMock()
        mock_model.is_enabled = False
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_model
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="未启用"):
            await svc._get_embedding_model("p", "m")

    @pytest.mark.asyncio
    async def test_returns_model_when_found(self, svc, mock_session):
        mock_model = MagicMock()
        mock_model.is_enabled = True
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_model
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await svc._get_embedding_model("p", "m")
        assert result is mock_model


# ---------------------------------------------------------------------------
# _get_rerank_config
# ---------------------------------------------------------------------------

class TestGetRerankConfig:
    @pytest.mark.asyncio
    async def test_raises_when_not_found(self, svc, mock_session):
        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = None

        second_result = MagicMock()
        second_result.scalars.return_value.all.return_value = []

        mock_session.execute = AsyncMock(side_effect=[first_result, second_result])

        with pytest.raises(ValueError, match="未找到 Rerank 模型配置"):
            await svc._get_rerank_config("p", "m")

    @pytest.mark.asyncio
    async def test_raises_when_disabled(self, svc, mock_session):
        mock_cfg = MagicMock()
        mock_cfg.is_enabled = False
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cfg
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="未启用"):
            await svc._get_rerank_config("p", "m")

    @pytest.mark.asyncio
    async def test_returns_config(self, svc, mock_session):
        mock_cfg = MagicMock()
        mock_cfg.is_enabled = True
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cfg
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await svc._get_rerank_config("p", "m")
        assert result is mock_cfg


# ---------------------------------------------------------------------------
# _text_to_vector
# ---------------------------------------------------------------------------

class TestTextToVector:
    @pytest.mark.asyncio
    async def test_no_dimension_uses_first(self, svc, mock_session):
        mock_model = MagicMock()
        mock_model.is_enabled = True
        mock_model.dimensions = [768, 1024]
        mock_model.is_local = False
        mock_model.max_input_length = None
        mock_model.tokenizer_path = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_model
        mock_session.execute = AsyncMock(return_value=mock_result)

        mock_strategy = MagicMock()
        mock_strategy.embed.return_value = [0.1, 0.2, 0.3]

        with patch(
            "src.services.workflow.similarity_search_service.EmbeddingStrategyFactory"
        ) as factory_cls:
            factory_cls.create.return_value = mock_strategy
            vector = await svc._text_to_vector("hello", "p", "m")

        assert vector == [0.1, 0.2, 0.3]

    @pytest.mark.asyncio
    async def test_raises_when_dimension_not_supported(self, svc, mock_session):
        mock_model = MagicMock()
        mock_model.is_enabled = True
        mock_model.dimensions = [768]

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_model
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="维度"):
            await svc._text_to_vector("hello", "p", "m", dimension=512)

    @pytest.mark.asyncio
    async def test_raises_when_no_dimensions(self, svc, mock_session):
        mock_model = MagicMock()
        mock_model.is_enabled = True
        mock_model.dimensions = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_model
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="未配置"):
            await svc._text_to_vector("hello", "p", "m")

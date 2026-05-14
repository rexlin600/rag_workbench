"""Unit tests for EmbeddingModelService."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.config.embedding_model_service import EmbeddingModelService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service(mock_session):
    return EmbeddingModelService(mock_session)


_DT = datetime(2024, 1, 1, 0, 0, 0)


def _make_embedding_model(**overrides):
    """Create a mock EmbeddingModel object with valid datetime fields."""
    obj = MagicMock()
    obj.id = overrides.get("id", 1)
    obj.provider = overrides.get("provider", "openai")
    obj.provider_display_name = overrides.get("provider_display_name", "OpenAI")
    obj.model_name = overrides.get("model_name", "text-embedding-3-small")
    obj.model_display_name = overrides.get("model_display_name", "Text Embedding 3 Small")
    obj.description = overrides.get("description", "desc")
    obj.dimensions = overrides.get("dimensions", [1536])
    obj.max_input_length = overrides.get("max_input_length", 8191)
    obj.tokenizer_path = overrides.get("tokenizer_path", None)
    obj.is_local = overrides.get("is_local", False)
    obj.is_enabled = overrides.get("is_enabled", True)
    obj.created_at = overrides.get("created_at", _DT)
    obj.updated_at = overrides.get("updated_at", _DT)
    obj.deleted_flag = False
    return obj


# ---------------------------------------------------------------------------
# get_embedding_models_paginated
# ---------------------------------------------------------------------------

class TestGetEmbeddingModelsPaginated:
    @pytest.mark.asyncio
    async def test_success_with_data(self, service, mock_session):
        mock_model = _make_embedding_model()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_model]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_embedding_models_paginated(page=1, page_size=20)

        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 1

    @pytest.mark.asyncio
    async def test_with_provider_filter(self, service, mock_session):
        mock_model = _make_embedding_model(provider="openai")
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_model]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_embedding_models_paginated(
            page=1, page_size=20, provider="openai"
        )

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_empty(self, service, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_embedding_models_paginated()

        assert result["success"] is True
        assert result["data"]["pagination"]["total_pages"] == 0

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_embedding_models_paginated()


# ---------------------------------------------------------------------------
# create_embedding_model
# ---------------------------------------------------------------------------

class TestCreateEmbeddingModel:
    @pytest.mark.asyncio
    async def test_create_success(self, service, mock_session):
        from src.schemas.document.embedding_model import EmbeddingModelCreate

        create_data = EmbeddingModelCreate(
            provider="openai",
            provider_display_name="OpenAI",
            model_name="new-model",
            model_display_name="New Model",
            dimensions=[1536],
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)

        async def _refresh(obj):
            obj.id = 99
            obj.created_at = _DT
            obj.updated_at = _DT

        mock_session.refresh = AsyncMock(side_effect=_refresh)

        result = await service.create_embedding_model(create_data)

        assert result["success"] is True
        mock_session.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_duplicate(self, service, mock_session):
        from src.schemas.document.embedding_model import EmbeddingModelCreate

        create_data = EmbeddingModelCreate(
            provider="openai",
            provider_display_name="OpenAI",
            model_name="existing",
            model_display_name="Existing",
            dimensions=[1536],
        )

        existing = _make_embedding_model(provider="openai", model_name="existing")
        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=existing_result)

        result = await service.create_embedding_model(create_data)

        assert result["success"] is False
        assert "已存在" in result["message"]

    @pytest.mark.asyncio
    async def test_create_exception_rollback(self, service, mock_session):
        from src.schemas.document.embedding_model import EmbeddingModelCreate

        create_data = EmbeddingModelCreate(
            provider="openai",
            provider_display_name="OpenAI",
            model_name="fail-model",
            model_display_name="Fail",
            dimensions=[1536],
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.create_embedding_model(create_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# update_embedding_model
# ---------------------------------------------------------------------------

class TestUpdateEmbeddingModel:
    @pytest.mark.asyncio
    async def test_update_success(self, service, mock_session):
        from src.schemas.document.embedding_model import EmbeddingModelUpdate

        update_data = EmbeddingModelUpdate(model_display_name="Updated")
        existing = _make_embedding_model()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_embedding_model(
            "openai", "text-embedding-3-small", update_data
        )

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_update_not_found(self, service, mock_session):
        from src.schemas.document.embedding_model import EmbeddingModelUpdate

        update_data = EmbeddingModelUpdate(model_display_name="Updated")
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_embedding_model(
            "unknown", "unknown", update_data
        )

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_update_excludes_is_enabled(self, service, mock_session):
        from src.schemas.document.embedding_model import EmbeddingModelUpdate

        update_data = EmbeddingModelUpdate(
            model_display_name="Updated", is_enabled=False
        )
        existing = _make_embedding_model(is_enabled=True)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_embedding_model(
            "openai", "text-embedding-3-small", update_data
        )

        assert result["success"] is True
        assert existing.is_enabled is True

    @pytest.mark.asyncio
    async def test_update_exception_rollback(self, service, mock_session):
        from src.schemas.document.embedding_model import EmbeddingModelUpdate

        update_data = EmbeddingModelUpdate(model_display_name="Updated")
        existing = _make_embedding_model()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.update_embedding_model("openai", "model", update_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# toggle_enable_status
# ---------------------------------------------------------------------------

class TestToggleEnableStatus:
    @pytest.mark.asyncio
    async def test_enable(self, service, mock_session):
        existing = _make_embedding_model(is_enabled=False)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("openai", "model", True)

        assert result["success"] is True
        assert existing.is_enabled is True

    @pytest.mark.asyncio
    async def test_disable(self, service, mock_session):
        existing = _make_embedding_model(is_enabled=True)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("openai", "model", False)

        assert result["success"] is True
        assert existing.is_enabled is False

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("x", "y", True)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_toggle_exception(self, service, mock_session):
        existing = _make_embedding_model()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.toggle_enable_status("openai", "model", True)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# get_embedding_model_by_model_name
# ---------------------------------------------------------------------------

class TestGetEmbeddingModelByModelName:
    @pytest.mark.asyncio
    async def test_found(self, service, mock_session):
        mock_model = _make_embedding_model()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = mock_model
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_embedding_model_by_model_name("text-embedding-3-small")

        assert result is not None
        assert result.model_name == "text-embedding-3-small"

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_embedding_model_by_model_name("nonexistent")

        assert result is None


# ---------------------------------------------------------------------------
# get_embedding_models_by_local
# ---------------------------------------------------------------------------

class TestGetEmbeddingModelsByLocal:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_session):
        mock_model = _make_embedding_model(is_local=True)
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_model]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_embedding_models_by_local(is_local=True)

        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 1

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_embedding_models_by_local()


# ---------------------------------------------------------------------------
# delete_embedding_model
# ---------------------------------------------------------------------------

class TestDeleteEmbeddingModel:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, mock_session):
        existing = _make_embedding_model()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        with patch.object(service, "soft_delete", new_callable=AsyncMock):
            result = await service.delete_embedding_model("openai", "model")

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_delete_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.delete_embedding_model("x", "y")

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_delete_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.delete_embedding_model("x", "y")
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# restore_embedding_model
# ---------------------------------------------------------------------------

class TestRestoreEmbeddingModel:
    @pytest.mark.asyncio
    async def test_restore_success(self, service, mock_session):
        existing = _make_embedding_model()
        existing.deleted_flag = True
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        with patch.object(service, "restore", new_callable=AsyncMock):
            result = await service.restore_embedding_model("openai", "model")

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_restore_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.restore_embedding_model("x", "y")

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_restore_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.restore_embedding_model("x", "y")
        mock_session.rollback.assert_called_once()

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from models.embedding_model import EmbeddingModel
from schemas.configuration.req.embed_config_req import EmbeddingModelCreate, EmbeddingModelUpdate
from schemas.configuration.resp.embed_config_resp import EmbeddingModelRead
from services.configuration.embed_configuration_service import EmbedConfigurationService


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _make_model(model_id=1, provider="openai", model_name="text-embedding-ada-002",
                enabled=True, deleted=False, is_local=False):
    m = MagicMock(spec=EmbeddingModel)
    m.id = model_id
    m.provider = provider
    m.provider_display_name = "OpenAI"
    m.model_name = model_name
    m.model_display_name = "Ada 002"
    m.is_local = is_local
    m.description = None
    m.dimensions = [1536]
    m.max_input_length = 8191
    m.tokenizer_path = None
    m.is_enabled = enabled
    m.deleted_flag = deleted
    return m


def _mock_single(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    r.scalar.return_value = 1 if item else 0
    r.scalars.return_value.all.return_value = [item] if item else []
    return r


class TestEmbedConfigurationService:
    async def test_create_embedding_model_success(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        model = _make_model()
        not_exist_r = MagicMock()
        not_exist_r.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=not_exist_r)
        mock_session.refresh = AsyncMock(side_effect=lambda obj: setattr(obj, 'id', 1) or None)

        data = EmbeddingModelCreate(
            provider="openai",
            provider_display_name="OpenAI",
            model_name="text-embedding-ada-002",
            model_display_name="Ada 002",
            dimensions=[1536],
            is_local=False,
        )
        with patch.object(EmbeddingModelRead, 'model_validate', return_value=MagicMock()):
            result = await service.create_embedding_model(data)
        assert result["success"] is True

    async def test_create_embedding_model_duplicate_returns_failure(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        existing = _make_model()
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        data = EmbeddingModelCreate(
            provider="openai",
            provider_display_name="OpenAI",
            model_name="text-embedding-ada-002",
            model_display_name="Ada 002",
            dimensions=[1536],
            is_local=False,
        )
        result = await service.create_embedding_model(data)
        assert result["success"] is False
        assert "已存在" in result["message"]

    async def test_update_embedding_model_success(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        model = _make_model()
        mock_session.execute = AsyncMock(return_value=_mock_single(model))

        data = EmbeddingModelUpdate(model_display_name="Updated Name")
        with patch.object(EmbeddingModelRead, 'model_validate', return_value=MagicMock()):
            result = await service.update_embedding_model("openai", "text-embedding-ada-002", data)
        assert result["success"] is True

    async def test_update_embedding_model_not_found(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        data = EmbeddingModelUpdate(model_display_name="X")
        result = await service.update_embedding_model("openai", "nonexistent", data)
        assert result["success"] is False

    async def test_delete_embedding_model_success(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        model = _make_model()
        mock_session.execute = AsyncMock(return_value=_mock_single(model))

        with patch.object(service, 'soft_delete', new=AsyncMock(return_value=True)):
            result = await service.delete_embedding_model("openai", "text-embedding-ada-002")
        assert result["success"] is True

    async def test_delete_embedding_model_not_found(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.delete_embedding_model("openai", "nonexistent")
        assert result["success"] is False

    async def test_restore_embedding_model_success(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        model = _make_model(deleted=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(model))

        with patch.object(service, 'restore', new=AsyncMock(return_value=True)), \
             patch.object(EmbeddingModelRead, 'model_validate', return_value=MagicMock()):
            result = await service.restore_embedding_model("openai", "text-embedding-ada-002")
        assert result["success"] is True

    async def test_restore_embedding_model_not_found(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.restore_embedding_model("openai", "nonexistent")
        assert result["success"] is False

    async def test_toggle_enable_status_success(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        model = _make_model(enabled=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(model))

        with patch.object(EmbeddingModelRead, 'model_validate', return_value=MagicMock()):
            result = await service.toggle_enable_status("openai", "text-embedding-ada-002", False)
        assert result["success"] is True
        assert model.is_enabled is False

    async def test_toggle_enable_status_not_found(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.toggle_enable_status("openai", "nonexistent", True)
        assert result["success"] is False

    async def test_get_embedding_model_by_model_name_found(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        model = _make_model()
        mock_session.execute = AsyncMock(return_value=_mock_single(model))

        with patch.object(EmbeddingModelRead, 'model_validate', return_value=MagicMock(model_name="text-embedding-ada-002")):
            result = await service.get_embedding_model_by_model_name("text-embedding-ada-002")
        assert result is not None

    async def test_get_embedding_model_by_model_name_not_found(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.get_embedding_model_by_model_name("nonexistent")
        assert result is None

    async def test_get_embedding_models_by_local_returns_local(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        local_model = _make_model(is_local=True)
        count_r = MagicMock()
        count_r.scalar.return_value = 1
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = [local_model]
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        with patch.object(EmbeddingModelRead, 'model_validate', return_value=MagicMock()):
            result = await service.get_embedding_models_by_local(is_local=True)
        assert result["success"] is True

    async def test_get_embedding_models_paginated_returns_data(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        models = [_make_model(1), _make_model(2, model_name="text-embedding-3-small")]
        count_r = MagicMock()
        count_r.scalar.return_value = 2
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = models
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        with patch.object(EmbeddingModelRead, 'model_validate', return_value=MagicMock()):
            result = await service.get_embedding_models_paginated(page=1, page_size=10)
        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 2

    async def test_get_embedding_models_paginated_with_provider_filter(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        count_r = MagicMock()
        count_r.scalar.return_value = 1
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = [_make_model()]
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        with patch.object(EmbeddingModelRead, 'model_validate', return_value=MagicMock()):
            result = await service.get_embedding_models_paginated(provider="openai")
        assert result["success"] is True

    async def test_get_embedding_models_paginated_raises_on_db_error(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.get_embedding_models_paginated()

    async def test_create_embedding_model_raises_on_db_error(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        data = EmbeddingModelCreate(
            provider="openai",
            provider_display_name="OpenAI",
            model_name="text-embedding-ada-002",
            model_display_name="Ada 002",
            dimensions=[1536],
            is_local=False,
        )
        with pytest.raises(RuntimeError):
            await service.create_embedding_model(data)

    async def test_update_embedding_model_raises_on_db_error(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        data = EmbeddingModelUpdate(model_display_name="X")
        with pytest.raises(RuntimeError):
            await service.update_embedding_model("openai", "model", data)

    async def test_toggle_enable_status_raises_on_db_error(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.toggle_enable_status("openai", "model", True)

    async def test_get_embedding_model_by_model_name_raises_on_db_error(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.get_embedding_model_by_model_name("model")

    async def test_get_embedding_models_by_local_raises_on_db_error(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.get_embedding_models_by_local(is_local=True)

    async def test_delete_embedding_model_raises_on_db_error(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.delete_embedding_model("openai", "model")

    async def test_restore_embedding_model_raises_on_db_error(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.restore_embedding_model("openai", "model")

    async def test_get_embedding_models_by_local_returns_remote(self, mock_session):
        service = EmbedConfigurationService(mock_session)
        remote_model = _make_model(is_local=False)
        count_r = MagicMock()
        count_r.scalar.return_value = 1
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = [remote_model]
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        with patch.object(EmbeddingModelRead, 'model_validate', return_value=MagicMock()):
            result = await service.get_embedding_models_by_local(is_local=False)
        assert result["success"] is True

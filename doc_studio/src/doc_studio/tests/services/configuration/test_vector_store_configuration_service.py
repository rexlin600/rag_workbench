from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.vector_database import VectorDatabase
from schemas.configuration.req.vector_store_req import VectorDatabaseCreate, VectorDatabaseUpdate
from schemas.configuration.resp.vector_store_resp import VectorDatabaseRead
from services.configuration.vector_store_configuration_service import (
    VectorStoreConfigurationService,
)


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _make_vdb(vdb_id=1, provider="milvus", vector_db_name="default", enabled=True, deleted=False):
    vdb = MagicMock(spec=VectorDatabase)
    vdb.id = vdb_id
    vdb.provider = provider
    vdb.provider_display_name = "Milvus"
    vdb.vector_db_name = vector_db_name
    vdb.vector_db_display_name = "Default"
    vdb.description = None
    vdb.is_local = True
    vdb.parameters = []
    vdb.enable = enabled
    vdb.deleted_flag = deleted
    return vdb


def _mock_single(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    r.scalar.return_value = 1 if item else 0
    r.scalars.return_value.all.return_value = [item] if item else []
    return r


class TestVectorStoreConfigurationService:
    async def test_create_vector_database_success(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        not_exist_r = MagicMock()
        not_exist_r.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=not_exist_r)

        data = VectorDatabaseCreate(
            provider="milvus",
            provider_display_name="Milvus",
            vector_db_name="default",
            vector_db_display_name="Default",
            is_local=True,
            parameters=[],
        )
        with patch.object(VectorDatabaseRead, 'model_validate', return_value=MagicMock()):
            result = await service.create_vector_database(data)
        assert result["success"] is True

    async def test_create_vector_database_duplicate_returns_failure(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        existing = _make_vdb()
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        data = VectorDatabaseCreate(
            provider="milvus",
            provider_display_name="Milvus",
            vector_db_name="default",
            vector_db_display_name="Default",
            is_local=True,
            parameters=[],
        )
        result = await service.create_vector_database(data)
        assert result["success"] is False
        assert "已存在" in result["message"]

    async def test_get_vector_databases_paginated(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        vdbs = [_make_vdb(1), _make_vdb(2, vector_db_name="chroma")]
        count_r = MagicMock()
        count_r.scalar.return_value = 2
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = vdbs
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        with patch.object(VectorDatabaseRead, 'model_validate', return_value=MagicMock()):
            result = await service.get_vector_databases_paginated(page=1, page_size=10)
        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 2

    async def test_get_vector_database_by_provider_and_name_found(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        vdb = _make_vdb()
        mock_session.execute = AsyncMock(return_value=_mock_single(vdb))

        with patch.object(VectorDatabaseRead, 'model_validate', return_value=MagicMock(vector_db_name="default")):
            result = await service.get_vector_database_by_provider_and_name("milvus", "default")
        assert result is not None

    async def test_get_vector_database_by_provider_and_name_not_found(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.get_vector_database_by_provider_and_name("milvus", "nonexistent")
        assert result is None

    async def test_update_vector_database_success(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        vdb = _make_vdb()
        mock_session.execute = AsyncMock(return_value=_mock_single(vdb))

        data = VectorDatabaseUpdate(vector_db_display_name="Updated Name")
        with patch.object(VectorDatabaseRead, 'model_validate', return_value=MagicMock()):
            result = await service.update_vector_database("milvus", "default", data)
        assert result["success"] is True

    async def test_update_vector_database_not_found(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        data = VectorDatabaseUpdate(vector_db_display_name="X")
        result = await service.update_vector_database("milvus", "nonexistent", data)
        assert result["success"] is False

    async def test_toggle_enable_status_success(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        vdb = _make_vdb(enabled=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(vdb))

        with patch.object(VectorDatabaseRead, 'model_validate', return_value=MagicMock()):
            result = await service.toggle_enable_status("milvus", "default", False)
        assert result["success"] is True
        assert vdb.enable is False

    async def test_toggle_enable_status_not_found(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.toggle_enable_status("milvus", "nonexistent", True)
        assert result["success"] is False

    async def test_delete_vectordatabase_success(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        vdb = _make_vdb()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = vdb
        mock_session.execute = AsyncMock(return_value=mock_result)

        with patch.object(service, 'soft_delete', new=AsyncMock(return_value=True)):
            result = await service.delete_vectordatabase(1)
        assert result["success"] is True

    async def test_delete_vectordatabase_not_found(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.delete_vectordatabase(999)
        assert result["success"] is False

    async def test_restore_vectordatabase_success(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        vdb = _make_vdb(deleted=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(vdb))

        with patch.object(service, 'restore', new=AsyncMock(return_value=True)):
            result = await service.restore_vectordatabase(1)
        assert result["success"] is True

    async def test_restore_vectordatabase_not_found(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.restore_vectordatabase(999)
        assert result["success"] is False

    async def test_get_vector_databases_paginated_raises_on_db_error(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.get_vector_databases_paginated()

    async def test_create_vector_database_raises_on_db_error(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        data = VectorDatabaseCreate(
            provider="milvus",
            provider_display_name="Milvus",
            vector_db_name="default",
            vector_db_display_name="Default",
            is_local=True,
            parameters=[],
        )
        with pytest.raises(RuntimeError):
            await service.create_vector_database(data)

    async def test_update_vector_database_raises_on_db_error(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        data = VectorDatabaseUpdate(vector_db_display_name="X")
        with pytest.raises(RuntimeError):
            await service.update_vector_database("milvus", "default", data)

    async def test_toggle_enable_status_raises_on_db_error(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.toggle_enable_status("milvus", "default", True)

    async def test_delete_vectordatabase_raises_on_db_error(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        vdb = _make_vdb()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = vdb
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock(side_effect=RuntimeError("commit fail"))

        with pytest.raises(RuntimeError):
            await service.delete_vectordatabase(1)

    async def test_restore_vectordatabase_raises_on_db_error(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.restore_vectordatabase(1)

    async def test_get_vector_database_by_provider_and_name_raises_on_db_error(self, mock_session):
        service = VectorStoreConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.get_vector_database_by_provider_and_name("milvus", "default")

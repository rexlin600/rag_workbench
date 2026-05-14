"""Unit tests for VectorDatabaseService."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.config.vector_database_service import VectorDatabaseService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service(mock_session):
    return VectorDatabaseService(mock_session)


_DT = datetime(2024, 1, 1, 0, 0, 0)


def _make_vector_database(**overrides):
    """Create a mock VectorDatabase object with valid datetime fields."""
    obj = MagicMock()
    obj.id = overrides.get("id", 1)
    obj.provider = overrides.get("provider", "milvus")
    obj.provider_display_name = overrides.get("provider_display_name", "Milvus")
    obj.vector_db_name = overrides.get("vector_db_name", "default")
    obj.vector_db_display_name = overrides.get("vector_db_display_name", "Default Milvus")
    obj.description = overrides.get("description", "desc")
    obj.is_local = overrides.get("is_local", False)
    obj.parameters = overrides.get("parameters", [])
    obj.enable = overrides.get("enable", True)
    obj.created_at = overrides.get("created_at", _DT)
    obj.updated_at = overrides.get("updated_at", _DT)
    obj.deleted_flag = False
    return obj


# ---------------------------------------------------------------------------
# get_vector_databases_paginated
# ---------------------------------------------------------------------------

class TestGetVectorDatabasesPaginated:
    @pytest.mark.asyncio
    async def test_success_with_data(self, service, mock_session):
        mock_vdb = _make_vector_database()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_vdb]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_vector_databases_paginated()

        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 1

    @pytest.mark.asyncio
    async def test_empty(self, service, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_vector_databases_paginated()

        assert result["success"] is True
        assert result["data"]["pagination"]["total_pages"] == 0

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_vector_databases_paginated()


# ---------------------------------------------------------------------------
# get_vector_database_by_provider_and_name
# ---------------------------------------------------------------------------

class TestGetVectorDatabaseByProviderAndName:
    @pytest.mark.asyncio
    async def test_found(self, service, mock_session):
        mock_vdb = _make_vector_database()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = mock_vdb
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_vector_database_by_provider_and_name("milvus", "default")

        assert result is not None
        assert result.provider == "milvus"

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_vector_database_by_provider_and_name("x", "y")

        assert result is None


# ---------------------------------------------------------------------------
# create_vector_database
# ---------------------------------------------------------------------------

class TestCreateVectorDatabase:
    @pytest.mark.asyncio
    async def test_create_success(self, service, mock_session):
        from src.schemas.document.vector_database import VectorDatabaseCreate

        create_data = VectorDatabaseCreate(
            provider="milvus",
            provider_display_name="Milvus",
            vector_db_name="new-db",
            vector_db_display_name="New DB",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)

        async def _refresh(obj):
            obj.id = 99
            obj.created_at = _DT
            obj.updated_at = _DT

        mock_session.refresh = AsyncMock(side_effect=_refresh)

        result = await service.create_vector_database(create_data)

        assert result["success"] is True
        mock_session.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_duplicate(self, service, mock_session):
        from src.schemas.document.vector_database import VectorDatabaseCreate

        create_data = VectorDatabaseCreate(
            provider="milvus",
            provider_display_name="Milvus",
            vector_db_name="existing",
            vector_db_display_name="Existing",
        )

        existing = _make_vector_database(provider="milvus", vector_db_name="existing")
        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=existing_result)

        result = await service.create_vector_database(create_data)

        assert result["success"] is False
        assert "已存在" in result["message"]

    @pytest.mark.asyncio
    async def test_create_exception_rollback(self, service, mock_session):
        from src.schemas.document.vector_database import VectorDatabaseCreate

        create_data = VectorDatabaseCreate(
            provider="milvus",
            provider_display_name="Milvus",
            vector_db_name="fail-db",
            vector_db_display_name="Fail",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.create_vector_database(create_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# update_vector_database
# ---------------------------------------------------------------------------

class TestUpdateVectorDatabase:
    @pytest.mark.asyncio
    async def test_update_success(self, service, mock_session):
        from src.schemas.document.vector_database import VectorDatabaseUpdate

        update_data = VectorDatabaseUpdate(vector_db_display_name="Updated")
        existing = _make_vector_database()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_vector_database("milvus", "default", update_data)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_update_not_found(self, service, mock_session):
        from src.schemas.document.vector_database import VectorDatabaseUpdate

        update_data = VectorDatabaseUpdate(vector_db_display_name="Updated")
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_vector_database("x", "y", update_data)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_update_excludes_enable_and_primary_keys(self, service, mock_session):
        from src.schemas.document.vector_database import VectorDatabaseUpdate

        update_data = VectorDatabaseUpdate(
            vector_db_display_name="Updated",
            enable=False,
            provider="other",
            vector_db_name="other",
        )
        existing = _make_vector_database()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_vector_database("milvus", "default", update_data)

        assert result["success"] is True
        assert existing.provider == "milvus"
        assert existing.vector_db_name == "default"

    @pytest.mark.asyncio
    async def test_update_exception(self, service, mock_session):
        from src.schemas.document.vector_database import VectorDatabaseUpdate

        update_data = VectorDatabaseUpdate(vector_db_display_name="Updated")
        existing = _make_vector_database()

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.update_vector_database("milvus", "default", update_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# toggle_enable_status
# ---------------------------------------------------------------------------

class TestToggleEnableStatus:
    @pytest.mark.asyncio
    async def test_enable(self, service, mock_session):
        existing = _make_vector_database(enable=False)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("milvus", "default", True)

        assert result["success"] is True
        assert existing.enable is True

    @pytest.mark.asyncio
    async def test_disable(self, service, mock_session):
        existing = _make_vector_database(enable=True)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("milvus", "default", False)

        assert result["success"] is True
        assert existing.enable is False

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_enable_status("x", "y", True)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_toggle_exception(self, service, mock_session):
        existing = _make_vector_database()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.toggle_enable_status("milvus", "default", True)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# delete_vectordatabase
# ---------------------------------------------------------------------------

class TestDeleteVectorDatabase:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, mock_session):
        mock_obj = _make_vector_database(id=1)
        with patch.object(service, "get_by_id", new_callable=AsyncMock, return_value=mock_obj):
            with patch.object(service, "soft_delete", new_callable=AsyncMock):
                result = await service.delete_vectordatabase(1)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_delete_not_found(self, service, mock_session):
        with patch.object(service, "get_by_id", new_callable=AsyncMock, return_value=None):
            result = await service.delete_vectordatabase(999)

        assert result["success"] is False
        assert "不存在" in result["message"]

    @pytest.mark.asyncio
    async def test_delete_exception(self, service, mock_session):
        with patch.object(service, "get_by_id", new_callable=AsyncMock, side_effect=Exception("err")):
            with pytest.raises(Exception, match="err"):
                await service.delete_vectordatabase(1)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# restore_vectordatabase
# ---------------------------------------------------------------------------

class TestRestoreVectorDatabase:
    @pytest.mark.asyncio
    async def test_restore_success(self, service, mock_session):
        mock_obj = _make_vector_database(id=1)
        mock_obj.deleted_flag = True
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = mock_obj
        mock_session.execute = AsyncMock(return_value=result_mock)

        with patch.object(service, "restore", new_callable=AsyncMock):
            result = await service.restore_vectordatabase(1)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_restore_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.restore_vectordatabase(999)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_restore_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.restore_vectordatabase(1)
        mock_session.rollback.assert_called_once()

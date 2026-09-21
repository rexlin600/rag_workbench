from unittest.mock import AsyncMock, MagicMock

import pytest

from rag_workbench.models.vector_database import VectorDatabase
from rag_workbench.services.configuration.vector_database_crud_service import (
    VectorDatabaseCRUDService,
)


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _make_db(db_id=1, provider="milvus", vector_db_name="default", enabled=True, deleted=False):
    db = MagicMock(spec=VectorDatabase)
    db.id = db_id
    db.provider = provider
    db.vector_db_name = vector_db_name
    db.provider_display_name = "Milvus"
    db.vector_db_display_name = "Default"
    db.is_local = True
    db.parameters = []
    db.enable = enabled
    db.deleted_flag = deleted
    return db


def _mock_single(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    r.scalar.return_value = 1 if item else 0
    r.scalars.return_value.all.return_value = [item] if item else []
    return r


class TestVectorDatabaseCRUDService:
    async def test_create_success(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        data = {
            "provider": "milvus",
            "provider_display_name": "Milvus",
            "vector_db_name": "default",
            "vector_db_display_name": "Default",
            "is_local": True,
            "parameters": [],
        }
        await service.create(data)
        mock_session.add.assert_called_once()
        mock_session.commit.assert_awaited_once()

    async def test_get_by_id_found(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        expected = _make_db()
        mock_session.execute = AsyncMock(return_value=_mock_single(expected))

        result = await service.get_by_id(1)
        assert result is expected

    async def test_get_by_id_not_found_returns_none(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.get_by_id(999)
        assert result is None

    async def test_list_all_pagination(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        items = [_make_db(1), _make_db(2, vector_db_name="chroma")]
        count_r = MagicMock()
        count_r.scalar.return_value = 2
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = items
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        result = await service.list_all(page=1, page_size=10)
        assert result["pagination"]["total"] == 2
        assert len(result["items"]) == 2

    async def test_list_all_with_provider_filter(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        count_r = MagicMock()
        count_r.scalar.return_value = 1
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = [_make_db()]
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        result = await service.list_all(provider="milvus")
        assert result["pagination"]["total"] == 1

    async def test_get_by_provider_and_name_found(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        expected = _make_db()
        mock_session.execute = AsyncMock(return_value=_mock_single(expected))

        result = await service.get_by_provider_and_name("milvus", "default")
        assert result is expected

    async def test_get_by_provider_and_name_not_found_returns_none(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.get_by_provider_and_name("milvus", "nonexistent")
        assert result is None

    async def test_update_existing_db(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        existing = _make_db()
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        result = await service.update(1, {"vector_db_display_name": "Updated"})
        assert result is existing
        mock_session.commit.assert_awaited_once()

    async def test_update_not_found_returns_none(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.update(999, {"vector_db_display_name": "X"})
        assert result is None

    async def test_toggle_enable_sets_flag(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        existing = _make_db(enabled=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        result = await service.toggle_enable(1, False)
        assert result is existing
        assert existing.enable is False

    async def test_toggle_enable_not_found_returns_none(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.toggle_enable(999, True)
        assert result is None

    async def test_soft_delete_success(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        existing = _make_db()
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        result = await service.soft_delete(1)
        assert result is True
        assert existing.deleted_flag is True

    async def test_soft_delete_not_found_returns_false(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.soft_delete(999)
        assert result is False

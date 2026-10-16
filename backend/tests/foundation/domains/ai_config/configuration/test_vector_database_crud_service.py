from unittest.mock import AsyncMock, MagicMock

import pytest

from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.repository.vector_database import _canonical_provider
from foundation.domains.ai_config.services.vector_database_crud_service import (
    VectorDatabaseCRUDService,
)



@pytest.fixture(autouse=True)
def _no_registry_lookup(monkeypatch):
    """绑定校验的注册表查询打桩：mock session 上无法走真查询，
    按「厂商未入册 → 不强制绑定」路径放行（校验本身有专项测试）。"""
    import foundation.domains.ai_config.services.credential_binding as binding

    async def _none(session, provider):
        return None

    monkeypatch.setattr(binding, "registry_profile_for", _none)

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

    async def test_create_derives_engine_and_connection_config(self, mock_session):
        """运行时引擎不得依赖 ORM 的历史 Milvus 默认值。"""
        service = VectorDatabaseCRUDService(mock_session)
        data = {
            "provider": "postgresql",
            "provider_display_name": "PostgreSQL",
            "vector_db_name": "postgresql",
            "vector_db_display_name": "默认向量库",
            "parameters": [
                {"name": "host", "value": "pg.internal"},
                {"name": "port", "value": "5432"},
                {"name": "dimension", "value": "768"},
            ],
            "enable": True,
        }

        await service.create(data)

        created = mock_session.add.call_args.args[0]
        assert created.engine_type == "pgvector"
        assert created.enabled is True
        assert created.connection_config == {"host": "pg.internal", "port": 5432}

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

    async def test_zilliz_falls_back_to_milvus_engine_config(self, mock_session):
        service = VectorDatabaseCRUDService(mock_session)
        expected = _make_db(provider="milvus", vector_db_name="Milvus")
        mock_session.execute = AsyncMock(side_effect=[
            _mock_single(None),
            _mock_single(expected),
        ])

        result = await service.get_by_provider_and_name("Zilliz", "milvus")

        assert result is expected
        assert mock_session.execute.await_count == 2

    def test_provider_alias_normalization(self):
        assert _canonical_provider(" Zilliz ") == "milvus"
        assert _canonical_provider("MiLvUs") == "milvus"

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
        assert existing.enabled is False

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


async def test_resurrect_clears_deleted_flag_and_overwrites(mock_session):
    """复活软删除行：清除标记并覆盖为最新配置（唯一键占用问题的修复路径）。"""
    svc = VectorDatabaseCRUDService(mock_session)

    row = _make_db(db_id=9, provider="milvus", vector_db_name="Milvus", deleted=True)
    # resurrect 直接按 id 查（不过滤 deleted_flag）
    exec_result = MagicMock()
    exec_result.scalar_one_or_none.return_value = row
    mock_session.execute = AsyncMock(return_value=exec_result)

    data = {
        "provider": "milvus",
        "vector_db_name": "Milvus",
        "vector_db_display_name": "重建的 Milvus",
        "description": "recreated",
        "parameters": [{"name": "host", "value": "localhost"}],
        "enable": True,
    }
    result = await svc.resurrect(9, data)

    assert result.deleted_flag is False
    assert result.enable is True
    assert result.vector_db_display_name == "重建的 Milvus"
    mock_session.commit.assert_awaited()


async def test_resurrect_missing_raises(mock_session):
    svc = VectorDatabaseCRUDService(mock_session)
    exec_result = MagicMock()
    exec_result.scalar_one_or_none.return_value = None
    mock_session.execute = AsyncMock(return_value=exec_result)

    with pytest.raises(ValueError, match="不存在"):
        await svc.resurrect(999, {})

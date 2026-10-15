"""local-default 内置文件存储种子行为测试（含历史「本地磁盘」行原地改名）。"""

from sqlalchemy import select

from foundation.domains.ai_config.file_storage_registry.bootstrap import (
    ensure_builtin_file_storage,
)
from foundation.domains.ai_config.file_storage_registry.catalog import (
    BUILTIN_LOCAL_NAME,
    LEGACY_BUILTIN_LOCAL_NAME,
)
from foundation.domains.ai_config.models.file_storage import FileStorage


async def _get(session, **filters):
    stmt = select(FileStorage).filter_by(**filters)
    return (await session.execute(stmt)).scalar_one_or_none()


async def test_creates_local_default_when_absent(async_session):
    changed = await ensure_builtin_file_storage(async_session)
    assert changed is True
    row = await _get(async_session, storage_name=BUILTIN_LOCAL_NAME)
    assert row is not None
    assert row.storage_type == "local"
    assert row.display_name == "本地存储"
    assert row.is_builtin is True
    assert row.capabilities.get("stream") is True


async def test_seed_is_idempotent(async_session):
    await ensure_builtin_file_storage(async_session)
    changed = await ensure_builtin_file_storage(async_session)
    assert changed is False
    rows = (await async_session.execute(select(FileStorage))).scalars().all()
    local_rows = [r for r in rows if r.storage_type == "local"]
    assert len(local_rows) == 1


async def test_legacy_builtin_row_renamed_in_place(async_session):
    """历史「本地磁盘」内置行改名为 local-default，且保留同一行 ID。"""
    legacy = FileStorage(
        storage_type="local",
        storage_name=LEGACY_BUILTIN_LOCAL_NAME,
        display_name="本地磁盘",
        is_builtin=True,
    )
    async_session.add(legacy)
    await async_session.commit()
    legacy_id = legacy.id

    changed = await ensure_builtin_file_storage(async_session)
    assert changed is True

    row = await _get(async_session, storage_name=BUILTIN_LOCAL_NAME)
    assert row is not None
    assert row.id == legacy_id, "改名必须原地保 ID，不断裂既有引用"
    assert row.display_name == "本地存储"
    assert await _get(async_session, storage_name=LEGACY_BUILTIN_LOCAL_NAME) is None


async def test_seed_repairs_disabled_builtin(async_session):
    await ensure_builtin_file_storage(async_session)
    row = await _get(async_session, storage_name=BUILTIN_LOCAL_NAME)
    row.enabled = False
    row.capabilities = {}
    await async_session.commit()

    changed = await ensure_builtin_file_storage(async_session)
    assert changed is True
    row = await _get(async_session, storage_name=BUILTIN_LOCAL_NAME)
    assert row.enabled is True
    assert row.capabilities.get("stream") is True

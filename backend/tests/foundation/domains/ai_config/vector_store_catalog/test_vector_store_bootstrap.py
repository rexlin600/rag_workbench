"""内置默认向量库启动保障（探测 + 配置行）单测。"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from foundation.domains.ai_config.vector_store_registry.bootstrap import (
    _BUILTIN_DESCRIPTION,
    _parse_pg_parameters,
    ensure_builtin_vector_database,
    probe_and_ensure_pgvector,
)


def _session_returning(row_or_none):
    session = MagicMock()
    session.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=row_or_none)))
    session.add = MagicMock()
    session.commit = AsyncMock()
    return session


def _make_row(enable=True, deleted=False, description=_BUILTIN_DESCRIPTION, engine_type="pgvector"):
    row = MagicMock()
    row.enable = enable
    row.deleted_flag = deleted
    row.description = description
    row.engine_type = engine_type
    return row


# ---------------------------------------------------------------------------
# _parse_pg_parameters
# ---------------------------------------------------------------------------
def test_parse_parameters_uses_value():
    assert _parse_pg_parameters([{"name": "host", "value": "db.internal"}]) == {"host": "db.internal"}


def test_parse_parameters_falls_back_to_default_on_empty_value():
    assert _parse_pg_parameters([{"name": "port", "value": "", "default": 5432}]) == {"port": 5432}


def test_parse_parameters_passthrough_dict_and_empty():
    assert _parse_pg_parameters({"host": "x"}) == {"host": "x"}
    assert _parse_pg_parameters(None) == {}
    assert _parse_pg_parameters([{"value": "no-name"}]) == {}


# ---------------------------------------------------------------------------
# ensure_builtin_vector_database
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_ensure_force_enables_when_available():
    row = _make_row(enable=False)
    session = _session_returning(row)
    changed = await ensure_builtin_vector_database(session, pgvector_available=True)
    assert changed is True
    assert row.enable is True
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_ensure_does_not_touch_when_unavailable():
    row = _make_row(enable=True)
    session = _session_returning(row)
    changed = await ensure_builtin_vector_database(session, pgvector_available=False)
    assert changed is False
    assert row.enable is True  # 保持原值，不强推也不强关
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_ensure_repairs_wrong_engine_type():
    """引擎标识标准化：内置行 engine_type ≠ pgvector（历史默认 milvus）启动即修正。"""
    row = _make_row(enable=True, engine_type="milvus")
    session = _session_returning(row)
    changed = await ensure_builtin_vector_database(session, pgvector_available=True)
    assert changed is True
    assert row.engine_type == "pgvector"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_ensure_creates_row_with_availability_flag():
    session = _session_returning(None)
    changed = await ensure_builtin_vector_database(session, pgvector_available=False)
    assert changed is True
    created = session.add.call_args[0][0]
    assert created.enable is False
    assert created.provider == "PostgreSQL"
    assert created.vector_db_name == "PostgreSQL"
    # 引擎标识标准化：内置行显式 pgvector，不落 ORM 默认值 milvus
    assert created.engine_type == "pgvector"


# ---------------------------------------------------------------------------
# probe_and_ensure_pgvector
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_probe_ok_when_connect_succeeds():
    session = _session_returning(_make_row())
    conn = MagicMock()
    with patch("foundation.engine.provider.vector.pgvector_common.connect", return_value=conn) as mock_connect:
        ok, msg = await probe_and_ensure_pgvector(session)
    assert ok is True
    assert "就绪" in msg
    mock_connect.assert_called_once()
    conn.close.assert_called_once()


@pytest.mark.asyncio
async def test_probe_false_when_connect_fails():
    session = _session_returning(None)
    with patch(
        "foundation.engine.provider.vector.pgvector_common.connect",
        side_effect=RuntimeError("could not open extension control file"),
    ):
        ok, msg = await probe_and_ensure_pgvector(session)
    assert ok is False
    assert "extension control file" in msg

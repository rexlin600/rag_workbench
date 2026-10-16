"""init_db 启动迁移行为单测：全量幂等、默认配置自愈、锁忙退避收敛。

不依赖真实 PostgreSQL：engine 以桩替换，仅验证 init_db 的控制流契约。
"""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from foundation.domains.qa.schemas.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    RetrievalConfig,
)
from foundation.infra import database as db_mod
from foundation.infra.database import (
    _backfill_logical_knowledge_bases,
    _ensure_default_qa_config,
    _MigrationLockBusy,
    _standard_table_contracts,
    init_db,
)


def _pg_engine() -> SimpleNamespace:
    return SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))


def _sqlite_engine() -> SimpleNamespace:
    return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))


@pytest.fixture
def quiet_sleep(monkeypatch):
    """跳过退避等待并记录每次等待秒数，让重试循环瞬时跑完。"""
    waits: list[int] = []

    async def _fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(db_mod.asyncio, "sleep", _fake_sleep)
    return waits


async def test_pg_always_runs_migration(monkeypatch):
    """无版本戳快路径：PG 每次启动都执行全量幂等迁移。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    init_schema = AsyncMock()
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    init_schema.assert_awaited_once()


async def test_sqlite_runs_migration_directly(monkeypatch):
    """sqlite（测试库）：直接完整初始化。"""
    monkeypatch.setattr(db_mod, "engine", _sqlite_engine())
    init_schema = AsyncMock()
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    init_schema.assert_awaited_once()


def test_all_orm_tables_follow_id_and_audit_contract():
    """后续新增模型不得绕过统一表结构基线。"""
    import foundation.domains  # noqa: F401 - 注册全部 ORM 模型

    contracts = _standard_table_contracts()

    assert len(contracts) == 50
    for _, table in contracts:
        assert tuple(column.name for column in table.primary_key.columns) == ("id",)
        assert {
            "created_at",
            "created_by",
            "updated_at",
            "updated_by",
            "deleted_flag",
        }.issubset(table.c.keys())


async def test_lock_busy_then_retries_converge(monkeypatch, quiet_sleep):
    """锁忙一轮后对方实例迁移完成：下一轮重跑幂等迁移即静默退出。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    init_schema = AsyncMock(side_effect=[_MigrationLockBusy("busy"), None])
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    assert init_schema.await_count == 2
    assert quiet_sleep == [5]


async def test_lock_busy_exhausted_raises(monkeypatch, quiet_sleep):
    """6 次锁忙重试全部失败：按 backoff 递增等待后抛 RuntimeError。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    init_schema = AsyncMock(side_effect=_MigrationLockBusy("busy"))
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    with pytest.raises(RuntimeError, match="迁移锁"):
        await init_db()

    assert init_schema.await_count == 6
    assert quiet_sleep == [5, 10, 15, 20, 25, 30]


def _qa_seed_refs(**overrides):
    refs = {
        "fast_llm_id": 16,
        "optimize_llm_id": 15,
        "answer_prompt_id": 5,
        "intent_prompt_id": 64,
        "rewrite_prompt_id": 65,
        "optimize_prompt_id": 68,
        "eval_prompt_id": 71,
        "graph_prompt_id": 72,
        "rerank_id": 1,
        "embedding_id": 1,
    }
    refs.update(overrides)
    return refs


async def test_default_qa_config_seed_restores_v16_sections():
    """空表自愈使用稳定业务键，并生成可被当前 DTO 接受的 v1.6 配置。"""
    refs_result = MagicMock()
    refs_result.mappings.return_value.one.return_value = _qa_seed_refs()
    insert_result = MagicMock(rowcount=1)
    conn = AsyncMock()
    conn.execute.side_effect = [refs_result, insert_result]

    assert await _ensure_default_qa_config(conn) is True

    insert_params = conn.execute.await_args_list[1].args[1]
    answer = json.loads(insert_params["answer"])
    fast = json.loads(insert_params["fast"])
    retrieval = json.loads(insert_params["retrieval"])
    knowledge_base = json.loads(insert_params["knowledge_base"])

    assert AnswerLLMConfig.model_validate(answer).llm_config_id == 16
    assert RetrievalConfig.model_validate(retrieval).retrieval_mode == "mix"
    assert fast["intent"]["prompt_template_id"] == 64
    assert fast["prompt_optimize"]["llm_config_id"] == 15
    assert fast["eval"]["prompt_template_id"] == 71
    assert fast["graph_extract"]["prompt_template_id"] == 72
    assert knowledge_base["collection_name"] == "story_fanren"
    assert knowledge_base["embedding_config_id"] == 1


async def test_logical_knowledge_base_backfill_uses_mapping_as_idempotency_guard():
    """存量 Collection 只补普通主集合，图谱派生索引不成为知识库。"""
    conn = AsyncMock()

    await _backfill_logical_knowledge_bases(conn)

    statement = str(conn.execute.await_args.args[0])
    assert "public.knowledge_bases" in statement
    assert "public.knowledge_base_collections" in statement
    assert "_graphrag" in statement
    assert "ON CONFLICT (collection_metadata_id) DO NOTHING" in statement


async def test_default_qa_config_seed_waits_for_all_dependencies():
    """依赖未完成初始化时不写半成品；下次启动会再次尝试。"""
    refs_result = MagicMock()
    refs_result.mappings.return_value.one.return_value = _qa_seed_refs(
        eval_prompt_id=None
    )
    conn = AsyncMock()
    conn.execute.return_value = refs_result

    assert await _ensure_default_qa_config(conn) is False
    conn.execute.assert_awaited_once()

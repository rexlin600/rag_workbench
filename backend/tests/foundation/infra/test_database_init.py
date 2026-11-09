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

    # 31 = 36（7 表压缩基线）− 2（阶段 2 目录表退役：kb_document_loaders /
    # kb_chunking_strategies 转 LoaderFactory / ChunkStrategyFactory 代码目录）
    # − 1（阶段 3 产物登记退役：kb_pipeline_artifacts 收敛为 attempt.trace
    # JSONB 与 GRAPH_DIR 产物文件）
    # − 1（阶段 4 集合登记退役：kb_collection_metadata 事实源转为向量库实查
    # + 激活修订 collection_manifest）
    # − 1（阶段 5 构建状态台账退役：graph_build_state 增量簿记迁
    # knowledge_operations(graph_build) 的 progress.document_ledger）
    # + 1（阶段 6a 任务模型 ai_llm_tasks 落表）
    # − 2（厂商数据重构：目录同步表 sync_model_catalog / sync_provider_profile
    #   退役，DROP 于启动迁移；+ 1 厂商管理表 ai_providers 落表）
    assert len(contracts) == 31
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


async def test_schema_ready_fast_path_skips_full_migration(monkeypatch):
    """迁移前置完成（SCHEMA_READY=1 + 核心表齐备）：只读校验后跳过全量迁移。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    monkeypatch.setenv("RAGWB_SCHEMA_READY", "1")
    core_check = AsyncMock(return_value=True)
    monkeypatch.setattr(db_mod, "_core_tables_present", core_check)
    init_schema = AsyncMock()
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    init_schema.assert_not_awaited()
    core_check.assert_awaited_once()


async def test_schema_ready_fallback_when_core_tables_missing(monkeypatch):
    """前置标记存在但核心表缺失（前置被跳过 / 库被重建）：回退全量迁移自愈。"""
    monkeypatch.setattr(db_mod, "engine", _pg_engine())
    monkeypatch.setenv("RAGWB_SCHEMA_READY", "1")
    monkeypatch.setattr(db_mod, "_core_tables_present", AsyncMock(return_value=False))
    init_schema = AsyncMock()
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    init_schema.assert_awaited_once()


async def test_schema_ready_ignored_on_sqlite(monkeypatch):
    """sqlite（测试库）忽略前置标记：始终完整初始化。"""
    monkeypatch.setattr(db_mod, "engine", _sqlite_engine())
    monkeypatch.setenv("RAGWB_SCHEMA_READY", "1")
    monkeypatch.setattr(db_mod, "_core_tables_present", AsyncMock(return_value=True))
    init_schema = AsyncMock()
    monkeypatch.setattr(db_mod, "_init_schema", init_schema)

    await init_db()

    init_schema.assert_awaited_once()


def _qa_seed_refs(**overrides):
    refs = {
        "fast_llm_id": 16,
        "answer_prompt_id": 5,
        "intent_prompt_id": 64,
        "rewrite_prompt_id": 65,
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
    # 阶段 6a：三分区已迁 ai_llm_tasks，默认 fast_llm_config 只含 intent
    assert set(fast) == {"intent"}
    assert knowledge_base["collection_name"] == "story_fanren"
    assert knowledge_base["embedding_config_id"] == 1


async def test_default_qa_config_seed_waits_for_all_dependencies():
    """依赖未完成初始化时不写半成品；下次启动会再次尝试。"""
    refs_result = MagicMock()
    refs_result.mappings.return_value.one.return_value = _qa_seed_refs(
        intent_prompt_id=None
    )
    conn = AsyncMock()
    conn.execute.return_value = refs_result

    assert await _ensure_default_qa_config(conn) is False
    conn.execute.assert_awaited_once()


@pytest.fixture
def fresh_qa_warn_state(monkeypatch):
    """重置缺依赖告警去重状态，保证用例间互不串扰。"""
    monkeypatch.setattr(db_mod, "_qa_missing_deps_warned", set())


async def test_missing_deps_warning_deduped_across_retries(
    monkeypatch, caplog, fresh_qa_warn_state
):
    """init_db 锁忙退避会整段重跑自愈：同一批缺失依赖仅首次告警。"""
    import logging

    refs_result = MagicMock()
    refs_result.mappings.return_value.one.return_value = _qa_seed_refs(
        intent_prompt_id=None
    )
    conn = AsyncMock()
    conn.execute.return_value = refs_result

    with caplog.at_level(logging.WARNING, logger="foundation.infra.database"):
        assert await _ensure_default_qa_config(conn) is False
        assert await _ensure_default_qa_config(conn) is False

    warnings = [r for r in caplog.records if "缺少依赖" in r.message]
    assert len(warnings) == 1


async def test_missing_deps_warning_rewarns_on_new_missing_set(
    monkeypatch, caplog, fresh_qa_warn_state
):
    """缺失集合变化时重新告警，去重不影响新问题的可见性。"""
    import logging

    def _conn_for(missing: str) -> AsyncMock:
        refs_result = MagicMock()
        refs_result.mappings.return_value.one.return_value = _qa_seed_refs(
            **{missing: None}
        )
        conn = AsyncMock()
        conn.execute.return_value = refs_result
        return conn

    with caplog.at_level(logging.WARNING, logger="foundation.infra.database"):
        assert await _ensure_default_qa_config(_conn_for("intent_prompt_id")) is False
        assert await _ensure_default_qa_config(_conn_for("rerank_id")) is False

    warnings = [r for r in caplog.records if "缺少依赖" in r.message]
    assert len(warnings) == 2


async def test_backfill_preset_stages_reports_changes_only():
    """仅当 UPDATE 实际命中行时才视为有补齐（驱动按需 INFO 日志）。"""
    conn = AsyncMock()
    conn.execute.return_value = MagicMock(rowcount=0)
    assert await db_mod._backfill_preset_stages(conn) is False

    conn = AsyncMock()
    conn.execute.return_value = MagicMock(rowcount=2)
    assert await db_mod._backfill_preset_stages(conn) is True

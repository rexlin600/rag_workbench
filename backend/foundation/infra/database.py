"""
数据库连接和会话管理模块
使用 SQLModel 和 asyncpg 管理 PostgreSQL 数据库连接
"""

import asyncio
import json
import os
from collections.abc import AsyncGenerator

from sqlalchemy import UniqueConstraint, create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema
from sqlmodel import SQLModel

from foundation.infra.config import (
    DATABASE_URL,
    DB_ECHO,
    DB_MAX_OVERFLOW,
    DB_POOL_RECYCLE,
    DB_POOL_SIZE,
    DB_POOL_TIMEOUT,
)
from foundation.infra.logger import setup_logger
from foundation.infra.settings.core import pg_application_name

logger = setup_logger(__name__)

engine: AsyncEngine = create_async_engine(
    DATABASE_URL,
    pool_size=DB_POOL_SIZE,
    max_overflow=DB_MAX_OVERFLOW,
    pool_recycle=DB_POOL_RECYCLE,
    pool_timeout=DB_POOL_TIMEOUT,
    echo=DB_ECHO,
    connect_args={
        "timeout": 10,
        # pg_stat_activity 归属：foundation / ingest / eval_runner（按进程日志名推导）
        "server_settings": {"application_name": pg_application_name()},
    },
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def close_database():
    try:
        await engine.dispose()
    except Exception as e:
        logger.error("[数据库] 关闭连接池失败 错误=%s", e)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            if not session.is_active:
                return
            await session.commit()
        except Exception:
            if session.is_active:
                await session.rollback()
            raise
        finally:
            if session.is_active:
                await session.close()


class _MigrationLockBusy(RuntimeError):
    """启动迁移锁被其他实例持有（快速失败后由 init_db 退避重试）"""


# 启动迁移咨询锁键（API 与 ingest/benchmark worker 同时启动时串行化 init_db）
_PG_MIGRATION_LOCK_KEY = 94002
_MIGRATION_MAX_ATTEMPTS = 6
_MIGRATION_BACKOFF_SECONDS = 5
# 迁移前置已完成标记（由 start-local.sh / 发布流水线在单点执行 foundation.migrate
# 后设置）：进程启动走只读快速校验，不再全量重跑迁移、不取迁移锁
_SCHEMA_READY_ENV = "RAGWB_SCHEMA_READY"
# 锁忙重试中前 N 次记 INFO（并发冷启动的短暂等待是预期场景），持续拿不到才升级 WARN
_MIGRATION_INFO_ATTEMPTS = 2

# 启动迁移全部为幂等语句（IF NOT EXISTS / ON CONFLICT / 条件回填），每次启动全量执行，
# 无版本戳表。

# 启动增量迁移涉及的表：init_db 每次启动先做列存在性预检，
# 列已存在（绝大多数重启）时完全跳过对应 ALTER，避免 ACCESS EXCLUSIVE 锁排队
_MIGRATION_TABLES = (
    "eval_runs", "eval_run_items",
    "graph_schema_type",
    "knowledge_bases", "ai_file_storages",
    "ai_providers",
)


def _standard_table_contracts() -> tuple[tuple[str, object], ...]:
    """Return ORM tables governed by the common persistence contract.

    Each application table has an ``id`` primary key and the five common audit
    columns: ``created_at``, ``created_by``, ``updated_at``, ``updated_by``,
    and ``deleted_flag``.  Keeping the target list metadata-derived prevents
    later models from silently missing the incremental migration.
    """
    required_columns = {
        "id", "created_at", "created_by", "updated_at", "updated_by", "deleted_flag",
    }
    tables = [
        (f"{table.schema or 'public'}.{table.name}", table)
        for table in SQLModel.metadata.tables.values()
        if required_columns.issubset(table.c.keys())
    ]
    for name, table in tables:
        if tuple(column.name for column in table.primary_key.columns) != ("id",):
            raise RuntimeError(f"表 {name} 的 ORM 主键必须且只能是 id")
    return tuple(sorted(tables, key=lambda item: item[0]))


async def _load_column_guard(conn):
    """读取迁移目标表的列元数据。

    返回 (existing, forced_not_null)：
    existing = {(schema.table, column)} 已存在列；forced_not_null = 仍为 NOT NULL 的列。
    """
    from sqlalchemy import text

    # Include model-derived audit targets so normal restarts skip their ALTER
    # statements once the columns have been added. All current domain tables
    # live in ``public``; retain the static list for unrelated migrations.
    table_names = {
        *_MIGRATION_TABLES,
        *(table.rsplit(".", 1)[-1] for table, _ in _standard_table_contracts()),
    }
    tables = ", ".join(f"'{t}'" for t in sorted(table_names))
    rows = (
        await conn.execute(text(
            "SELECT table_schema || '.' || table_name AS tbl, column_name, is_nullable "
            "FROM information_schema.columns WHERE table_name IN (" + tables + ")"
        ))
    ).fetchall()
    existing = set()
    forced_not_null = set()
    for tbl, col, nullable in rows:
        existing.add((str(tbl).lower(), str(col).lower()))
        if str(nullable).upper() == "NO":
            forced_not_null.add((str(tbl).lower(), str(col).lower()))
    return existing, forced_not_null


async def _ensure_column(conn, guard, table: str, column: str, ddl: str) -> None:
    """列已存在时跳过 ALTER（等价于 ADD COLUMN IF NOT EXISTS，但不再拿排他锁）。"""
    if (table.lower(), column.lower()) in guard[0]:
        return
    from sqlalchemy import text

    await conn.execute(text(ddl))


async def _ensure_standard_table_contract(conn, guard) -> None:
    """Normalize existing tables to the shared id-and-audit-column contract.

    New tables receive this shape from SQLModel.  Existing databases need an
    explicit migration because ``create_all`` never alters a table.  Natural
    and composite legacy primary keys are retained as named unique constraints
    before being replaced by the universal ``id`` primary key.
    """
    from sqlalchemy import text

    preparer = conn.dialect.identifier_preparer

    def quote_table(table: str) -> str:
        schema, name = table.split(".", 1)
        return f"{preparer.quote(schema)}.{preparer.quote(name)}"

    def quote_columns(columns) -> str:
        return ", ".join(preparer.quote(column) for column in columns)

    for table_name, table in _standard_table_contracts():
        qualified_table = quote_table(table_name)
        exists = (
            await conn.execute(
                text("SELECT to_regclass(:table)"), {"table": table_name}
            )
        ).scalar()
        # Some models may be retained temporarily while their physical table
        # has been intentionally retired by a later cleanup migration.
        if exists is None:
            continue

        # Nullable actor values are intentionally not backfilled: historical
        # rows do not have a trustworthy user identity.
        await _ensure_column(
            conn,
            guard,
            table_name,
            "created_by",
            f"ALTER TABLE {qualified_table} ADD COLUMN IF NOT EXISTS "
            "created_by varchar(64)",
        )
        await _ensure_column(
            conn,
            guard,
            table_name,
            "updated_by",
            f"ALTER TABLE {qualified_table} ADD COLUMN IF NOT EXISTS "
            "updated_by varchar(64)",
        )
        await _ensure_column(
            conn,
            guard,
            table_name,
            "created_at",
            f"ALTER TABLE {qualified_table} ADD COLUMN IF NOT EXISTS "
            "created_at timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP",
        )
        await _ensure_column(
            conn,
            guard,
            table_name,
            "updated_at",
            f"ALTER TABLE {qualified_table} ADD COLUMN IF NOT EXISTS "
            "updated_at timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP",
        )
        await _ensure_column(
            conn,
            guard,
            table_name,
            "deleted_flag",
            f"ALTER TABLE {qualified_table} ADD COLUMN IF NOT EXISTS "
            "deleted_flag boolean NOT NULL DEFAULT false",
        )
        # 自定义任务类型改造：移除历史三类白名单 CHECK（幂等）
        if table_name.endswith("ai_llm_tasks"):
            await conn.execute(text(
                "ALTER TABLE public.ai_llm_tasks "
                "DROP CONSTRAINT IF EXISTS ck_llm_task_type"
            ))

        if (table_name.lower(), "id") not in guard[0]:
            # IF NOT EXISTS 兜底：列守卫在 create_all 之前加载，同事务新建的
            # 表不在守卫里，裸 ALTER 会撞 DuplicateColumn（首部署即现）。
            await conn.execute(text(
                f"ALTER TABLE {qualified_table} ADD COLUMN IF NOT EXISTS id bigint "
                "GENERATED BY DEFAULT AS IDENTITY"
            ))

        # Preserve every ORM-declared natural uniqueness rule while converting
        # the physical primary key to ``id``.  This includes former one-to-one
        # primary keys such as knowledge_base_*_configs.
        for constraint in table.constraints:
            if not isinstance(constraint, UniqueConstraint) or not constraint.name:
                continue
            columns = tuple(column.name for column in constraint.columns)
            await _ensure_pg_constraint(
                conn,
                table_name,
                constraint.name,
                f"ALTER TABLE {qualified_table} ADD CONSTRAINT "
                f"{preparer.quote(constraint.name)} UNIQUE ({quote_columns(columns)})",
            )

        primary_key = (
            await conn.execute(text("""
                SELECT conname, array_agg(att.attname ORDER BY key.ordinality)
                FROM pg_constraint con
                JOIN unnest(con.conkey) WITH ORDINALITY AS key(attnum, ordinality)
                  ON true
                JOIN pg_attribute att
                  ON att.attrelid = con.conrelid AND att.attnum = key.attnum
                WHERE con.conrelid = CAST(:table AS regclass) AND con.contype = 'p'
                GROUP BY conname
            """), {"table": table_name})
        ).one_or_none()
        if primary_key is not None and tuple(primary_key[1]) != ("id",):
            references = (
                await conn.execute(text("""
                    SELECT 1 FROM pg_constraint
                    WHERE contype = 'f' AND confrelid = CAST(:table AS regclass)
                    LIMIT 1
                """), {"table": table_name})
            ).scalar()
            if references:
                raise RuntimeError(
                    f"无法将 {table_name} 的主键规范化为 id：仍有外键引用旧主键"
                )
            await conn.execute(text(
                f"ALTER TABLE {qualified_table} DROP CONSTRAINT "
                f"{preparer.quote(primary_key[0])}"
            ))
            primary_key = None
        if primary_key is None:
            await _ensure_pg_constraint(
                conn,
                table_name,
                f"{table.name}_pkey",
                f"ALTER TABLE {qualified_table} ADD CONSTRAINT "
                f"{preparer.quote(f'{table.name}_pkey')} PRIMARY KEY (id)",
            )


async def _ensure_pg_constraint(conn, table: str, constraint: str, ddl: str) -> None:
    """约束已存在时跳过 ADD CONSTRAINT（幂等守卫，避免每次启动报重复对象）。"""
    from sqlalchemy import text

    got = await conn.execute(text(
        "SELECT 1 FROM pg_constraint WHERE conname = :name"
        " AND conrelid = CAST(:tbl AS regclass)"
    ), {"name": constraint, "tbl": table})
    if got.fetchone() is not None:
        return
    await conn.execute(text(ddl))


# 问答默认配置自愈的缺依赖告警去重：init_db 锁忙退避会整段重跑 _init_schema，
# 同一批缺失依赖在每次重试都会命中；同进程内仅首次告警，避免重试刷屏。
# 键为缺失依赖名元组：缺失集合变化时仍会重新告警。
_qa_missing_deps_warned: set[tuple[str, ...]] = set()


async def _ensure_default_qa_config(conn) -> bool:
    """空配置表时恢复 v1.6 的问答编排默认配置。

    v3 将 ``rag_qa_config_defaults`` 归并到问答配置表 ``qa_configs``。如果新表先被
    ``create_all`` 创建、而默认配置又不存在（例如从种子文件重建数据库），
    ``GET /qa/config`` 会永久返回 404。

    这里按稳定业务键解析外键，只有全部依赖均存在且配置表从未有过记录时才补种：
    既不依赖备份里的自增 ID，也不会覆盖用户配置或用户主动软删除的记录。
    """
    from sqlalchemy import text

    refs = (
        await conn.execute(
            text("""
                SELECT
                    (SELECT id FROM public.ai_llm_configs
                     WHERE (model_key = 'Alibaba/qwen3.8-flash'
                            OR (COALESCE(model_key, '') = '' AND model_name = 'qwen3.8-flash'))
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS fast_llm_id,
                    (SELECT id FROM public.ai_prompt_templates
                     WHERE template_code = 'rag_query_advanced_v1'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS answer_prompt_id,
                    (SELECT id FROM public.ai_prompt_templates
                     WHERE template_code = 'intent_routing_json_v2'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS intent_prompt_id,
                    (SELECT id FROM public.ai_prompt_templates
                     WHERE template_code = 'retrieval_plan_json_v2'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS rewrite_prompt_id,
                    (SELECT id FROM public.ai_rerank_configs
                     WHERE (model_key = 'Alibaba/qwen3-rerank'
                            OR (COALESCE(model_key, '') = '' AND model_name = 'qwen3-rerank'))
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS rerank_id,
                    (SELECT id FROM public.ai_embedding_configs
                     WHERE (model_key = 'Alibaba/text-embedding-v4'
                            OR (COALESCE(model_key, '') = '' AND model_name = 'text-embedding-v4'))
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS embedding_id
            """)
        )
    ).mappings().one()
    missing = [name for name, value in refs.items() if value is None]
    if missing:
        key = tuple(missing)
        if key not in _qa_missing_deps_warned:
            _qa_missing_deps_warned.add(key)
            logger.warning("[数据库] 跳过问答默认配置恢复，缺少依赖: %s", ", ".join(missing))
        return False

    fast_id = refs["fast_llm_id"]
    rewrite_scene = {
        "enabled": True,
        "llm_config_id": fast_id,
        "llm_parameters": {
            "extra_headers": None,
            "provider_extra": {},
            "default_parameters": {},
        },
        "max_query_chars": 1000,
        "prompt_template_id": refs["rewrite_prompt_id"],
        "prompt_template_mode": "system",
    }
    answer_llm_config = {
        "llm_config_id": fast_id,
        "llm_parameters": {},
        "prompt_template_id": refs["answer_prompt_id"],
        "prompt_template_mode": "system",
    }
    fast_llm_config = {
        "intent": {
            "llm_config_id": fast_id,
            "llm_parameters": {
                "extra_headers": None,
                "provider_extra": {},
                "default_parameters": {},
            },
            "prompt_template_id": refs["intent_prompt_id"],
        },
        # 阶段 6a：prompt_optimize / eval / graph_extract 三分区迁 ai_llm_tasks
        #（系统设置 → 任务模型），默认配置不再种三分区 JSONB
    }
    retrieval_config = {
        "top_k": 20,
        "graph_id": None,
        "retrieve_n": 50,
        "graph_store": "neo4j",
        "dense_weight": 1.0,
        "mode_routing": None,
        "rerank_top_n": 20,
        "enable_rerank": True,
        "rewrite_scene": rewrite_scene,
        "sparse_weight": 1.0,
        "graph_max_hops": 2,
        "retrieval_mode": "mix",
        "query_decompose": None,
        "rerank_model_id": refs["rerank_id"],
        "adaptive_routing": None,
        "rerank_threshold": 0.5,
        "parent_max_tokens": 8000,
        "graph_result_limit": 20,
        "parent_inject_mode": "full",
        "sparse_quota_terms": 3,
        "sparse_quota_top_k": 3,
        "graph_source_enrich": True,
        "web_search_fallback": None,
        "enable_hybrid_search": True,
        "parent_window_tokens": 600,
        "similarity_threshold": 0.3,
        "enable_graph_retrieve": True,
        "enable_parent_context": False,
        "graph_text_unit_top_k": 6,
        "inject_parent_content": True,
        "graph_mix_inject_quota": 8,
        "graph_bridge_embed_rank": True,
        "hybrid_fallback_strategy": "dense_only",
        "graph_edge_type_allowlist": [],
        "graph_global_inject_quota": 6,
        "graph_global_result_limit": 16,
        "graph_global_vector_top_k": 32,
        "graph_source_enrich_top_k": 12,
        "graph_bridge_candidate_limit": 200,
        "graph_source_enrich_max_chars": 800,
    }
    knowledge_base = {
        "provider": "milvus",
        "dimension": 1024,
        "vector_db_name": "Milvus",
        "collection_name": "story_fanren",
        "collection_names": ["knowledge_news"],
        "embedding_config_id": refs["embedding_id"],
    }

    result = await conn.execute(
        text("""
            INSERT INTO public.qa_configs
                (name, description, answer_llm_config, fast_llm_config,
                 retrieval_config, rewrite_scene, knowledge_base, is_active, deleted_flag)
            SELECT
                '默认配置', NULL, CAST(:answer AS jsonb), CAST(:fast AS jsonb),
                CAST(:retrieval AS jsonb), CAST(:rewrite AS jsonb),
                CAST(:knowledge_base AS jsonb), true, false
            WHERE NOT EXISTS (SELECT 1 FROM public.qa_configs)
        """),
        {
            "answer": json.dumps(answer_llm_config, ensure_ascii=False),
            "fast": json.dumps(fast_llm_config, ensure_ascii=False),
            "retrieval": json.dumps(retrieval_config, ensure_ascii=False),
            "rewrite": json.dumps(rewrite_scene, ensure_ascii=False),
            "knowledge_base": json.dumps(knowledge_base, ensure_ascii=False),
        },
    )
    return bool(result.rowcount)


async def _backfill_preset_stages(conn) -> bool:
    """把历史预设升级为完整问答预设。

    意图/规划仅在新列为空时从旧全局配置回填；检索数量同时收敛到
    问答预设的最低质量基线（初召回 >= 20，最终上下文 >= 10）。
    应答节只保留提示词模板（预设不绑 LLM，模型固定走全局编排）：
    空应答节从全局行回填 prompt_template_id，历史行遗留的
    llm_config_id / llm_parameters 旧键幂等剥离。
    WHERE 守卫只命中真正需要修补的行——已合规的行不再每次启动空写
    （PG 的 rowcount 按 WHERE 命中行计，须由守卫保证命中即有改动），
    返回是否有行被实际补齐，供调用方按需打印 INFO。
    """
    from sqlalchemy import text

    backfilled = await conn.execute(text("""
        UPDATE public.qa_presets AS preset
        SET intent_config = CASE
                WHEN preset.intent_config = '{}'::jsonb
                THEN COALESCE(config.fast_llm_config->'intent', '{}'::jsonb)
                ELSE preset.intent_config
            END,
            planner_config = CASE
                WHEN preset.planner_config = '{}'::jsonb
                THEN COALESCE(config.rewrite_scene, config.retrieval_config->'rewrite_scene', '{}'::jsonb)
                ELSE preset.planner_config
            END,
            answer_config = CASE
                WHEN preset.answer_config = '{}'::jsonb
                     AND config.answer_llm_config ? 'prompt_template_id'
                THEN jsonb_build_object(
                    'prompt_template_id', config.answer_llm_config->'prompt_template_id'
                )
                WHEN preset.answer_config ? 'llm_config_id'
                     OR preset.answer_config ? 'llm_parameters'
                THEN preset.answer_config - 'llm_config_id' - 'llm_parameters'
                ELSE preset.answer_config
            END,
            retrieval_config = jsonb_set(
                jsonb_set(
                    jsonb_set(
                        preset.retrieval_config,
                        '{top_k}',
                        to_jsonb(GREATEST(COALESCE((preset.retrieval_config->>'top_k')::int, 10), 10)),
                        true
                    ),
                    '{similarity_threshold}',
                    to_jsonb(GREATEST(COALESCE((preset.retrieval_config->>'similarity_threshold')::numeric, 0.2), 0.2)),
                    true
                ),
                '{retrieve_n}',
                to_jsonb(GREATEST(
                    COALESCE((preset.retrieval_config->>'retrieve_n')::int, 20),
                    COALESCE((preset.retrieval_config->>'top_k')::int, 10),
                    20
                )),
                true
            ),
            schema_version = 1,
            revision = GREATEST(COALESCE(preset.revision, 1), 1)
        FROM (
            SELECT answer_llm_config, fast_llm_config, retrieval_config, rewrite_scene
            FROM public.qa_configs
            WHERE is_active = true AND deleted_flag = false
            ORDER BY updated_at DESC
            LIMIT 1
        ) AS config
        WHERE preset.deleted_flag = false
          AND (
               preset.intent_config = '{}'::jsonb
            OR preset.planner_config = '{}'::jsonb
            OR (preset.answer_config = '{}'::jsonb AND config.answer_llm_config ? 'prompt_template_id')
            OR preset.answer_config ? 'llm_config_id'
            OR preset.answer_config ? 'llm_parameters'
            OR preset.retrieval_config->>'top_k' IS NULL
            OR preset.retrieval_config->>'similarity_threshold' IS NULL
            OR preset.retrieval_config->>'retrieve_n' IS NULL
            OR COALESCE((preset.retrieval_config->>'top_k')::int, 10) < 10
            OR COALESCE((preset.retrieval_config->>'similarity_threshold')::numeric, 0.2) < 0.2
            OR COALESCE((preset.retrieval_config->>'retrieve_n')::int, 20) < GREATEST(COALESCE((preset.retrieval_config->>'top_k')::int, 10), 20)
            OR preset.schema_version IS DISTINCT FROM 1
            OR preset.revision IS DISTINCT FROM GREATEST(COALESCE(preset.revision, 1), 1)
          )
    """))
    clamped = await conn.execute(text("""
        UPDATE public.qa_presets
        SET retrieval_config = jsonb_set(
            retrieval_config,
            '{rerank_top_n}',
            to_jsonb(LEAST(
                GREATEST(
                    COALESCE((retrieval_config->>'rerank_top_n')::int, 10),
                    COALESCE((retrieval_config->>'top_k')::int, 10)
                ),
                COALESCE((retrieval_config->>'retrieve_n')::int, 20)
            )),
            true
        )
        WHERE deleted_flag = false
          AND COALESCE((retrieval_config->>'rerank_top_n')::int, 10)
              IS DISTINCT FROM LEAST(
                  GREATEST(COALESCE((retrieval_config->>'rerank_top_n')::int, 10),
                           COALESCE((retrieval_config->>'top_k')::int, 10)),
                  COALESCE((retrieval_config->>'retrieve_n')::int, 20)
              )
    """))
    return (backfilled.rowcount or 0) > 0 or (clamped.rowcount or 0) > 0


async def _core_tables_present() -> bool:
    """只读快速校验：跨域核心表齐备即视为 schema 就绪（不取迁移锁）。

    供迁移前置后的快速路径使用：选各域代表性表而非全表清单——
    前置步骤跑的是同一份代码，全量结构由它保证；此处只需识别
    "前置被跳过 / 库被重建" 这类明显失配，缺失即回退全量迁移。
    """
    from sqlalchemy import text

    async with engine.connect() as conn:
        got = (
            await conn.execute(text("""
                SELECT count(*) FROM (
                    SELECT to_regclass('public.qa_presets') AS reg
                    UNION ALL SELECT to_regclass('public.ai_llm_configs')
                    UNION ALL SELECT to_regclass('public.eval_runs')
                    UNION ALL SELECT to_regclass('public.knowledge_job_queue')
                ) t WHERE reg IS NOT NULL
            """))
        ).scalar()
    return bool(got and int(got) == 4)


async def init_db() -> None:
    """建表 + 幂等迁移 + 默认数据种子（全量幂等，无版本戳）。

    PostgreSQL 下三重自愈：
    1. 咨询锁（pg_try_advisory_lock）串行化并发启动的迁移初始化；
    2. 事务级 lock_timeout=3s：拿不到表锁快速失败，绝不在锁队列里无限排队；
    3. 列存在性预检：无新迁移的常规启动零 ALTER。
    所有迁移语句幂等，拿不到锁时按 backoff 重试即可收敛，
    多次失败后抛错由调用方记录并继续启动。

    迁移前置（``RAGWB_SCHEMA_READY=1``）：仅做只读核心表校验后直接返回，
    多进程启动不再挤占迁移锁；校验失败自动回退全量迁移，安全网不丢。
    """
    is_pg = engine.dialect.name == "postgresql"
    if is_pg and os.getenv(_SCHEMA_READY_ENV) == "1":
        try:
            if await _core_tables_present():
                logger.info("[数据库] 迁移前置已完成，跳过全量迁移（只读快速路径）")
                return
            logger.warning("[数据库] %s=1 但核心表缺失，回退全量迁移", _SCHEMA_READY_ENV)
        except Exception as e:  # noqa: BLE001 - 快速路径失败不阻断启动
            logger.warning("[数据库] 迁移快速路径校验失败，回退全量迁移 错误=%s", e)
    last_error: Exception | None = None
    for attempt in range(1, _MIGRATION_MAX_ATTEMPTS + 1):
        try:
            await _init_schema(is_pg)
            return
        except _MigrationLockBusy as e:
            last_error = e
            wait = min(30, _MIGRATION_BACKOFF_SECONDS * attempt)
            log = logger.info if attempt <= _MIGRATION_INFO_ATTEMPTS else logger.warning
            log(
                "[数据库] 启动迁移锁忙（第 %d/%d 次尝试），%ds 后重试：%s",
                attempt, _MIGRATION_MAX_ATTEMPTS, wait, e,
            )
            await asyncio.sleep(wait)
    raise RuntimeError(f"数据库启动迁移多次重试仍未获得迁移锁: {last_error}")


async def _init_schema(is_pg: bool) -> None:
    degraded: list[str] = []  # 降级段记录：某段迁移告警时仅记日志，幂等语句下次启动重跑自愈
    try:
        # 迁移包含 DDL 与默认数据写入；必须使用 begin()，否则 connect() 的
        # 隐式事务会在连接归还时回滚，表现为“启动日志成功但新列从未落库”。
        async with engine.begin() as conn:
            # 确保 public schema 存在（mem0 pgvector 强依赖 public schema 进行元数据查询与建表）
            from sqlalchemy import text
            if is_pg:
                # 事务级咨询锁：commit/rollback 即自动释放，进程中断（reload/kill）
                # 也不残留——session 级锁依赖显式 unlock，迁移中途被杀会永久持锁
                # 阻塞所有后续实例启动（历史上已出现 reload 残留锁）。
                got = (
                    await conn.execute(
                        text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": _PG_MIGRATION_LOCK_KEY}
                    )
                ).scalar()
                if not got:
                    raise _MigrationLockBusy("pg_advisory_xact_lock 未获取（其他实例正在初始化）")
            try:
                await conn.execute(text("CREATE SCHEMA IF NOT EXISTS public;"))
            except Exception as e:
                logger.warning("[数据库] 尝试创建 public 模式失败，错误=%s", e)

            # 确保启用 pgvector 扩展并定位在 public schema 下
            try:
                await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public;"))
            except Exception as e:
                try:
                    await conn.execute(text("ALTER EXTENSION vector SET SCHEMA public;"))
                except Exception as alter_e:
                    logger.warning("[数据库] 尝试启用或调整 pgvector 扩展到 public 模式失败，主错误=%s，次错误=%s", e, alter_e)

            # 会话级快速失败：ALTER 拿不到锁 3s 即放弃（配合外层退避重试），绝不在锁队列里悬挂
            if is_pg:
                await conn.execute(text("SET lock_timeout = '3s'"))
            # studio_* → 知识域表名（方案 §8/§9：业务路径不再出现 studio_* 表）。
            # RENAME 保行保 ID 零数据风险；必须先于列守卫/其他段执行——后续段
            # 全部按新名读写。索引/约束名同步去 studio 前缀（保持 schema 干净）。
            if is_pg:
                try:
                    await conn.execute(text("SAVEPOINT studio_rename"))
                    for _old, _new in (
                        ("studio_pipeline_jobs", "knowledge_job_queue"),
                        ("kb_job_queue", "knowledge_job_queue"),
                        ("studio_pipeline_artifacts", "kb_pipeline_artifacts"),
                        ("studio_collection_metadata", "kb_collection_metadata"),
                        ("studio_chunking_strategies", "kb_chunking_strategies"),
                        ("studio_document_loaders", "kb_document_loaders"),
                    ):
                        await conn.execute(text(
                            f"DO $$ DECLARE o text := '{_old}'; n text := '{_new}'; "
                            "BEGIN "
                            "IF to_regclass('public.' || o) IS NOT NULL "
                            "AND to_regclass('public.' || n) IS NULL THEN "
                            "EXECUTE format('ALTER TABLE public.%I RENAME TO %I', o, n); "
                            "END IF; END $$"
                        ))
                    await conn.execute(text(
                        "DO $$ DECLARE r record; tgt text; BEGIN "
                        "FOR r IN SELECT indexname FROM pg_indexes "
                        "WHERE schemaname='public' AND indexname LIKE '%studio%' "
                        "LOOP tgt := replace(r.indexname, 'studio_', 'kb_'); "
                        "IF NOT EXISTS (SELECT 1 FROM pg_indexes "
                        "WHERE schemaname='public' AND indexname=tgt) THEN "
                        "EXECUTE format('ALTER INDEX public.%I RENAME TO %I', "
                        "r.indexname, tgt); END IF; "
                        "END LOOP; END $$"
                    ))
                    # 兼容视图退役：表名与代码实体一一对应，不保留旧名别名；
                    # 历史版本创建的 kb_job_queue 视图在此清理（只命中视图——
                    # 同名旧表已由上方更名段转为 knowledge_job_queue）
                    await conn.execute(text(
                        "DO $$ BEGIN "
                        "IF EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname = 'public' AND c.relname = 'kb_job_queue' "
                        "AND c.relkind IN ('v', 'm')) THEN "
                        "EXECUTE 'DROP VIEW public.kb_job_queue'; "
                        "END IF; END $$"
                    ))
                    await conn.execute(text("RELEASE SAVEPOINT studio_rename"))
                except Exception as e:
                    try:
                        await conn.execute(text("ROLLBACK TO SAVEPOINT studio_rename"))
                    except Exception:  # noqa: BLE001
                        pass
                    degraded.append("studio 表更名")
                    logger.warning("[数据库] studio_* 表更名失败 错误=%s", e)
            column_guard = await _load_column_guard(conn)
            try:
                schemas = {
                    table.schema
                    for table in SQLModel.metadata.tables.values()
                    if table.schema
                }
                for schema in sorted(schemas):
                    await conn.execute(CreateSchema(schema, if_not_exists=True))
                await conn.run_sync(SQLModel.metadata.create_all)
                if is_pg:
                    # 全表结构基线：所有业务表均以 id 为主键，并具备创建/更新
                    # 时间与操作者、逻辑删除五个标准字段。必须在任何 ORM 查询前
                    # 完成，否则新模型会向历史表查询不存在的列而直接 500。
                    await _ensure_standard_table_contract(conn, column_guard)
                # create_all 不会给已有表加列；评测重试依赖 sample_config，
                # 执行链路追踪依赖 eval_run_items.pipeline_trace
                try:
                    await _ensure_column(conn, column_guard, "public.eval_runs", "sample_config",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS sample_config jsonb")
                    await _ensure_column(conn, column_guard, "public.eval_run_items", "pipeline_trace",
                                         "ALTER TABLE public.eval_run_items ADD COLUMN IF NOT EXISTS pipeline_trace jsonb")
                    await _ensure_column(conn, column_guard, "public.eval_runs", "judge_llm_parameters",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS judge_llm_parameters jsonb")
                    await _ensure_column(conn, column_guard, "public.eval_runs", "retrieval_snapshot",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS retrieval_snapshot jsonb")
                    await _ensure_column(conn, column_guard, "public.eval_runs", "qa_error_rate",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS qa_error_rate numeric(6,4)")
                    await _ensure_column(conn, column_guard, "public.eval_runs", "priority",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS priority integer NOT NULL DEFAULT 0")
                    # 文档版本原始文件名/扩展名（V2 审计 §5）：object key 为纯哈希名，
                    # 解析路由必须依赖版本记录的扩展名而非物化临时文件后缀。
                    await _ensure_column(conn, column_guard, "public.document_versions", "original_filename",
                                         "ALTER TABLE public.document_versions "
                                         "ADD COLUMN IF NOT EXISTS original_filename varchar(512)")
                    await _ensure_column(conn, column_guard, "public.document_versions", "file_extension",
                                         "ALTER TABLE public.document_versions "
                                         "ADD COLUMN IF NOT EXISTS file_extension varchar(32)")
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS idx_eval_runs_queue "
                        "ON public.eval_runs (status, priority DESC, created_at, id)"
                    ))
                    await _ensure_column(conn, column_guard, "public.eval_run_items", "status",
                                         "ALTER TABLE public.eval_run_items "
                                         "ADD COLUMN IF NOT EXISTS status varchar(32) NOT NULL DEFAULT 'pending_answer'")
                    # 为已完成的历史 run 回填条目状态。新增列的 DEFAULT 只适合新行，
                    # 不能把已产生答案/评分的旧数据错误展示为“待回答”。
                    await conn.execute(text(
                        "UPDATE public.eval_run_items AS item "
                        "SET status = CASE "
                        "  WHEN item.error_message IS NOT NULL AND item.error_message <> '' THEN 'error' "
                        "  WHEN item.faithfulness IS NOT NULL "
                        "    OR item.answer_relevancy IS NOT NULL "
                        "    OR item.context_precision IS NOT NULL "
                        "    OR item.context_recall IS NOT NULL "
                        "    OR item.ragas_score IS NOT NULL THEN 'scored' "
                        "  WHEN item.generated_answer IS NOT NULL AND item.generated_answer <> '' THEN 'pending_score' "
                        "  ELSE 'error' "
                        "END "
                        "FROM public.eval_runs AS run "
                        "WHERE item.eval_run_id = run.id "
                        "  AND run.status IN ('done', 'failed') "
                        "  AND item.status = 'pending_answer'"
                    ))
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS idx_eval_run_items_status "
                        "ON public.eval_run_items (eval_run_id, status, id)"
                    ))
                    # timeout 是可重试、可与普通业务异常区分的终态；历史错误行中
                    # 可明确识别预算耗尽的记录一并回填，避免 UI 继续只显示“异常”。
                    await conn.execute(text(
                        "UPDATE public.eval_run_items SET status = 'timeout' "
                        "WHERE status = 'error' AND error_message IS NOT NULL "
                        "AND (error_message ILIKE '%超时%' "
                        "OR error_message ILIKE '%timeout%' "
                        "OR error_message ILIKE '%timed out%')"
                    ))
                except Exception as e:
                    degraded.append("评测表增量列")
                    logger.warning("[数据库] 补齐评测表增量列失败 错误=%s", e)
                # eval worker 领取/心跳列：评测执行已拆至独立 worker 进程
                try:
                    await _ensure_column(conn, column_guard, "public.eval_runs", "claimed_by",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS claimed_by varchar(64)")
                    await _ensure_column(conn, column_guard, "public.eval_runs", "claimed_at",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS claimed_at timestamp")
                    await _ensure_column(conn, column_guard, "public.eval_runs", "heartbeat_at",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS heartbeat_at timestamp")
                    # 评测运行取消（用户决策 #7）：POST /eval/runs/{id}/cancel 置位，
                    # worker 在题间/评分前检查该标志并落 canceled 终态
                    await _ensure_column(conn, column_guard, "public.eval_runs", "cancel_requested",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS cancel_requested boolean NOT NULL DEFAULT false")
                except Exception as e:
                    degraded.append("评测领取列")
                    logger.warning("[数据库] 补齐评测 worker 领取列失败 错误=%s", e)
                # 图谱词表展示配置（P1-10）：类型颜色/形状入库，跨设备一致
                try:
                    await _ensure_column(conn, column_guard, "public.graph_schema_type", "display_config",
                                         "ALTER TABLE public.graph_schema_type ADD COLUMN IF NOT EXISTS display_config jsonb")
                except Exception as e:
                    degraded.append("词表展示配置列")
                    logger.warning("[数据库] 补齐 graph_schema_type.display_config 失败 错误=%s", e)
                # 登记表"进行中"行：status/job_id/error_message；doc_id/file_path 放宽可空
                # （processing 占位行尚无产物文件与 doc_id，完成时回填）
                # 阶段 3（产物登记退役）：kb_pipeline_artifacts 增量列守卫段已删除，
                # 表本身进入 drop_dead_tables 清单。

                # 补齐评测 prompt 模板快照列与默认数据种子
                try:
                    await _ensure_column(conn, column_guard, "public.eval_runs", "judge_prompt_template_id",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS judge_prompt_template_id integer")
                except Exception as e:
                    degraded.append("评测提示词模板列")
                    logger.warning("[数据库] 补齐 eval_runs.judge_prompt_template_id 列失败 错误=%s", e)

                # 资源绑定改造 Phase 1：向量/图存储演进为连接实例模型；
                # runtime_profiles 三表由 create_all 直接建（新表无存量）
                try:
                    await _ensure_column(conn, column_guard, "public.ai_vector_databases", "engine_type",
                                         "ALTER TABLE public.ai_vector_databases ADD COLUMN IF NOT EXISTS engine_type varchar(32) NOT NULL DEFAULT 'milvus'")
                    await _ensure_column(conn, column_guard, "public.ai_vector_databases", "connection_config",
                                         "ALTER TABLE public.ai_vector_databases ADD COLUMN IF NOT EXISTS connection_config jsonb NOT NULL DEFAULT '{}'::jsonb")
                    await _ensure_column(conn, column_guard, "public.ai_vector_databases", "capabilities",
                                         "ALTER TABLE public.ai_vector_databases ADD COLUMN IF NOT EXISTS capabilities jsonb NOT NULL DEFAULT '{}'::jsonb")
                    await _ensure_column(conn, column_guard, "public.ai_vector_databases", "enabled",
                                         "ALTER TABLE public.ai_vector_databases ADD COLUMN IF NOT EXISTS enabled boolean NOT NULL DEFAULT true")
                    await _ensure_column(conn, column_guard, "public.ai_graph_stores", "engine_type",
                                         "ALTER TABLE public.ai_graph_stores ADD COLUMN IF NOT EXISTS engine_type varchar(32) NOT NULL DEFAULT 'neo4j'")
                    await _ensure_column(conn, column_guard, "public.ai_graph_stores", "connection_config",
                                         "ALTER TABLE public.ai_graph_stores ADD COLUMN IF NOT EXISTS connection_config jsonb NOT NULL DEFAULT '{}'::jsonb")
                    await _ensure_column(conn, column_guard, "public.ai_graph_stores", "enabled",
                                         "ALTER TABLE public.ai_graph_stores ADD COLUMN IF NOT EXISTS enabled boolean NOT NULL DEFAULT true")
                except Exception as e:
                    degraded.append("连接实例列")
                    logger.warning("[数据库] 补齐连接实例列失败 错误=%s", e)
                # 知识库直配模式（数据模型精简报告）：存量表补列 + 约束 + 部分唯一索引。
                # 新表（knowledge_* 配置表/索引修订/文档域/加工域/领域任务）由 create_all 建全。
                try:
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "tenant_id",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS tenant_id bigint NOT NULL DEFAULT 0")
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "type",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS type varchar(16) NOT NULL DEFAULT 'rag'")
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "index_strategy",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS index_strategy varchar(32) NOT NULL DEFAULT 'rag_vector'")
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "storage_instance_id",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS storage_instance_id bigint")
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "active_index_revision_id",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS active_index_revision_id bigint")
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "config_revision",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS config_revision bigint NOT NULL DEFAULT 1")
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "tags",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS tags json NOT NULL DEFAULT '[]'::json")
                    await _ensure_column(conn, column_guard, "public.ai_file_storages", "capabilities",
                                         "ALTER TABLE public.ai_file_storages ADD COLUMN IF NOT EXISTS capabilities json NOT NULL DEFAULT '{}'::json")
                    await _ensure_column(conn, column_guard, "public.ai_file_storages", "config_revision",
                                         "ALTER TABLE public.ai_file_storages ADD COLUMN IF NOT EXISTS config_revision bigint NOT NULL DEFAULT 1")
                    # 存量 KB 的 storage_instance_id 回填 local-default（旧链路文件本就落本地盘；
                    # 种子由 lifespan 创建，首轮未命中则下轮启动自愈）
                    await conn.execute(text(
                        "UPDATE public.knowledge_bases SET storage_instance_id = ("
                        "  SELECT id FROM public.ai_file_storages"
                        "  WHERE storage_type = 'local' AND storage_name = 'local-default'"
                        "    AND is_builtin = true AND deleted_flag = false LIMIT 1"
                        ") WHERE storage_instance_id IS NULL"
                    ))
                    # 函数性部分唯一索引（声明式元数据不表达，走幂等 DDL）
                    await conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ux_knowledge_bases_tenant_name_active"
                        " ON public.knowledge_bases (tenant_id, lower(name)) WHERE deleted_flag = false"
                    ))
                    # 新表上的部分唯一索引也走幂等 DDL 自愈：create_all 只建缺失表，
                    # 不补既有表的缺失索引（历史建表元数据缺索引时永远缺）
                    await conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ux_kb_one_active_index_revision"
                        " ON public.knowledge_index_revisions (knowledge_base_id) WHERE state = 'active'"
                    ))
                    await conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ux_kb_external_document_active"
                        " ON public.knowledge_documents (knowledge_base_id, source_type, external_id)"
                        " WHERE external_id IS NOT NULL AND deleted_flag = false"
                    ))
                    # 外键（幂等守卫：已存在则跳过）
                    await _ensure_pg_constraint(
                        conn, "public.knowledge_bases", "fk_kb_storage_instance",
                        "ALTER TABLE public.knowledge_bases ADD CONSTRAINT fk_kb_storage_instance"
                        " FOREIGN KEY (storage_instance_id) REFERENCES public.ai_file_storages(id)",
                    )
                except Exception as e:
                    degraded.append("知识库直配列/约束")
                    logger.warning("[数据库] 补齐知识库直配模式列与约束失败 错误=%s", e)
                # 旧链路删除（方案 §8 步骤 6）：RuntimeProfile 三表随直配+回填
                # 旧链路删除（方案 §8 步骤 6）：RuntimeProfile 三表随直配+回填
                # 完成而下线——KB 旧运行时列先删（FK 阻断 DROP），再 DROP 三表。
                try:
                    await conn.execute(text("SAVEPOINT drop_runtime_profiles"))
                    await conn.execute(text(
                        "ALTER TABLE public.knowledge_bases"
                        " DROP COLUMN IF EXISTS ingest_runtime_version_id,"
                        " DROP COLUMN IF EXISTS graph_runtime_version_id,"
                        " DROP COLUMN IF EXISTS graph_namespace,"
                        " DROP COLUMN IF EXISTS runtime_fingerprint"
                    ))
                    await conn.execute(text(
                        "DROP TABLE IF EXISTS public.runtime_profile_bindings CASCADE"
                    ))
                    await conn.execute(text(
                        "DROP TABLE IF EXISTS public.runtime_profile_versions CASCADE"
                    ))
                    await conn.execute(text(
                        "DROP TABLE IF EXISTS public.runtime_profiles CASCADE"
                    ))
                    await conn.execute(text("RELEASE SAVEPOINT drop_runtime_profiles"))
                except Exception as e:
                    try:
                        await conn.execute(text("ROLLBACK TO SAVEPOINT drop_runtime_profiles"))
                    except Exception:  # noqa: BLE001
                        pass
                    degraded.append("RuntimeProfile 下线")
                    logger.warning("[数据库] RuntimeProfile 三表下线失败 错误=%s", e)
                # 宿主表 JSONB 收敛列（阶段 3 产物登记退役 + 阶段 4 集合登记退役）：
                # create_all 不给已有表加列，存量库需幂等补齐——对象位置/索引事实/
                # 中间产物 Trace/物理集合清单分别收敛进 document_versions.
                # storage_locations/index_states、document_processing_attempts.trace、
                # knowledge_index_revisions.collection_manifest（旧登记表见下方死表
                # 清理，宿主列必须先于 DROP 就位）。
                try:
                    await _ensure_column(conn, column_guard, "public.document_versions", "storage_locations",
                                         "ALTER TABLE public.document_versions ADD COLUMN IF NOT EXISTS storage_locations json NOT NULL DEFAULT '[]'::json")
                    await _ensure_column(conn, column_guard, "public.document_versions", "index_states",
                                         "ALTER TABLE public.document_versions ADD COLUMN IF NOT EXISTS index_states json NOT NULL DEFAULT '{}'::json")
                    await _ensure_column(conn, column_guard, "public.document_processing_attempts", "trace",
                                         "ALTER TABLE public.document_processing_attempts ADD COLUMN IF NOT EXISTS trace json NOT NULL DEFAULT '[]'::json")
                    await _ensure_column(conn, column_guard, "public.knowledge_index_revisions", "collection_manifest",
                                         "ALTER TABLE public.knowledge_index_revisions ADD COLUMN IF NOT EXISTS collection_manifest json NOT NULL DEFAULT '[]'::json")
                except Exception as e:
                    degraded.append("宿主表 JSONB 收敛列")
                    logger.warning("[数据库] 补齐宿主表 JSONB 收敛列失败 错误=%s", e)
                # 死表清理（数据模型精简报告 · 7 表压缩 + 阶段 2 目录表退役 +
                # 阶段 3 产物登记退役 + 阶段 4 集合登记退役）：
                # 直配六表收敛进 knowledge_base_configs、领域任务四表收敛进
                # knowledge_operations、collections/stage_runs/artifacts/
                # storage_objects/index_states 转宿主表 JSONB
                # （collection_manifest/trace/storage_locations/index_states）；
                # gw_usage_ledger 为计量桩表（自迭代0 建表后从未产生任何行）；
                # kb_document_loaders / kb_chunking_strategies 目录表退役——
                # 目录事实源改为代码注册表（engine LoaderFactory /
                # ChunkStrategyFactory 的 catalog），运行时数据无消费方，直接 DROP；
                # kb_pipeline_artifacts 产物登记表退役——中间产物元数据收敛为
                # document_processing_attempts.trace JSONB 与 GRAPH_DIR 产物文件
                # （studio_pipeline_artifacts 更名发生在同段之前，DROP 按新名命中）；
                # kb_collection_metadata 集合登记表退役——物理集合事实源转为
                # 向量库实查 + 激活修订 collection_manifest（阶段 4，
                # studio_collection_metadata 更名段在前，DROP 按新名命中）；
                # graph_build_state 图谱构建状态表退役——文档级增量簿记迁
                # knowledge_operations(graph_build) 的 progress.document_ledger
                # JSONB（阶段 5，活库 32→31 表）。
                try:
                    await conn.execute(text("SAVEPOINT drop_dead_tables"))
                    for _dead in (
                        "knowledge_base_model_bindings",
                        "knowledge_base_parser_bindings",
                        "knowledge_base_processing_configs",
                        "knowledge_base_media_configs",
                        "knowledge_base_index_configs",
                        "knowledge_base_graph_configs",
                        "knowledge_base_collections",
                        "knowledge_processing_presets",
                        "document_storage_objects",
                        "document_index_states",
                        "document_processing_stage_runs",
                        "document_processing_artifacts",
                        "knowledge_graph_builds",
                        "knowledge_graph_build_documents",
                        "knowledge_storage_migrations",
                        "knowledge_background_tasks",
                        "gw_usage_ledger",
                        "kb_document_loaders",
                        "kb_chunking_strategies",
                        "kb_pipeline_artifacts",
                        "kb_collection_metadata",
                        "graph_build_state",
                    ):
                        await conn.execute(
                            text(f"DROP TABLE IF EXISTS public.{_dead} CASCADE")
                        )
                    await conn.execute(text("RELEASE SAVEPOINT drop_dead_tables"))
                except Exception as e:
                    try:
                        await conn.execute(text("ROLLBACK TO SAVEPOINT drop_dead_tables"))
                    except Exception:  # noqa: BLE001
                        pass
                    degraded.append("死表清理")
                    logger.warning("[数据库] 死表清理失败 错误=%s", e)

                try:
                    result = await conn.execute(text(
                        "SELECT id FROM public.ai_prompt_templates WHERE template_type = 20 AND deleted_flag = false LIMIT 1"
                    ))
                    row = result.fetchone()
                    eval_tpl_id = row[0] if row else None
                    if not eval_tpl_id:
                        ins_res = await conn.execute(text("""
                            INSERT INTO public.ai_prompt_templates (
                                template_code, template_name, template_type, language, version,
                                system_prompt, user_prompt_template, variables, description, is_enabled,
                                deleted_flag
                            ) VALUES (
                                'ragas_context_precision_v1',
                                'RAGAS上下文精确率评测',
                                20,
                                1,
                                'v1.0',
                                E'# 角色\\n你是专业的 RAG 检索上下文精确率评测裁判。\\n\\n# 任务\\n给定用户问题（question）、参考答案（answer）和检索到的上下文片段（context），判断该上下文是否对推导参考答案有用。\\n\\n# 判定准则\\n1. 包含任一部分答案所需信息即为有用（verdict 1）：即使仅覆盖多要点答案的一部分（如新闻双事实题中的一个事件、部分关键数字或实体），也必须判定为有用（verdict 1）。部分覆盖仍然算有用。\\n2. 只有当上下文与问题和答案完全无关、不包含推导答案所需的任何有效信息时，才判定为无用（verdict 0）。\\n3. 保持客观公正，严格依据给定的参考答案与上下文核对事实。\\n\\n# 输出契约\\n必须输出严格合法的 JSON 对象，包含 reason 和 verdict 两个字段，不要使用 Markdown 代码块或额外文本包裹：\\n{"reason": "<判定原因说明>", "verdict": 1} 或 {"reason": "<判定原因说明>", "verdict": 0}\\n\\n# 示例\\n## 示例 1（有用 · 包含部分关键事实）\\n输入:\\nquestion: 港珠澳大桥珠海公路口岸在7月和8月第一个周末的出入境车辆数分别达到了哪些记录？\\ncontext: 港珠澳大桥珠海公路口岸出入境车辆持续攀升，8月6日单日出入境车辆数首次突破1万辆次，达到10300辆次。\\nanswer: 7月23日周末出入境车辆数达到单日9800辆次的记录；8月6日首次突破单日1万辆次，达到10300辆次。\\n输出:\\n{"reason": "该上下文包含了答案中8月6日10300辆次这一关键事实，虽未覆盖7月的9800辆次记录，但提供了部分答案所需信息，对推导答案是有用的。", "verdict": 1}\\n\\n## 示例 2（无用 · 完全无关）\\n输入:\\nquestion: 中国证监会为活跃资本市场采取了哪些具体措施？\\ncontext: 中新网新疆塔城8月2日电 随着暑期旅游旺季的到来，进入7月，新疆塔城巴克图口岸边境游持续升温，出入境旅客数量稳步增长。\\nanswer: 包括优化互联互通机制、增设人民币股票交易柜台、降低证券交易经手费及同步降低佣金费率等措施。\\n输出:\\n{"reason": "该上下文讲述的是新疆边境口岸旅游情况，与证监会活跃资本市场的措施完全无关，不包含推导答案所需的任何信息。", "verdict": 0}',
                                E'question:\\n{{question}}\\n\\ncontext:\\n{{context}}\\n\\nanswer:\\n{{answer}}',
                                '{"question": "用户当前问题", "context": "待评估的检索切块", "answer": "参考答案（Ground Truth）"}'::jsonb,
                                'RAGAS 评测裁判提示词：评估检索上下文对于推导参考答案是否有用（支持多要点部分覆盖判定）',
                                true,
                                false
                            ) RETURNING id
                        """))
                        ins_row = ins_res.fetchone()
                        eval_tpl_id = ins_row[0] if ins_row else None
                    # 阶段 6a：eval 分区已迁 ai_llm_tasks，不再回写
                    # fast_llm_config.eval 绑定；模板种子保留供任务模型选择
                except Exception as e:
                    degraded.append("RAGAS 种子")
                    logger.warning("[数据库] 初始化 RAGAS 评测提示词种子或补齐绑定失败 错误=%s", e)

                # 补齐图谱抽取提示词种子与编排场景绑定
                try:
                    graph_tpl_row = (
                        await conn.execute(text(
                            "SELECT id FROM public.ai_prompt_templates "
                            "WHERE template_type = 19 AND deleted_flag = false LIMIT 1"
                        ))
                    ).fetchone()
                    graph_tpl_id = graph_tpl_row[0] if graph_tpl_row else None
                    if not graph_tpl_id:
                        from foundation.domains.graph.services.build.extract import (
                            DEFAULT_EXTRACTION_SYSTEM_PROMPT,
                            DEFAULT_EXTRACTION_USER_PROMPT,
                        )

                        ins_res = await conn.execute(
                            text("""
                                INSERT INTO public.ai_prompt_templates (
                                    template_code, template_name, template_type, language, version,
                                    system_prompt, user_prompt_template, variables, description, is_enabled,
                                    deleted_flag
                                ) VALUES (
                                    'graph_extract_v1', '图谱抽取（实体与关系）', 19, 1, 'v1.0',
                                    :system_prompt, :user_prompt, CAST(:variables AS jsonb),
                                    '图谱构建窗口抽取提示词：按类型词表（含说明/示例）抽取实体与关系，输出严格 JSON',
                                    true,
                                    false
                                ) RETURNING id
                            """),
                            {
                                "system_prompt": DEFAULT_EXTRACTION_SYSTEM_PROMPT,
                                "user_prompt": DEFAULT_EXTRACTION_USER_PROMPT,
                                "variables": json.dumps(
                                    {
                                        "schema": "类型词表（实体/关系类型 JSON，含说明/示例）",
                                        "passage": "待抽取的文本窗口（[C1..] 编号）",
                                    },
                                    ensure_ascii=False,
                                ),
                            },
                        )
                        ins_row = ins_res.fetchone()
                        graph_tpl_id = ins_row[0] if ins_row else None
                    # 阶段 6a：graph_extract 分区已迁 ai_llm_tasks，不再回写
                    # fast_llm_config.graph_extract 绑定；19 类模板种子保留
                except Exception as e:
                    degraded.append("图谱种子")
                    logger.warning("[数据库] 初始化图谱抽取提示词种子或补齐绑定失败 错误=%s", e)

                # 问答预设表结构迁移（表 qa_presets）。
                # 内置系统预设已下线：不再种子任何预设场景（预设列表初始为空，需用户自建）；
                # 预设口径：不钦定具体知识库，只带 kb_filter 能力约束。
                try:
                    await _ensure_column(
                        conn, column_guard, "public.qa_presets", "intent_config",
                        "ALTER TABLE public.qa_presets ADD COLUMN IF NOT EXISTS "
                        "intent_config jsonb NOT NULL DEFAULT '{}'::jsonb",
                    )
                    await _ensure_column(
                        conn, column_guard, "public.qa_presets", "planner_config",
                        "ALTER TABLE public.qa_presets ADD COLUMN IF NOT EXISTS "
                        "planner_config jsonb NOT NULL DEFAULT '{}'::jsonb",
                    )
                    await _ensure_column(
                        conn, column_guard, "public.qa_presets", "schema_version",
                        "ALTER TABLE public.qa_presets ADD COLUMN IF NOT EXISTS "
                        "schema_version integer NOT NULL DEFAULT 1",
                    )
                    await _ensure_column(
                        conn, column_guard, "public.qa_presets", "revision",
                        "ALTER TABLE public.qa_presets ADD COLUMN IF NOT EXISTS "
                        "revision integer NOT NULL DEFAULT 1",
                    )
                    # 应答节（预设驱动问答的生成侧配置）：存量行由 _backfill_preset_stages
                    # 从全局激活行 answer_llm_config 回填
                    await _ensure_column(
                        conn, column_guard, "public.qa_presets", "answer_config",
                        "ALTER TABLE public.qa_presets ADD COLUMN IF NOT EXISTS "
                        "answer_config jsonb NOT NULL DEFAULT '{}'::jsonb",
                    )
                    # 一次性列收敛：knowledge_bases（具体绑定，已废弃）→ kb_filter（能力约束）
                    await conn.execute(text(
                        "ALTER TABLE public.qa_presets DROP COLUMN IF EXISTS knowledge_bases"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE public.qa_presets ADD COLUMN IF NOT EXISTS kb_filter jsonb"
                    ))
                    # 内置系统预设下线：软删除历史种子行（幂等，无需版本戳；用户自建预设不受影响）。
                    cleanup = await conn.execute(text("""
                        UPDATE public.qa_presets
                        SET deleted_flag = true, is_current = false
                        WHERE is_system = true AND deleted_flag = false
                    """))
                    removed = int(getattr(cleanup, "rowcount", 0) or 0)
                    if removed > 0:
                        logger.info("[数据库] 已下线内置问答预设 %d 个", removed)
                    # 唯一启用脏数据归一（幂等）：历史版本允许 is_current 与 enabled 脱钩
                    # （is_current 可落在停用行上），全局至多保留一行启用+当前；
                    # 保留优先级 = 完整生效行 > 启用行 > 最近更新。
                    await conn.execute(text("""
                        WITH keep AS (
                            SELECT id FROM public.qa_presets
                            WHERE deleted_flag = false
                            ORDER BY (enabled AND is_current) DESC, enabled DESC,
                                     updated_at DESC NULLS LAST, id DESC
                            LIMIT 1
                        )
                        UPDATE public.qa_presets AS p
                        SET enabled = (p.id = (SELECT id FROM keep)),
                            is_current = (p.id = (SELECT id FROM keep))
                        WHERE p.deleted_flag = false
                          AND (
                               p.enabled IS DISTINCT FROM (p.id = (SELECT id FROM keep))
                            OR p.is_current IS DISTINCT FROM (p.id = (SELECT id FROM keep))
                          )
                    """))
                    # 函数性部分唯一索引（声明式元数据不表达，走幂等 DDL）：
                    # 非删除行中 enabled / is_current 各自全局唯一（服务层两阶段写入保证不瞬时违规）
                    await conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ux_qa_presets_one_enabled"
                        " ON public.qa_presets ((1)) WHERE deleted_flag = false AND enabled"
                    ))
                    await conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ux_qa_presets_one_current"
                        " ON public.qa_presets ((1)) WHERE deleted_flag = false AND is_current"
                    ))
                except Exception as e:
                    degraded.append("问答预设表结构迁移")
                    logger.warning("[数据库] 问答预设表结构迁移/内置预设清理失败 错误=%s", e)

                # M2a/M2d（v2）：模型配置表凭据列——model_key / protocol / credential_id。
                # 新表（目录三表、凭据、厂商档案、图库连接、用量台账、会话/消息）由 create_all 建表。
                # 注意：先补齐全部列，再建索引（事务内先建索引会因列不存在而中断整段迁移）。
                # R4 收紧：api_key_env / api_key_cipher 死列退役（运行时只认 credential_id 绑定）。
                try:
                    for table in ("ai_llm_configs", "ai_embedding_configs", "ai_rerank_configs"):
                        await _ensure_column(
                            conn, column_guard, f"public.{table}", "model_key",
                            f"ALTER TABLE public.{table} ADD COLUMN IF NOT EXISTS model_key varchar(256)",
                        )
                        await _ensure_column(
                            conn, column_guard, f"public.{table}", "credential_id",
                            f"ALTER TABLE public.{table} ADD COLUMN IF NOT EXISTS credential_id bigint",
                        )
                    await _ensure_column(
                        conn, column_guard, "public.ai_llm_configs", "protocol",
                        "ALTER TABLE public.ai_llm_configs ADD COLUMN IF NOT EXISTS protocol varchar(32)",
                    )
                    await _ensure_column(
                        conn, column_guard, "public.ai_web_search_configs", "credential_id",
                        "ALTER TABLE public.ai_web_search_configs ADD COLUMN IF NOT EXISTS credential_id bigint",
                    )
                    for table in ("ai_llm_configs", "ai_embedding_configs", "ai_rerank_configs",
                                  "ai_web_search_configs"):
                        await conn.execute(text(
                            f"CREATE INDEX IF NOT EXISTS ix_{table}_credential_id "
                            f"ON public.{table} (credential_id)"
                        ))
                        await conn.execute(text(
                            f"ALTER TABLE public.{table} DROP COLUMN IF EXISTS api_key_cipher"
                        ))
                        await conn.execute(text(
                            f"ALTER TABLE public.{table} DROP COLUMN IF EXISTS api_key_env"
                        ))
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_ai_llm_configs_model_key "
                        "ON public.ai_llm_configs (model_key)"
                    ))
                except Exception as e:
                    degraded.append("模型配置凭据列")
                    logger.warning("[数据库] 补齐模型配置凭据列失败 错误=%s", e)

                # R3（凭据显式绑定）：厂商注册表能力列 + 凭据表唯一口径调整
                # （删 category、provider 唯一 → name 唯一、放开同厂商多凭据）。
                try:
                    await _ensure_column(
                        conn, column_guard, "public.ai_vector_databases", "credential_id",
                        "ALTER TABLE public.ai_vector_databases "
                        "ADD COLUMN IF NOT EXISTS credential_id bigint",
                    )
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_ai_vector_databases_credential_id "
                        "ON public.ai_vector_databases (credential_id)"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE public.ai_credentials DROP COLUMN IF EXISTS category"
                    ))
                    await conn.execute(text(
                        "DROP INDEX IF EXISTS ux_ai_credentials_provider_active"
                    ))
                    await conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ux_ai_credentials_name_active "
                        "ON public.ai_credentials (name) WHERE deleted_flag = false"
                    ))
                except Exception as e:
                    degraded.append("凭据绑定表结构调整")
                    logger.warning("[数据库] 凭据绑定表结构调整失败 错误=%s", e)

                # R3：存量配置行按厂商回填 credential_id（幂等：仅补 NULL 行）。
                # 多凭据厂商取最早一条（与旧运行时 ORDER BY id LIMIT 1 口径一致）；
                # UI 不提供「解绑」，重启重填无副作用。别名组归一见
                # engine.provider.credentials.provider_lookup_candidates。
                try:
                    from foundation.engine.provider.credentials import (
                        provider_lookup_candidates,
                    )

                    _BINDING_TABLES = (
                        "ai_llm_configs", "ai_embedding_configs", "ai_rerank_configs",
                        "ai_web_search_configs", "ai_vector_databases",
                    )
                    _backfilled = 0
                    for _table in _BINDING_TABLES:
                        _providers = (
                            await conn.execute(text(
                                f"SELECT DISTINCT provider FROM public.{_table} "
                                "WHERE credential_id IS NULL AND deleted_flag = false "
                                "AND provider IS NOT NULL"
                            ))
                        ).scalars().all()
                        for _provider in _providers:
                            for _candidate in provider_lookup_candidates(str(_provider)):
                                _cred_id = (
                                    await conn.execute(text(
                                        "SELECT id FROM public.ai_credentials "
                                        "WHERE provider = :p AND deleted_flag = false "
                                        "AND status = 'active' ORDER BY id LIMIT 1"
                                    ), {"p": _candidate})
                                ).scalar()
                                if _cred_id is None:
                                    continue
                                _n = (
                                    await conn.execute(text(
                                        f"UPDATE public.{_table} SET credential_id = :cid "
                                        "WHERE credential_id IS NULL AND deleted_flag = false "
                                        "AND provider = :p"
                                    ), {"cid": _cred_id, "p": _provider})
                                ).rowcount
                                _backfilled += int(_n or 0)
                                break
                    if _backfilled:
                        logger.info(
                            "[数据库] 存量配置凭据回填完成：%d 行绑定 credential_id",
                            _backfilled,
                        )
                except Exception as e:
                    degraded.append("存量配置凭据回填")
                    logger.warning("[数据库] 存量配置凭据回填失败 错误=%s", e)

                # R5（图数据库凭据绑定收口）：ai_graph_stores 补 credential_id 列；
                # 存量行自带密码密文的自动迁移为 basic 凭据并绑定（密码迁移后
                # 原列保留作回退，不再新写）。逐行 try/except：单行失败仅告警，
                # 运行时按旧密文列回退，不阻断启动。
                try:
                    await _ensure_column(
                        conn, column_guard, "public.ai_graph_stores", "credential_id",
                        "ALTER TABLE public.ai_graph_stores "
                        "ADD COLUMN IF NOT EXISTS credential_id bigint",
                    )
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_ai_graph_stores_credential_id "
                        "ON public.ai_graph_stores (credential_id)"
                    ))
                    from foundation.infra.secrets import decrypt_secret, encrypt_secret

                    _graph_rows = (
                        await conn.execute(text(
                            "SELECT id, name, engine_type, \"user\", password_cipher "
                            "FROM public.ai_graph_stores "
                            "WHERE credential_id IS NULL AND deleted_flag = false "
                            "AND password_cipher IS NOT NULL AND password_cipher != ''"
                        ))
                    ).mappings().all()
                    _graph_migrated = 0
                    for _row in _graph_rows:
                        try:
                            _plain = decrypt_secret(str(_row["password_cipher"]))
                            if not _plain:
                                continue
                            _base_name = f"{_row['name']} 凭据"
                            _cred_name = _base_name
                            _dup = (
                                await conn.execute(text(
                                    "SELECT id FROM public.ai_credentials "
                                    "WHERE name = :n AND deleted_flag = false LIMIT 1"
                                ), {"n": _cred_name})
                            ).scalar()
                            if _dup is not None:
                                _cred_name = f"{_base_name} #{_row['id']}"
                            _user_cipher = (
                                encrypt_secret(str(_row["user"])) if _row["user"] else None
                            )
                            _cred_id = (
                                await conn.execute(text(
                                    "INSERT INTO public.ai_credentials "
                                    "(name, provider, credential_type, username_cipher, password_cipher, status) "
                                    "VALUES (:n, :p, 'basic', :u, :pw, 'active') RETURNING id"
                                ),
                                {
                                    "n": _cred_name,
                                    "p": str(_row["engine_type"] or "neo4j"),
                                    "u": _user_cipher,
                                    "pw": encrypt_secret(_plain),
                                },
                                )
                            ).scalar_one()
                            await conn.execute(text(
                                "UPDATE public.ai_graph_stores SET credential_id = :cid "
                                "WHERE id = :gid"
                            ), {"cid": _cred_id, "gid": _row["id"]})
                            _graph_migrated += 1
                        except Exception as row_e:
                            logger.warning(
                                "[数据库] 图库连接 #%s 凭据迁移失败（运行时回退旧密文列） 错误=%s",
                                _row["id"], row_e,
                            )
                    if _graph_migrated:
                        logger.info(
                            "[数据库] 存量图库连接凭据迁移完成：%d 行绑定 credential_id",
                            _graph_migrated,
                        )
                except Exception as e:
                    degraded.append("图库凭据列与存量迁移")
                    logger.warning("[数据库] 图库凭据列补齐/存量迁移失败 错误=%s", e)

                # 厂商管理表场景标签列（厂商分类，重构后追加）：create_all 不给
                # 已有表加列，存量库幂等补齐
                try:
                    await _ensure_column(conn, column_guard, "public.ai_providers", "categories",
                                         "ALTER TABLE public.ai_providers "
                                         "ADD COLUMN IF NOT EXISTS categories jsonb")
                except Exception as e:
                    degraded.append("厂商场景标签列")
                    logger.warning("[数据库] 补齐 ai_providers.categories 失败 错误=%s", e)

                # 厂商数据重构（ai_providers 承接）：内置目录同步链路下线，
                # 遗留目录表一次性清理——cfg_* 旧表与 sync_model_catalog /
                # sync_provider_profile（同步快照，用户不维护；厂商档案由
                # ai_providers 首灌重建，配置行自持模型参数不受影响）。
                if is_pg:
                    try:
                        for legacy_t in (
                            "cfg_model_catalog",
                            "cfg_provider_profile",
                            "cfg_model_catalog_sync_log",
                            "cfg_catalog_alerts",
                            "sync_model_catalog",
                            "sync_provider_profile",
                        ):
                            await conn.execute(text(f"DROP TABLE IF EXISTS public.{legacy_t}"))
                    except Exception as e:
                        degraded.append("目录遗留表清理")
                        logger.warning("[数据库] 目录遗留表清理失败 错误=%s", e)

                # 表改名收尾（一次性数据搬运，幂等守卫：新表已有数据/旧表不存在则跳过）：
                # - rag_qa_config_defaults → qa_configs（预设配置归 qa_ 域）
                # - rag_llm_cache → graph_llm_cache（图谱域归 graph_ 前缀）
                # 仅对 PG 有意义（create_all 在 sqlite 测试库不会建出旧表）。
                if is_pg:
                    try:
                        for old_t, new_t in (
                            ("rag_qa_config_defaults", "qa_configs"),
                            ("rag_llm_cache", "graph_llm_cache"),
                        ):
                            old_exists = (
                                await conn.execute(text(
                                    "SELECT 1 FROM information_schema.tables "
                                    "WHERE table_name = :t AND table_schema = 'public'"
                                ), {"t": old_t})
                            ).scalar()
                            if not old_exists:
                                continue
                            cols = (
                                await conn.execute(text(
                                    "SELECT column_name FROM information_schema.columns "
                                    "WHERE table_name = :t AND table_schema = 'public'"
                                ), {"t": new_t})
                            ).scalars().all()
                            old_cols = (
                                await conn.execute(text(
                                    "SELECT column_name FROM information_schema.columns "
                                    "WHERE table_name = :t AND table_schema = 'public'"
                                ), {"t": old_t})
                            ).scalars().all()
                            common = [c for c in cols if c in old_cols]
                            if common:
                                col_list = ", ".join(common)
                                await conn.execute(text(
                                    f"INSERT INTO public.{new_t} ({col_list}) "
                                    f"SELECT {col_list} FROM public.{old_t} "
                                    f"WHERE NOT EXISTS (SELECT 1 FROM public.{new_t})"
                                ))
                            await conn.execute(text(f"DROP TABLE IF EXISTS public.{old_t}"))
                    except Exception as e:
                        degraded.append("旧表改名数据搬运")
                        logger.warning("[数据库] rag_* 旧表改名迁移失败 错误=%s", e)

                    # 旧表和 seed 均没有配置行时，以 v1.6 已验证配置自愈。
                    # 必须放在旧表搬运之后，避免抢先插入导致历史行被跳过。
                    try:
                        if await _ensure_default_qa_config(conn):
                            logger.info("[数据库] 已恢复问答编排默认配置")
                        if await _backfill_preset_stages(conn):
                            logger.info("[数据库] 已补齐问答预设的意图/规划节")
                    except Exception as e:  # noqa: BLE001 - 单个自愈段失败不得阻断启动
                        degraded.append("问答默认配置恢复")
                        logger.warning("[数据库] 恢复问答编排默认配置失败 错误=%s", e)

                # 兜底清理历史版本戳表（快路径机制已退役）
                if is_pg:
                    try:
                        await conn.execute(text("DROP TABLE IF EXISTS public.db_schema_version"))
                    except Exception as e:
                        logger.warning("[数据库] 清理 db_schema_version 失败 错误=%s", e)

            finally:
                # 事务级咨询锁随事务结束自动释放，无需显式 unlock（unlock 需在
                # 持锁连接上执行，连接归还池后残留锁再也无法从外部解锁）。
                pass
    except _MigrationLockBusy:
        # 迁移锁被其他实例持有：属预期并发启动场景，由 init_db 的退避重试处理，不算失败
        raise
    except Exception as e:
        logger.error("[数据库] 初始化失败 错误=%s", e)
        raise


# ========== 同步数据库支持 ==========
# 用于调用同步服务（如 EmbeddingDocumentService、ChunkDocumentService 等）
# 这些服务使用同步 SQLAlchemy，因此需要同步 Session

_sync_engine = None
_SyncSessionLocal = None


def run_with_isolated_engine(fn):
    """在工作线程的独立事件循环 + NullPool 临时引擎上执行 fn(session_factory)。

    供「同步上下文（线程池任务 / 路由 to_thread）复用异步查询链」的场景使用。
    绝不能在该场景直接用全局 AsyncSessionLocal + asyncio.run：asyncpg 连接
    绑定创建它的事件循环，临时循环上建的连接回到全局池后，主循环 checkout
    即 "Future attached to a different loop"（毒化连接 + 随机 500，
    历史 254 例）。NullPool 用后即焚，跨循环零残留。

    fn 收到绑定临时引擎的 session_factory，返回协程；本函数阻塞至完成
    （工作线程内调用；主循环线程直接调用会因 asyncio.run 嵌套循环报错，
    异步上下文请直接 await 全局 AsyncSessionLocal）。
    """
    from sqlalchemy.pool import NullPool
    from sqlmodel.ext.asyncio.session import AsyncSession as _SqlModelAsyncSession

    _engine = create_async_engine(
        DATABASE_URL,
        poolclass=NullPool,
        connect_args={
            "server_settings": {"application_name": pg_application_name("iso")},
        },
    )
    _factory = async_sessionmaker(
        _engine, class_=_SqlModelAsyncSession, expire_on_commit=False
    )

    async def _run():
        try:
            return await fn(_factory)
        finally:
            await _engine.dispose()

    return asyncio.run(_run())


def get_sync_db() -> Session:
    """
    获取同步数据库会话（用于调用同步服务）

    将异步数据库 URL 转换为同步 URL，并创建同步引擎和会话。
    适用于需要在 asyncio.to_thread() 中执行的同步 service。

    Returns:
        Session: 同步数据库会话

    Usage:
        sync_db = get_sync_db()
        try:
            result = await asyncio.to_thread(service.do_work, db=sync_db)
        finally:
            sync_db.close()
    """
    global _sync_engine, _SyncSessionLocal

    if _sync_engine is None:
        # 将异步数据库 URL 转换为同步 URL
        sync_db_url = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql+psycopg2://")
        _sync_engine = create_engine(
            sync_db_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            pool_recycle=3600,
            connect_args={"application_name": pg_application_name("sync")},
        )
        _SyncSessionLocal = sessionmaker(bind=_sync_engine, autocommit=False, autoflush=False)

    return _SyncSessionLocal()


async def check_db_connection(retry: int = 1, timeout: float = 5.0) -> bool:
    from sqlalchemy import text

    for attempt in range(retry + 1):
        try:
            async def _check():
                async with engine.begin() as conn:
                    await conn.execute(text("SELECT 1"))

            await asyncio.wait_for(_check(), timeout=timeout)
            return True

        except asyncio.TimeoutError:
            if attempt < retry:
                logger.warning("[数据库连接检查] 已超时 超时秒=%s 即将重试", timeout)
                await asyncio.sleep(0.5)
            else:
                logger.error("[数据库连接检查] 最终超时 超时秒=%s", timeout)
                return False

        except asyncio.CancelledError:
            logger.debug("[数据库连接检查] 已取消")
            return False

        except Exception as e:
            if attempt < retry:
                logger.warning("[数据库连接检查] 失败后重试 错误=%s", e)
                await asyncio.sleep(0.5)
            else:
                logger.error("[数据库连接检查] 最终失败 错误=%s", e)
                return False

    return False

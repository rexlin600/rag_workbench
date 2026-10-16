"""
数据库连接和会话管理模块
使用 SQLModel 和 asyncpg 管理 PostgreSQL 数据库连接
"""

import asyncio
import json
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
# 锁忙重试中前 N 次记 INFO（并发冷启动的短暂等待是预期场景），持续拿不到才升级 WARN
_MIGRATION_INFO_ATTEMPTS = 2

# 启动迁移全部为幂等语句（IF NOT EXISTS / ON CONFLICT / 条件回填），每次启动全量执行，
# 无版本戳表。

# 启动增量迁移涉及的表：init_db 每次启动先做列存在性预检，
# 列已存在（绝大多数重启）时完全跳过对应 ALTER，避免 ACCESS EXCLUSIVE 锁排队
_MIGRATION_TABLES = (
    "eval_runs", "eval_run_items", "kb_pipeline_artifacts",
    "graph_schema_type", "sync_model_catalog",
    "knowledge_bases", "knowledge_base_collections", "ai_file_storages",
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


async def _drop_not_null_if_needed(conn, guard, table: str, column: str, ddl: str) -> None:
    """列已可空时跳过 DROP NOT NULL。"""
    if (table.lower(), column.lower()) not in guard[1]:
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
        if (table_name.lower(), "id") not in guard[0]:
            await conn.execute(text(
                f"ALTER TABLE {qualified_table} ADD COLUMN id bigint "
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
                     WHERE model_key = 'Alibaba/qwen3.8-flash'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS fast_llm_id,
                    (SELECT id FROM public.ai_llm_configs
                     WHERE model_key = 'Alibaba/qwen3.8-max'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS optimize_llm_id,
                    (SELECT id FROM public.ai_prompt_templates
                     WHERE template_code = 'rag_query_advanced_v1'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS answer_prompt_id,
                    (SELECT id FROM public.ai_prompt_templates
                     WHERE template_code = 'intent_routing_json_v2'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS intent_prompt_id,
                    (SELECT id FROM public.ai_prompt_templates
                     WHERE template_code = 'retrieval_plan_json_v2'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS rewrite_prompt_id,
                    (SELECT id FROM public.ai_prompt_templates
                     WHERE template_code = 'prompt_optimize_contract_v2'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS optimize_prompt_id,
                    (SELECT id FROM public.ai_prompt_templates
                     WHERE template_code = 'ragas_context_precision_v1'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS eval_prompt_id,
                    (SELECT id FROM public.ai_prompt_templates
                     WHERE template_code = 'graph_extract_v1'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS graph_prompt_id,
                    (SELECT id FROM public.ai_rerank_configs
                     WHERE model_key = 'Alibaba/qwen3-rerank'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS rerank_id,
                    (SELECT id FROM public.ai_embedding_configs
                     WHERE model_key = 'Alibaba/text-embedding-v4'
                       AND is_enabled = true AND deleted_flag = false LIMIT 1) AS embedding_id
            """)
        )
    ).mappings().one()
    missing = [name for name, value in refs.items() if value is None]
    if missing:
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
        "prompt_optimize": {
            "llm_config_id": refs["optimize_llm_id"],
            "llm_parameters": {
                "extra_headers": None,
                "provider_extra": {},
                "default_parameters": {},
            },
            "prompt_template_id": refs["optimize_prompt_id"],
        },
        "eval": {
            "llm_config_id": fast_id,
            "llm_parameters": {
                "extra_headers": None,
                "provider_extra": {
                    "enable_thinking": True,
                    "thinking_budget": 8192,
                    "incremental_output": True,
                },
                "default_parameters": {
                    "top_p": 0.8,
                    "max_tokens": 128000,
                    "temperature": 0,
                },
            },
            "prompt_template_id": refs["eval_prompt_id"],
        },
        "graph_extract": {
            "llm_config_id": fast_id,
            "llm_parameters": {
                "extra_headers": None,
                "provider_extra": {
                    "enable_thinking": False,
                    "thinking_budget": 4096,
                    "incremental_output": True,
                },
                "default_parameters": {
                    "top_p": 0.8,
                    "max_tokens": 128000,
                    "temperature": 0,
                },
            },
            "prompt_template_id": refs["graph_prompt_id"],
        },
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


async def _backfill_agent_preset_stages(conn) -> None:
    """把历史预设升级为完整 RAG Agent 预设。

    意图/规划仅在新列为空时从旧全局配置回填；检索数量同时收敛到
    Agent 预设的最低质量基线（初召回 >= 20，最终上下文 >= 10）。
    """
    from sqlalchemy import text

    await conn.execute(text("""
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
            SELECT fast_llm_config, retrieval_config, rewrite_scene
            FROM public.qa_configs
            WHERE is_active = true AND deleted_flag = false
            ORDER BY updated_at DESC
            LIMIT 1
        ) AS config
        WHERE preset.deleted_flag = false
    """))
    await conn.execute(text("""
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
    """))


async def _backfill_logical_knowledge_bases(conn) -> None:
    """从既有 Collection 元数据幂等建立逻辑知识库及主 Collection 绑定。

    ``*_graphrag`` 是图谱流程派生的索引集合，不能作为独立知识库展示或参与
    问答选择，因此明确排除。以映射表的 collection_metadata_id 唯一约束作为
    幂等守卫，保留已人工建立的未来绑定。
    """
    from sqlalchemy import text

    await conn.execute(text("""
        WITH missing_collections AS (
            SELECT cm.id, cm.provider, cm.vector_db_name, cm.collection_name
            FROM public.kb_collection_metadata AS cm
            LEFT JOIN public.knowledge_base_collections AS binding
              ON binding.collection_metadata_id = cm.id
            WHERE cm.deleted_flag = false
              AND binding.id IS NULL
              AND lower(cm.collection_name) NOT LIKE '%\\_graphrag' ESCAPE '\\'
        ), created_knowledge_bases AS (
            INSERT INTO public.knowledge_bases
                (name, description, status, settings, deleted_flag)
            SELECT
                collection_name,
                '由既有向量 Collection 自动建立的逻辑知识库',
                'ready',
                jsonb_build_object(
                    'source', 'collection_metadata_backfill',
                    'provider', provider,
                    'vector_db_name', vector_db_name,
                    'collection_name', collection_name,
                    'collection_metadata_id', id
                ),
                false
            FROM missing_collections
            RETURNING id, (settings->>'collection_metadata_id')::bigint AS collection_metadata_id
        )
        INSERT INTO public.knowledge_base_collections
            (knowledge_base_id, collection_metadata_id, role, is_primary, deleted_flag)
        SELECT id, collection_metadata_id, 'primary', true, false
        FROM created_knowledge_bases
        ON CONFLICT (collection_metadata_id) DO NOTHING
    """))


async def init_db() -> None:
    """建表 + 幂等迁移 + 默认数据种子（全量幂等，无版本戳）。

    PostgreSQL 下三重自愈：
    1. 咨询锁（pg_try_advisory_lock）串行化并发启动的迁移初始化；
    2. 事务级 lock_timeout=3s：拿不到表锁快速失败，绝不在锁队列里无限排队；
    3. 列存在性预检：无新迁移的常规启动零 ALTER。
    所有迁移语句幂等，拿不到锁时按 backoff 重试即可收敛，
    多次失败后抛错由调用方记录并继续启动。
    """
    is_pg = engine.dialect.name == "postgresql"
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
                        ("studio_pipeline_jobs", "kb_job_queue"),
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
                # 逻辑知识库从既有 Collection 元数据反向补全。仅 PG 执行：该段使用
                # jsonb CTE；sqlite 测试库由 SQLModel 建表即可，无须历史回填。
                if is_pg:
                    try:
                        await _backfill_logical_knowledge_bases(conn)
                    except Exception as e:
                        degraded.append("逻辑知识库回填")
                        logger.warning("[数据库] 回填逻辑知识库失败 错误=%s", e)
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
                try:
                    await _ensure_column(conn, column_guard, "public.kb_pipeline_artifacts", "status",
                                         "ALTER TABLE public.kb_pipeline_artifacts "
                                         "ADD COLUMN IF NOT EXISTS status varchar(16) NOT NULL DEFAULT 'completed'")
                    await _ensure_column(conn, column_guard, "public.kb_pipeline_artifacts", "job_id",
                                         "ALTER TABLE public.kb_pipeline_artifacts "
                                         "ADD COLUMN IF NOT EXISTS job_id varchar(36)")
                    await _ensure_column(conn, column_guard, "public.kb_pipeline_artifacts", "error_message",
                                         "ALTER TABLE public.kb_pipeline_artifacts "
                                         "ADD COLUMN IF NOT EXISTS error_message text")
                    await _drop_not_null_if_needed(conn, column_guard, "public.kb_pipeline_artifacts", "doc_id",
                                                   "ALTER TABLE public.kb_pipeline_artifacts ALTER COLUMN doc_id DROP NOT NULL")
                    await _drop_not_null_if_needed(conn, column_guard, "public.kb_pipeline_artifacts", "file_path",
                                                   "ALTER TABLE public.kb_pipeline_artifacts ALTER COLUMN file_path DROP NOT NULL")
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS idx_kb_pipeline_artifacts_status "
                        "ON public.kb_pipeline_artifacts (status)"
                    ))
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS idx_kb_pipeline_artifacts_job_id "
                        "ON public.kb_pipeline_artifacts (job_id)"
                    ))
                    # KB 归属列：知识库文档/分块精确计数的数据源（无归属的历史行为空，
                    # 启动时按历史 store 任务回填，见 artifact_registry_service）
                    await _ensure_column(conn, column_guard, "public.kb_pipeline_artifacts", "kb_id",
                                         "ALTER TABLE public.kb_pipeline_artifacts "
                                         "ADD COLUMN IF NOT EXISTS kb_id bigint")
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS idx_kb_pipeline_artifacts_kb_id "
                        "ON public.kb_pipeline_artifacts (kb_id)"
                    ))
                except Exception as e:
                    degraded.append("产物登记表增量列")
                    logger.warning("[数据库] 补齐产物登记表增量列失败 错误=%s", e)

                # 补齐评测 prompt 模板快照列与默认数据种子
                try:
                    await _ensure_column(conn, column_guard, "public.eval_runs", "judge_prompt_template_id",
                                         "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS judge_prompt_template_id integer")
                except Exception as e:
                    degraded.append("评测提示词模板列")
                    logger.warning("[数据库] 补齐 eval_runs.judge_prompt_template_id 列失败 错误=%s", e)

                # 目录快照嵌入模型维度列表列（多维度）：create_all 不给已有表加列
                try:
                    await _ensure_column(conn, column_guard, "public.sync_model_catalog", "output_vector_sizes",
                                         "ALTER TABLE public.sync_model_catalog "
                                         "ADD COLUMN IF NOT EXISTS output_vector_sizes jsonb")
                except Exception as e:
                    degraded.append("目录维度列表列")
                    logger.warning("[数据库] 补齐 sync_model_catalog.output_vector_sizes 失败 错误=%s", e)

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
                # 资源绑定改造 Phase 2：知识库资源路由绑定列
                try:
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "ingest_runtime_version_id",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS ingest_runtime_version_id bigint")
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "graph_runtime_version_id",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS graph_runtime_version_id bigint")
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "graph_namespace",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS graph_namespace varchar(128)")
                    await _ensure_column(conn, column_guard, "public.knowledge_bases", "runtime_fingerprint",
                                         "ALTER TABLE public.knowledge_bases ADD COLUMN IF NOT EXISTS runtime_fingerprint varchar(256)")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "vector_store_id",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS vector_store_id bigint")
                except Exception as e:
                    degraded.append("知识库绑定列")
                    logger.warning("[数据库] 补齐知识库绑定列失败 错误=%s", e)
                # 知识库直配模式（Weknora · 方案 §5/§6）：存量表补列 + 约束 + 部分唯一索引。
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
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "index_revision_id",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS index_revision_id bigint")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "physical_collection_name",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS physical_collection_name varchar(255)")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "partition_key",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS partition_key varchar(255)")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "shard_no",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS shard_no integer")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "dimension",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS dimension integer NOT NULL DEFAULT 0")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "distance_metric",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS distance_metric varchar(16) NOT NULL DEFAULT 'COSINE'")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "schema_snapshot",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS schema_snapshot json NOT NULL DEFAULT '{}'::json")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "schema_fingerprint",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS schema_fingerprint char(64) NOT NULL DEFAULT ''")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "state",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS state varchar(16) NOT NULL DEFAULT 'provisioning'")
                    await _ensure_column(conn, column_guard, "public.knowledge_base_collections", "deleted_at",
                                         "ALTER TABLE public.knowledge_base_collections ADD COLUMN IF NOT EXISTS deleted_at timestamp")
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
                    # 物理 Collection 名在实例内唯一（过渡期旧列 vector_store_id 即实例 ID）
                    await conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_vector_collection_name"
                        " ON public.knowledge_base_collections (vector_store_id, physical_collection_name)"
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
                    await conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ux_document_object_one_primary_per_role"
                        " ON public.document_storage_objects (document_version_id, object_role)"
                        " WHERE is_primary AND state = 'available'"
                    ))
                    # 外键（幂等守卫：已存在则跳过）
                    await _ensure_pg_constraint(
                        conn, "public.knowledge_bases", "fk_kb_storage_instance",
                        "ALTER TABLE public.knowledge_bases ADD CONSTRAINT fk_kb_storage_instance"
                        " FOREIGN KEY (storage_instance_id) REFERENCES public.ai_file_storages(id)",
                    )
                    await _ensure_pg_constraint(
                        conn, "public.knowledge_base_collections", "fk_kbc_index_revision",
                        "ALTER TABLE public.knowledge_base_collections ADD CONSTRAINT fk_kbc_index_revision"
                        " FOREIGN KEY (index_revision_id) REFERENCES public.knowledge_index_revisions(id) ON DELETE CASCADE",
                    )
                except Exception as e:
                    degraded.append("知识库直配列/约束")
                    logger.warning("[数据库] 补齐知识库直配模式列与约束失败 错误=%s", e)
                # 直配回填（方案 §8 步骤 2/3）：存量 KB 以既有 Collection 建修订 r1
                # 并激活——检索链路自此走 active 修订；无 Collection 的 KB 不造数据
                # （保持无修订，人工处理清单），绝不猜默认值。
                try:
                    await conn.execute(text("SAVEPOINT kb_backfill"))
                    await conn.execute(text("""
                        INSERT INTO public.knowledge_index_revisions (
                            knowledge_base_id, revision, state, config_revision,
                            model_bindings_snapshot, processing_config_snapshot,
                            index_config_snapshot, media_config_snapshot,
                            compatibility_fingerprint, coverage, validation_result, activated_at
                        )
                        SELECT kb.id, 1, 'active', COALESCE(kb.config_revision, 1),
                               '{}'::json, '{}'::json, '{}'::json, '{}'::json,
                               md5('backfill:' || kb.id::text),
                               '{"source": "backfill"}'::json,
                               '{"source": "backfill"}'::json, now()
                        FROM public.knowledge_bases kb
                        WHERE kb.deleted_flag = false
                          AND kb.active_index_revision_id IS NULL
                          AND NOT EXISTS (
                              SELECT 1 FROM public.knowledge_index_revisions r
                              WHERE r.knowledge_base_id = kb.id
                          )
                          AND EXISTS (
                              SELECT 1 FROM public.knowledge_base_collections c
                              WHERE c.knowledge_base_id = kb.id
                                AND c.deleted_flag = false
                                AND c.vector_store_id IS NOT NULL
                          )
                    """))
                    # Collection 行挂到修订 r1，并从旧 metadata 回填维度/度量
                    # （UPDATE..FROM 的 JOIN 不允许引用目标表，元数据经子查询取）
                    await conn.execute(text("""
                        UPDATE public.knowledge_base_collections c
                        SET index_revision_id = r.id,
                            physical_collection_name = COALESCE(
                                c.physical_collection_name,
                                (SELECT m.collection_name FROM public.kb_collection_metadata m
                                 WHERE m.id = c.collection_metadata_id)),
                            dimension = CASE WHEN c.dimension > 0 THEN c.dimension
                                             ELSE COALESCE((SELECT m.dimension
                                                    FROM public.kb_collection_metadata m
                                                    WHERE m.id = c.collection_metadata_id), 0) END,
                            schema_fingerprint = CASE WHEN c.schema_fingerprint = '' THEN md5('backfill')
                                                       ELSE c.schema_fingerprint END,
                            state = 'ready'
                        FROM public.knowledge_index_revisions r
                        WHERE r.knowledge_base_id = c.knowledge_base_id
                          AND r.revision = 1
                          AND c.index_revision_id IS NULL
                          AND c.deleted_flag = false
                    """))
                    # KB 指针与索引配置行（结构变更检测依据）
                    await conn.execute(text("""
                        UPDATE public.knowledge_bases kb
                        SET active_index_revision_id = r.id,
                            status = CASE WHEN kb.status = 'draft' THEN 'ready' ELSE kb.status END
                        FROM public.knowledge_index_revisions r
                        WHERE r.knowledge_base_id = kb.id
                          AND r.state = 'active'
                          AND kb.active_index_revision_id IS NULL
                          AND kb.deleted_flag = false
                    """))
                    await conn.execute(text("""
                        INSERT INTO public.knowledge_base_index_configs (
                            knowledge_base_id, vector_database_id, distance_metric,
                            config_revision
                        )
                        SELECT kb.id, c.vector_store_id, c.distance_metric,
                               COALESCE(kb.config_revision, 1)
                        FROM public.knowledge_bases kb
                        JOIN public.knowledge_base_collections c
                          ON c.knowledge_base_id = kb.id AND c.deleted_flag = false
                         AND c.role = 'primary' AND c.index_revision_id IS NOT NULL
                        WHERE NOT EXISTS (
                            SELECT 1 FROM public.knowledge_base_index_configs ic
                            WHERE ic.knowledge_base_id = kb.id
                        )
                        GROUP BY kb.id, kb.config_revision, c.vector_store_id, c.distance_metric
                    """))
                    await conn.execute(text("RELEASE SAVEPOINT kb_backfill"))
                except Exception as e:
                    try:
                        await conn.execute(text("ROLLBACK TO SAVEPOINT kb_backfill"))
                    except Exception:  # noqa: BLE001 - 保存点不可用时仅记录
                        pass
                    degraded.append("直配回填")
                    logger.warning("[数据库] 存量知识库直配回填失败 错误=%s", e)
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
                # 死表清理：knowledge_processing_presets（处理预设——三份设计文档均
                # 不认领：报告"取消"、V2 未列入 13 表、最终设计方案六表直配无此表；
                # 服务层零消费，仅 FK 列悬空引用）与 gw_usage_ledger（计量桩表，
                # 自迭代0 建表后从未接入任何读写）。先删 FK 列再 DROP 表。
                try:
                    await conn.execute(text("SAVEPOINT drop_dead_tables"))
                    await conn.execute(text(
                        "ALTER TABLE public.knowledge_base_processing_configs"
                        " DROP COLUMN IF EXISTS preset_id,"
                        " DROP COLUMN IF EXISTS preset_version"
                    ))
                    await conn.execute(text(
                        "DROP TABLE IF EXISTS public.knowledge_processing_presets CASCADE"
                    ))
                    await conn.execute(text(
                        "DROP TABLE IF EXISTS public.gw_usage_ledger CASCADE"
                    ))
                    await conn.execute(text("RELEASE SAVEPOINT drop_dead_tables"))
                except Exception as e:
                    try:
                        await conn.execute(text("ROLLBACK TO SAVEPOINT drop_dead_tables"))
                    except Exception:  # noqa: BLE001
                        pass
                    degraded.append("死表清理")
                    logger.warning("[数据库] 死表清理失败 错误=%s", e)
                # 产物域回填（方案 §8 步骤 4）：kb_pipeline_artifacts 按 (kb_id, doc_id)
                # 可靠归属的行 → knowledge_documents/versions/index_states；无 kb_id
                # 归属的行不伪造文档（审计口径见交付报告）。
                # 旧链窗口界（2026-10-15 20:00，库本地时）：kb_id 归属列只有 D-2c 起的
                # 新链 DAG 上下文会写，新链产物已经由 attempts/stage_runs/
                # document_processing_artifacts 关联，不得按临时 doc_id 壳成 backfill
                # 文档；界内为旧 studio 链产物窗口。
                try:
                    await conn.execute(text("SAVEPOINT artifact_backfill"))
                    await conn.execute(text("""
                        INSERT INTO public.knowledge_documents (
                            knowledge_base_id, title, source_type, external_id,
                            lifecycle_state, custom_metadata, deleted_flag
                        )
                        SELECT a.kb_id,
                               COALESCE(MAX(a.doc_name), a.doc_id),
                               'backfill',
                               a.doc_id,
                               'active',
                               json_build_object('backfill', true, 'source', 'kb_pipeline_artifacts'),
                               false
                        FROM public.kb_pipeline_artifacts a
                        JOIN public.knowledge_bases kb ON kb.id = a.kb_id AND kb.deleted_flag = false
                        WHERE a.kb_id IS NOT NULL AND a.doc_id IS NOT NULL
                          AND a.created_at < TIMESTAMP '2026-10-15 20:00:00'
                          AND NOT EXISTS (
                              SELECT 1 FROM public.knowledge_documents d
                              WHERE d.knowledge_base_id = a.kb_id
                                AND d.source_type = 'backfill'
                                AND d.external_id = a.doc_id
                          )
                        GROUP BY a.kb_id, a.doc_id
                    """))
                    await conn.execute(text("""
                        INSERT INTO public.document_versions (
                            document_id, version_no, content_hash, mime_type, bytes
                        )
                        SELECT d.id, 1,
                               md5('backfill:' || d.external_id),
                               'application/octet-stream', 0
                        FROM public.knowledge_documents d
                        WHERE d.source_type = 'backfill'
                          AND NOT EXISTS (
                              SELECT 1 FROM public.document_versions v WHERE v.document_id = d.id
                          )
                    """))
                    await conn.execute(text("""
                        UPDATE public.knowledge_documents d
                        SET current_version_id = v.id
                        FROM public.document_versions v
                        WHERE v.document_id = d.id AND d.source_type = 'backfill'
                          AND d.current_version_id IS NULL
                    """))
                    await conn.execute(text("""
                        INSERT INTO public.document_index_states (
                            document_version_id, index_revision_id, query_state,
                            chunk_count, vector_count, graph_state
                        )
                        SELECT v.id, r.id,
                               CASE WHEN EXISTS (
                                   SELECT 1 FROM public.kb_pipeline_artifacts e
                                   WHERE e.kb_id = d.knowledge_base_id
                                     AND e.doc_id = d.external_id AND e.stage = 'embed'
                               ) THEN 'queryable' ELSE 'pending' END,
                               COALESCE((SELECT c.item_count FROM public.kb_pipeline_artifacts c
                                         WHERE c.kb_id = d.knowledge_base_id
                                           AND c.doc_id = d.external_id AND c.stage = 'chunk'
                                         ORDER BY c.id DESC LIMIT 1), 0),
                               COALESCE((SELECT COUNT(*) FROM public.kb_pipeline_artifacts e2
                                         WHERE e2.kb_id = d.knowledge_base_id
                                           AND e2.doc_id = d.external_id AND e2.stage = 'embed'), 0),
                               'not_requested'
                        FROM public.knowledge_documents d
                        JOIN public.document_versions v ON v.document_id = d.id
                        JOIN public.knowledge_index_revisions r
                          ON r.knowledge_base_id = d.knowledge_base_id AND r.state = 'active'
                        WHERE d.source_type = 'backfill'
                          AND NOT EXISTS (
                              SELECT 1 FROM public.document_index_states s
                              WHERE s.document_version_id = v.id AND s.index_revision_id = r.id
                          )
                    """))
                    await conn.execute(text("RELEASE SAVEPOINT artifact_backfill"))
                except Exception as e:
                    try:
                        await conn.execute(text("ROLLBACK TO SAVEPOINT artifact_backfill"))
                    except Exception:  # noqa: BLE001
                        pass
                    degraded.append("产物域回填")
                    logger.warning("[数据库] 产物域回填失败 错误=%s", e)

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
                                system_prompt, user_prompt_template, variables, description, is_enabled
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
                                true
                            ) RETURNING id
                        """))
                        ins_row = ins_res.fetchone()
                        eval_tpl_id = ins_row[0] if ins_row else None

                    if eval_tpl_id:
                        await conn.execute(text(f"""
                            UPDATE public.qa_configs
                            SET fast_llm_config = jsonb_set(
                                fast_llm_config,
                                '{{eval,prompt_template_id}}',
                                to_jsonb({eval_tpl_id}::int),
                                true
                            )
                            WHERE is_active = true
                              AND deleted_flag = false
                              AND fast_llm_config->'eval' IS NOT NULL
                              AND (fast_llm_config->'eval'->>'prompt_template_id' IS NULL);
                        """))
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
                                    system_prompt, user_prompt_template, variables, description, is_enabled
                                ) VALUES (
                                    'graph_extract_v1', '图谱抽取（实体与关系）', 19, 1, 'v1.0',
                                    :system_prompt, :user_prompt, CAST(:variables AS jsonb),
                                    '图谱构建窗口抽取提示词：按类型词表（含说明/示例）抽取实体与关系，输出严格 JSON',
                                    true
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

                    if graph_tpl_id:
                        # 场景缺省回退到评测/意图 LLM；提示词绑定到 19-图谱抽取模板
                        await conn.execute(text(
                            "UPDATE public.qa_configs "
                            "SET fast_llm_config = jsonb_set("
                            "fast_llm_config, '{graph_extract}', '{}'::jsonb, true) "
                            "WHERE is_active = true AND deleted_flag = false "
                            "AND fast_llm_config->'graph_extract' IS NULL"
                        ))
                        await conn.execute(text(
                            "UPDATE public.qa_configs "
                            "SET fast_llm_config = jsonb_set("
                            "fast_llm_config, '{graph_extract,llm_config_id}', to_jsonb(COALESCE("
                            "(fast_llm_config->'graph_extract'->>'llm_config_id')::int, "
                            "(fast_llm_config->'eval'->>'llm_config_id')::int, "
                            "(fast_llm_config->'intent'->>'llm_config_id')::int)), true) "
                            "WHERE is_active = true AND deleted_flag = false "
                            "AND fast_llm_config->'graph_extract'->>'llm_config_id' IS NULL "
                            "AND (fast_llm_config->'eval'->>'llm_config_id' IS NOT NULL "
                            "OR fast_llm_config->'intent'->>'llm_config_id' IS NOT NULL)"
                        ))
                        await conn.execute(text(
                            "UPDATE public.qa_configs "
                            "SET fast_llm_config = jsonb_set("
                            "fast_llm_config, '{graph_extract,prompt_template_id}', "
                            "to_jsonb(CAST(:tpl_id AS int)), true) "
                            "WHERE is_active = true AND deleted_flag = false "
                            "AND fast_llm_config->'graph_extract'->>'prompt_template_id' IS NULL"
                        ), {"tpl_id": graph_tpl_id})
                except Exception as e:
                    degraded.append("图谱种子")
                    logger.warning("[数据库] 初始化图谱抽取提示词种子或补齐绑定失败 错误=%s", e)

                # 系统 RAG Agent 预设种子（表 qa_presets）。
                # 预设口径：不钦定具体知识库，只带 kb_filter 能力约束——
                # 初始无知识库时种子依然成立，建库后自动适配。
                # 注意：JSON 字面量含 ":10" 会被 text() 误判绑定参数，用 exec_driver_sql 直通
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
                    await conn.exec_driver_sql("""
                        INSERT INTO public.qa_presets
                            (name, description, enabled, is_current, is_system,
                             kb_filter, retrieval_config, context_config, deleted_flag, schema_version)
                        SELECT * FROM (VALUES
                            ('通用问答', '日常知识问答默认模版：hybrid 混合检索，精度与召回均衡；要求知识库已启用混合索引', true, true, true,
                             '{"all_of":["hybrid"]}'::jsonb,
                             '{"retrieve_n":30,"top_k":20,"similarity_threshold":0.3,"retrieval_mode":"hybrid","enable_rerank":true,"rerank_top_n":30}'::jsonb,
                             '{"enable_parent_context":true,"inject_parent_content":true,"parent_inject_mode":"window","parent_window_tokens":600,"parent_max_tokens":8000}'::jsonb,
                             false, 2),
                            ('幻觉敏感', '对抗性与桥接类问题推荐：mix 全路径检索，图证据抗幻觉（新闻/事实类语料定论）；要求知识库已构建图谱', true, false, true,
                             '{"all_of":["graph"]}'::jsonb,
                             '{"retrieve_n":30,"top_k":20,"similarity_threshold":0.3,"retrieval_mode":"mix","enable_rerank":true,"rerank_top_n":30}'::jsonb,
                             '{"enable_parent_context":true,"inject_parent_content":true,"parent_inject_mode":"window","parent_window_tokens":600,"parent_max_tokens":8000}'::jsonb,
                             false, 2),
                            ('快速问答', '低延迟优先：vector 稠密直检，关闭重排；任意知识库可用', true, false, true,
                             NULL,
                             '{"retrieve_n":30,"top_k":20,"similarity_threshold":0.3,"retrieval_mode":"vector","enable_rerank":false}'::jsonb,
                             '{"enable_parent_context":false,"inject_parent_content":true,"parent_inject_mode":"window","parent_window_tokens":600,"parent_max_tokens":8000}'::jsonb,
                             false, 2)
                        ) AS seed(name, description, enabled, is_current, is_system,
                                  kb_filter, retrieval_config, context_config, deleted_flag, schema_version)
                        WHERE NOT EXISTS (
                            SELECT 1 FROM public.qa_presets WHERE is_system = true
                        )
                    """)
                    # 恰好一个当前模版：无任何 is_current 时回退到「通用问答」系统模版
                    await conn.execute(text("""
                        UPDATE public.qa_presets SET is_current = true
                        WHERE is_system = true AND name = '通用问答'
                          AND NOT EXISTS (SELECT 1 FROM public.qa_presets WHERE is_current = true)
                    """))
                    # R5 召回默认值收敛（一次性，schema_version 守卫避免覆盖用户后续调整）：
                    # 系统预设统一 TopN 20 · 阈值 0.3 · 候选 TopK 30；开重排的行补 rerank_top_n=30
                    # 满足 top_k ≤ rerank_top_n ≤ retrieve_n。JSON 字面量含冒号，须走 exec_driver_sql。
                    await conn.exec_driver_sql("""
                        UPDATE public.qa_presets
                        SET retrieval_config = CASE
                                WHEN COALESCE((retrieval_config->>'enable_rerank')::boolean, false)
                                THEN jsonb_set(
                                    retrieval_config || '{"top_k":20,"retrieve_n":30,"similarity_threshold":0.3}'::jsonb,
                                    '{rerank_top_n}', '30'::jsonb, true)
                                ELSE retrieval_config || '{"top_k":20,"retrieve_n":30,"similarity_threshold":0.3}'::jsonb
                            END,
                            schema_version = 2
                        WHERE is_system = true AND schema_version < 2
                    """)
                    # 一次性列收敛：knowledge_bases（具体绑定，已废弃）→ kb_filter（能力约束）
                    await conn.execute(text(
                        "ALTER TABLE public.qa_presets DROP COLUMN IF EXISTS knowledge_bases"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE public.qa_presets ADD COLUMN IF NOT EXISTS kb_filter jsonb"
                    ))
                    # 存量系统预设按名回填能力约束（种子 NOT EXISTS 只管首次；此处幂等按 NULL 判定）
                    await conn.execute(text("""
                        UPDATE public.qa_presets SET kb_filter = '{"all_of":["hybrid"]}'::jsonb
                        WHERE is_system = true AND name = '通用问答' AND kb_filter IS NULL
                    """))
                    await conn.execute(text("""
                        UPDATE public.qa_presets SET kb_filter = '{"all_of":["graph"]}'::jsonb
                        WHERE is_system = true AND name = '幻觉敏感' AND kb_filter IS NULL
                    """))
                except Exception as e:
                    degraded.append("系统问答模版种子")
                    logger.warning("[数据库] 初始化系统问答模版种子失败 错误=%s", e)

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
                        conn, column_guard, "public.sync_provider_profile", "capabilities",
                        "ALTER TABLE public.sync_provider_profile "
                        "ADD COLUMN IF NOT EXISTS capabilities jsonb",
                    )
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

                # v3（模型维度收敛）：目录/厂商表改名 sync_*（新表由 create_all 建立），
                # 旧表数据迁移后删除；sync_log / alerts 两表废弃，直接删。
                # create_all 在 sqlite（测试）不会建出旧表，改名迁移仅对 PG 有意义。
                if is_pg:
                    try:
                        for old_t, new_t in (
                            ("cfg_model_catalog", "sync_model_catalog"),
                            ("cfg_provider_profile", "sync_provider_profile"),
                        ):
                            # 列差异（v3 精简掉的字段/后续新增列）按名拷贝，忽略报错列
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
                            if not common:
                                continue
                            col_list = ", ".join(common)
                            await conn.execute(text(
                                f"INSERT INTO public.{new_t} ({col_list}) "
                                f"SELECT {col_list} FROM public.{old_t} "
                                f"WHERE NOT EXISTS (SELECT 1 FROM public.{new_t})"
                            ))
                            await conn.execute(text(f"DROP TABLE IF EXISTS public.{old_t}"))
                        await conn.execute(text("DROP TABLE IF EXISTS public.cfg_model_catalog_sync_log"))
                        await conn.execute(text("DROP TABLE IF EXISTS public.cfg_catalog_alerts"))
                    except Exception as e:
                        degraded.append("目录表改名 sync_*")
                        logger.warning("[数据库] 目录/厂商表改名迁移失败 错误=%s", e)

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
                        await _backfill_agent_preset_stages(conn)
                        logger.info("[数据库] 已补齐 RAG Agent 预设的意图/规划节")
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

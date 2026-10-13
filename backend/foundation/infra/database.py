"""
数据库连接和会话管理模块
使用 SQLModel 和 asyncpg 管理 PostgreSQL 数据库连接
"""

import asyncio
import json
from collections.abc import AsyncGenerator

from sqlalchemy import create_engine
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
# 无版本戳表；历史改名数据搬运段自带「新表已有数据则跳过」守卫，重复执行无副作用。

# 启动增量迁移涉及的表：init_db 每次启动先做列存在性预检，
# 列已存在（绝大多数重启）时完全跳过对应 ALTER，避免 ACCESS EXCLUSIVE 锁排队
_MIGRATION_TABLES = (
    "eval_runs", "eval_run_items", "studio_pipeline_artifacts",
    "graph_schema_type",
)


async def _load_column_guard(conn):
    """读取迁移目标表的列元数据。

    返回 (existing, forced_not_null)：
    existing = {(schema.table, column)} 已存在列；forced_not_null = 仍为 NOT NULL 的列。
    """
    from sqlalchemy import text

    tables = ", ".join(f"'{t}'" for t in _MIGRATION_TABLES)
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
                got = (
                    await conn.execute(
                        text("SELECT pg_try_advisory_lock(:key)"), {"key": _PG_MIGRATION_LOCK_KEY}
                    )
                ).scalar()
                if not got:
                    raise _MigrationLockBusy("pg_advisory_lock 未获取（其他实例正在初始化）")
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
                    await _ensure_column(conn, column_guard, "public.studio_pipeline_artifacts", "status",
                                         "ALTER TABLE public.studio_pipeline_artifacts "
                                         "ADD COLUMN IF NOT EXISTS status varchar(16) NOT NULL DEFAULT 'completed'")
                    await _ensure_column(conn, column_guard, "public.studio_pipeline_artifacts", "job_id",
                                         "ALTER TABLE public.studio_pipeline_artifacts "
                                         "ADD COLUMN IF NOT EXISTS job_id varchar(36)")
                    await _ensure_column(conn, column_guard, "public.studio_pipeline_artifacts", "error_message",
                                         "ALTER TABLE public.studio_pipeline_artifacts "
                                         "ADD COLUMN IF NOT EXISTS error_message text")
                    await _drop_not_null_if_needed(conn, column_guard, "public.studio_pipeline_artifacts", "doc_id",
                                                   "ALTER TABLE public.studio_pipeline_artifacts ALTER COLUMN doc_id DROP NOT NULL")
                    await _drop_not_null_if_needed(conn, column_guard, "public.studio_pipeline_artifacts", "file_path",
                                                   "ALTER TABLE public.studio_pipeline_artifacts ALTER COLUMN file_path DROP NOT NULL")
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS idx_studio_pipeline_artifacts_status "
                        "ON public.studio_pipeline_artifacts (status)"
                    ))
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS idx_studio_pipeline_artifacts_job_id "
                        "ON public.studio_pipeline_artifacts (job_id)"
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

                try:
                    result = await conn.execute(text(
                        "SELECT id FROM public.cfg_prompt_template WHERE template_type = 20 AND deleted_flag = false LIMIT 1"
                    ))
                    row = result.fetchone()
                    eval_tpl_id = row[0] if row else None
                    if not eval_tpl_id:
                        ins_res = await conn.execute(text("""
                            INSERT INTO public.cfg_prompt_template (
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
                            UPDATE public.cfg_qa_config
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
                            "SELECT id FROM public.cfg_prompt_template "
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
                                INSERT INTO public.cfg_prompt_template (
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
                            "UPDATE public.cfg_qa_config "
                            "SET fast_llm_config = jsonb_set("
                            "fast_llm_config, '{graph_extract}', '{}'::jsonb, true) "
                            "WHERE is_active = true AND deleted_flag = false "
                            "AND fast_llm_config->'graph_extract' IS NULL"
                        ))
                        await conn.execute(text(
                            "UPDATE public.cfg_qa_config "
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
                            "UPDATE public.cfg_qa_config "
                            "SET fast_llm_config = jsonb_set("
                            "fast_llm_config, '{graph_extract,prompt_template_id}', "
                            "to_jsonb(CAST(:tpl_id AS int)), true) "
                            "WHERE is_active = true AND deleted_flag = false "
                            "AND fast_llm_config->'graph_extract'->>'prompt_template_id' IS NULL"
                        ), {"tpl_id": graph_tpl_id})
                except Exception as e:
                    degraded.append("图谱种子")
                    logger.warning("[数据库] 初始化图谱抽取提示词种子或补齐绑定失败 错误=%s", e)

                # 系统预置问答模版种子（cfg_qa_presets；is_system=1 不可编辑删除，幂等 NOT EXISTS）。
                # WeKnora agent_type_presets 口径：预设不钦定具体知识库，只带 kb_filter 能力约束——
                # 初始无知识库时种子依然成立，建库后自动适配。
                # 注意：JSON 字面量含 ":10" 会被 text() 误判绑定参数，用 exec_driver_sql 直通
                try:
                    await conn.exec_driver_sql("""
                        INSERT INTO public.cfg_qa_presets
                            (name, description, enabled, is_current, is_system,
                             kb_filter, retrieval_config, context_config, deleted_flag)
                        SELECT * FROM (VALUES
                            ('通用问答', '日常知识问答默认模版：hybrid 混合检索，精度与召回均衡；要求知识库已启用混合索引', true, true, true,
                             '{"all_of":["hybrid"]}'::jsonb,
                             '{"retrieve_n":10,"top_k":5,"similarity_threshold":0.5,"retrieval_mode":"hybrid","enable_rerank":true}'::jsonb,
                             '{"enable_parent_context":true,"inject_parent_content":true,"parent_inject_mode":"window","parent_window_tokens":600,"parent_max_tokens":8000}'::jsonb,
                             false),
                            ('幻觉敏感', '对抗性与桥接类问题推荐：mix 全路径检索，图证据抗幻觉（新闻/事实类语料定论）；要求知识库已构建图谱', true, false, true,
                             '{"all_of":["graph"]}'::jsonb,
                             '{"retrieve_n":12,"top_k":6,"similarity_threshold":0.4,"retrieval_mode":"mix","enable_rerank":true}'::jsonb,
                             '{"enable_parent_context":true,"inject_parent_content":true,"parent_inject_mode":"window","parent_window_tokens":600,"parent_max_tokens":8000}'::jsonb,
                             false),
                            ('快速问答', '低延迟优先：vector 稠密直检，关闭重排；任意知识库可用', true, false, true,
                             NULL,
                             '{"retrieve_n":8,"top_k":4,"similarity_threshold":0.5,"retrieval_mode":"vector","enable_rerank":false}'::jsonb,
                             '{"enable_parent_context":false,"inject_parent_content":true,"parent_inject_mode":"window","parent_window_tokens":600,"parent_max_tokens":8000}'::jsonb,
                             false)
                        ) AS seed(name, description, enabled, is_current, is_system,
                                  kb_filter, retrieval_config, context_config, deleted_flag)
                        WHERE NOT EXISTS (
                            SELECT 1 FROM public.cfg_qa_presets WHERE is_system = true
                        )
                    """)
                    # 恰好一个当前模版：无任何 is_current 时回退到「通用问答」系统模版
                    await conn.execute(text("""
                        UPDATE public.cfg_qa_presets SET is_current = true
                        WHERE is_system = true AND name = '通用问答'
                          AND NOT EXISTS (SELECT 1 FROM public.cfg_qa_presets WHERE is_current = true)
                    """))
                    # 一次性列收敛：knowledge_bases（具体绑定，已废弃）→ kb_filter（能力约束）
                    await conn.execute(text(
                        "ALTER TABLE public.cfg_qa_presets DROP COLUMN IF EXISTS knowledge_bases"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE public.cfg_qa_presets ADD COLUMN IF NOT EXISTS kb_filter jsonb"
                    ))
                    # 存量系统预设按名回填能力约束（种子 NOT EXISTS 只管首次；此处幂等按 NULL 判定）
                    await conn.execute(text("""
                        UPDATE public.cfg_qa_presets SET kb_filter = '{"all_of":["hybrid"]}'::jsonb
                        WHERE is_system = true AND name = '通用问答' AND kb_filter IS NULL
                    """))
                    await conn.execute(text("""
                        UPDATE public.cfg_qa_presets SET kb_filter = '{"all_of":["graph"]}'::jsonb
                        WHERE is_system = true AND name = '幻觉敏感' AND kb_filter IS NULL
                    """))
                except Exception as e:
                    degraded.append("系统问答模版种子")
                    logger.warning("[数据库] 初始化系统问答模版种子失败 错误=%s", e)

                # M2a/M2d（v2）：模型配置表凭据列——api_key_cipher / model_key / protocol / credential_id。
                # 新表（目录三表、凭据、厂商档案、图库连接、用量台账、会话/消息）由 create_all 建表。
                # 注意：先补齐全部列，再建索引（事务内先建索引会因列不存在而中断整段迁移）。
                try:
                    for table in ("cfg_llm_config", "cfg_embedding_config", "cfg_rerank_config"):
                        await _ensure_column(
                            conn, column_guard, f"public.{table}", "api_key_cipher",
                            f"ALTER TABLE public.{table} ADD COLUMN IF NOT EXISTS api_key_cipher text",
                        )
                        await _ensure_column(
                            conn, column_guard, f"public.{table}", "model_key",
                            f"ALTER TABLE public.{table} ADD COLUMN IF NOT EXISTS model_key varchar(256)",
                        )
                        await _ensure_column(
                            conn, column_guard, f"public.{table}", "credential_id",
                            f"ALTER TABLE public.{table} ADD COLUMN IF NOT EXISTS credential_id bigint",
                        )
                    await _ensure_column(
                        conn, column_guard, "public.cfg_llm_config", "protocol",
                        "ALTER TABLE public.cfg_llm_config ADD COLUMN IF NOT EXISTS protocol varchar(32)",
                    )
                    await _ensure_column(
                        conn, column_guard, "public.cfg_web_search_config", "credential_id",
                        "ALTER TABLE public.cfg_web_search_config ADD COLUMN IF NOT EXISTS credential_id bigint",
                    )
                    await _ensure_column(
                        conn, column_guard, "public.cfg_web_search_config", "api_key_cipher",
                        "ALTER TABLE public.cfg_web_search_config ADD COLUMN IF NOT EXISTS api_key_cipher text",
                    )
                    for table in ("cfg_llm_config", "cfg_embedding_config", "cfg_rerank_config",
                                  "cfg_web_search_config"):
                        await conn.execute(text(
                            f"CREATE INDEX IF NOT EXISTS ix_{table}_credential_id "
                            f"ON public.{table} (credential_id)"
                        ))
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_cfg_llm_config_model_key "
                        "ON public.cfg_llm_config (model_key)"
                    ))
                except Exception as e:
                    degraded.append("模型配置凭据列")
                    logger.warning("[数据库] 补齐模型配置凭据列失败 错误=%s", e)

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
                # - rag_qa_config_defaults → cfg_qa_config（预设配置归 cfg_ 域）
                # - rag_llm_cache → graph_llm_cache（图谱域归 graph_ 前缀）
                # 仅对 PG 有意义（create_all 在 sqlite 测试库不会建出旧表）。
                if is_pg:
                    try:
                        for old_t, new_t in (
                            ("rag_qa_config_defaults", "cfg_qa_config"),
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

                # 兜底清理历史版本戳表（快路径机制已退役）
                if is_pg:
                    try:
                        await conn.execute(text("DROP TABLE IF EXISTS public.db_schema_version"))
                    except Exception as e:
                        logger.warning("[数据库] 清理 db_schema_version 失败 错误=%s", e)

            finally:
                if is_pg:
                    await conn.execute(
                        text("SELECT pg_advisory_unlock(:key)"), {"key": _PG_MIGRATION_LOCK_KEY}
                    )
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

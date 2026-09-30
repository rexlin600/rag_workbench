"""一次性回填：历史评测 run 的检索参数快照（retrieval_snapshot）。

背景：retrieval_snapshot 列上线前创建的 run 该列为 NULL，执行期跟随问答编排
实时值（未归档）。历史 run 的逐题 pipeline_trace 只记录命中计数与模式，不含
检索请求参数；rag_qa_config_defaults 为单行原地更新（无历史版本），真值无法
重建。本脚本以**当前激活编排的 retrieval_config** 为源回填——对编排未变更
期间跑出的 run（如 Golden 基线 run）即为其实际运行值，其余为最近似口径。

规则：
- retrieval_snapshot := RetrievalConfig 归一化(当前激活编排) + 该 run 已归档模式；
- 归档模式缺失（G1a 前旧 run）→ hybrid（v2 基线口径），并物理写入
  collection_config.retrieval_mode（此前仅查询层 coalesce 兜底）；
- 快照内不携带任何回填标记：该列执行期要经 RetrievalConfig 校验（extra=forbid），
  追加标记键会导致评测请求失败；回填语义记录在本文件与提交说明中。

用法：
    python scripts/backfill_retrieval_snapshot.py            # dry-run，只打印计划
    python scripts/backfill_retrieval_snapshot.py --execute  # 实际落库
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# .env 凭据注入进程环境（core.config 按 os.getenv 取值）
ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "src", "rag_workbench", ".env")
with open(ENV_PATH, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

from sqlalchemy import select, text  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from rag_workbench.core.config import DATABASE_URL  # noqa: E402
from rag_workbench.rag.models.eval_run import EvalRun  # noqa: E402
from rag_workbench.rag.models.qa_config_defaults import QAConfigDefaults  # noqa: E402
from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (  # noqa: E402
    RetrievalConfig,
)

DEFAULT_MODE = "hybrid"


async def main(execute: bool) -> None:
    engine = create_async_engine(DATABASE_URL, pool_pre_ping=True)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        # 0) 自带补列（与 database.py 启动迁移同 DDL）：允许在后端重启前先跑本脚本
        await session.execute(text(
            "ALTER TABLE public.eval_runs ADD COLUMN IF NOT EXISTS retrieval_snapshot jsonb"
        ))
        await session.commit()

        # 1) 回填源：当前激活编排的检索配置（RetrievalConfig 归一化全量字段）
        config = (
            await session.execute(
                select(QAConfigDefaults)
                .where(
                    QAConfigDefaults.deleted_flag == False,  # noqa: E712
                    QAConfigDefaults.is_active == True,  # noqa: E712
                )
                .order_by(QAConfigDefaults.updated_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if not config:
            print("[abort] 未找到激活的问答编排配置，无法确定回填源")
            return
        normalized = RetrievalConfig.model_validate(
            dict(config.retrieval_config or {})
        ).model_dump(mode="json")
        print(
            f"[source] 编排 config_id={config.id} "
            f"mode={normalized['retrieval_mode']} top_k={normalized['top_k']} "
            f"retrieve_n={normalized['retrieve_n']} "
            f"enable_rerank={normalized['enable_rerank']} "
            f"sparse_quota_terms={normalized['sparse_quota_terms']}"
        )

        # 2) 目标：快照为空的所有 run（含已删除，保持数据一致）
        runs = list(
            (
                await session.execute(
                    select(EvalRun).where(EvalRun.retrieval_snapshot.is_(None))
                )
            )
            .scalars()
            .all()
        )
        if not runs:
            print("[done] 没有需要回填的 run（retrieval_snapshot 均已填充）")
            return

        mode_count: dict[str, int] = {}
        mode_backfilled = 0
        for run in runs:
            cc = dict(run.collection_config or {})
            mode = (cc.get("retrieval_mode") or "").strip()
            if not mode:
                mode = DEFAULT_MODE
                cc["retrieval_mode"] = mode
                run.collection_config = cc  # 重新赋值触发 JSONB 变更检测
                mode_backfilled += 1
            mode_count[mode] = mode_count.get(mode, 0) + 1
            if execute:
                run.retrieval_snapshot = {**normalized, "retrieval_mode": mode}

        print(f"[plan] 待回填 run 数={len(runs)} 模式分布={mode_count}")
        print(
            f"[plan] 其中 {mode_backfilled} 个 pre-G1a run 同时物理补写 "
            f"collection_config.retrieval_mode={DEFAULT_MODE}"
        )
        if not execute:
            print("[dry-run] 未落库；加 --execute 执行")
            return
        await session.commit()
        print(f"[done] 已回填 {len(runs)} 个 run 的 retrieval_snapshot")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(execute="--execute" in sys.argv))

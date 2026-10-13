#!/usr/bin/env python3
"""M2b/M3 环境变量密钥回填 CLI（幂等可重跑）。

按配置行的 ``api_key_env`` 读取环境变量明文 → AES-256-GCM 加密写入
``api_key_cipher``；缺失环境变量的行跳过并汇总报告（不视为失败——
历史行可能从未配过该变量）。

同时回填：
- ``model_key`` = provider + "/" + model_name（目录引用键，未入目录时保持可空，
  由目录同步/人工绑定补齐）
- ``NEO4J_*`` → ``cfg_graph_store``（首次建 default 连接行）

用法::

    backend/.venv/bin/python backend/scripts/import_env_secrets.py [--dry-run]

执行前建议先跑 backend/scripts/backup.sh（明文仅存在于环境变量与加密结果中，
本脚本不落任何明文文件）。
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR.parent))

os.environ.setdefault("TESTING", "true")


async def main(dry_run: bool) -> int:
    from sqlalchemy import text

    from foundation.infra.database import AsyncSessionLocal, init_db
    from foundation.infra.secrets import encrypt_secret

    await init_db()

    backfilled = 0
    missing_env: list[tuple[str, int, str]] = []

    async with AsyncSessionLocal() as session:
        for table in ("cfg_llm_config", "cfg_embedding_config", "cfg_rerank_config"):
            rows = (
                await session.execute(
                    text(
                        f"SELECT id, provider, model_name, api_key_env FROM public.{table} "
                        f"WHERE deleted_flag = false"
                    )
                )
            ).fetchall()
            for row_id, provider, model_name, api_key_env in rows:
                env_name = (api_key_env or "").strip()
                secret = os.environ.get(env_name, "").strip() if env_name else ""
                if secret:
                    cipher = encrypt_secret(secret)
                    if not dry_run:
                        await session.execute(
                            text(
                                f"UPDATE public.{table} SET api_key_cipher = :cipher, "
                                f"model_key = COALESCE(model_key, :mkey) WHERE id = :rid"
                            ),
                            {"cipher": cipher, "mkey": f"{provider}/{model_name}", "rid": row_id},
                        )
                    backfilled += 1
                elif env_name:
                    missing_env.append((table, row_id, env_name))
                # model_key 回填不依赖密钥是否可用（目录引用键始终可补）
                if not dry_run:
                    await session.execute(
                        text(f"UPDATE public.{table} SET model_key = COALESCE(model_key, :mkey) WHERE id = :rid"),
                        {"mkey": f"{provider}/{model_name}", "rid": row_id},
                    )
        if not dry_run:
            await session.commit()

    # NEO4J_* → cfg_graph_store（M3）
    neo4j_uri = os.environ.get("NEO4J_URI", "").strip()
    neo4j_user = os.environ.get("NEO4J_USER", "").strip()
    neo4j_password = os.environ.get("NEO4J_PASSWORD", "").strip()
    neo4j_database = os.environ.get("NEO4J_DATABASE", "").strip() or None
    graph_store_done = False
    if neo4j_uri:
        async with AsyncSessionLocal() as session:
            exists = (
                await session.execute(text("SELECT 1 FROM public.cfg_graph_store LIMIT 1"))
            ).fetchone()
            if not exists:
                if not dry_run:
                    await session.execute(
                        text(
                            'INSERT INTO public.cfg_graph_store (name, uri, "user", password_cipher, database, is_default, deleted_flag) '
                            "VALUES ('default', :uri, :user, :cipher, :database, true, false)"
                        ),
                        {
                            "uri": neo4j_uri,
                            "user": neo4j_user or None,
                            "cipher": encrypt_secret(neo4j_password) if neo4j_password else None,
                            "database": neo4j_database,
                        },
                    )
                    await session.commit()
                graph_store_done = True

    mode = "[dry-run] " if dry_run else ""
    print(f"{mode}回填密文配置行: {backfilled}")
    if missing_env:
        print(f"{mode}环境变量缺失（跳过，不算失败）: {len(missing_env)} 行")
        for table, rid, env_name in missing_env[:20]:
            print(f"  - {table}#{rid} 缺 {env_name}")
    print(f"{mode}cfg_graph_store 种子: {'写入' if graph_store_done else '跳过（无 NEO4J_URI 或已存在）'}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.dry_run)))

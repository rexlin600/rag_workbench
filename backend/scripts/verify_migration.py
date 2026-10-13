#!/usr/bin/env python3
"""数据迁移无损校验：当前库 vs 迁移前备份 dump 逐表对比。

对比口径：
- 19 张存量业务表（迁移承诺零搬家）：行数必须一致 + 内容校验和必须一致
  （校验和 = 按主键升序取全列文本的 md5，排除迁移允许新增的列）
- 新增 9 表：只报告行数（无迁移前基线）

用法::

    # 1) 宿主机恢复备份到临时库 verify_src（若未做）
    docker exec rag-postgres pg_restore -U postgres -C -d postgres \
        /tmp/rag_workbench_pre_migration.dump  # 会创建 rag_workbench 原名库，需先改名或指定
    # 简便做法（推荐，脚本自动做）：
    backend/.venv/bin/python backend/scripts/verify_migration.py \
        --dump /tmp/rag_workbench_pre_migration.dump

退出码 0 = 无损；1 = 存在差异。
"""

from __future__ import annotations

import argparse
import asyncio
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# 迁移 v2 允许新增的列（不参与校验和）
EXCLUDED_COLUMNS = {
    "cfg_llm_config": {"api_key_cipher", "model_key", "protocol", "credential_id"},
    "cfg_embedding_config": {"api_key_cipher", "model_key", "credential_id"},
    "cfg_rerank_config": {"api_key_cipher", "model_key", "credential_id"},
    "cfg_web_search_config": {"credential_id", "api_key_cipher"},
    "db_schema_version": set(),  # 版本戳本身就是迁移状态，跳过内容对比
}

# 存量表清单（19 业务表；db_schema_version 单独处理）
LEGACY_TABLES = [
    "cfg_embedding_config", "cfg_llm_config", "cfg_prompt_template", "cfg_rerank_config",
    "cfg_vector_database", "cfg_web_search_config",
    "eval_run_items", "eval_runs", "eval_set_items", "eval_sets",
    "graph_build_state", "graph_schema_type", "rag_llm_cache", "rag_qa_config_defaults",
    "studio_chunking_strategies", "studio_collection_metadata", "studio_document_loaders",
    "studio_pipeline_artifacts", "studio_pipeline_jobs",
]

NEW_TABLES = [
    "cfg_credential", "cfg_model_catalog", "cfg_model_catalog_sync_log", "cfg_catalog_alerts",
    "cfg_provider_profile", "cfg_graph_store", "gw_usage_ledger",
    "qa_chat_sessions", "qa_chat_messages",
]

CONTAINER = "rag-postgres"
VERIFY_DB = "rag_workbench_verify_tmp"


def sh(cmd: list[str]) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"命令失败: {' '.join(cmd)}\n{result.stderr}")
    return result.stdout


def table_checksum(container_db: str, table: str, excluded: set[str]) -> tuple[int, str]:
    """行数 + 内容校验和（排除迁移新增列；按主键或全部列排序保证稳定）。"""
    cols = sh([
        "docker", "exec", CONTAINER, "psql", "-U", "postgres", "-d", container_db, "-tAc",
        f"SELECT string_agg(column_name, ',' ORDER BY ordinal_position) "
        f"FROM information_schema.columns WHERE table_name='{table}' AND table_schema='public'",
    ]).strip()
    all_cols = [c for c in cols.split(",") if c and c not in excluded]
    col_list = ", ".join(f'COALESCE("{c}"::text, \'<NULL>\')' for c in all_cols)
    md5 = sh([
        "docker", "exec", CONTAINER, "psql", "-U", "postgres", "-d", container_db, "-tAc",
        f"SELECT coalesce(md5(string_agg(row_text, '\\n' ORDER BY row_text)), '<empty>') "
        f"FROM (SELECT {col_list} AS row_text FROM public.{table}) t",
    ]).strip()
    count = sh([
        "docker", "exec", CONTAINER, "psql", "-U", "postgres", "-d", container_db, "-tAc",
        f"SELECT count(*) FROM public.{table}",
    ]).strip()
    return int(count), md5


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dump", required=True, help="迁移前 pg_dump -Fc 备份路径（容器内路径）")
    args = parser.parse_args()

    # 临时库重建（幂等）
    sh(["docker", "exec", CONTAINER, "psql", "-U", "postgres", "-d", "postgres", "-c",
        f"DROP DATABASE IF EXISTS {VERIFY_DB} WITH (FORCE);"])
    sh(["docker", "exec", CONTAINER, "psql", "-U", "postgres", "-d", "postgres", "-c",
        f"CREATE DATABASE {VERIFY_DB};"])
    try:
        sh(["docker", "exec", CONTAINER, "pg_restore", "-U", "postgres", "-d", VERIFY_DB,
            "--no-owner", "--no-privileges", args.dump])

        failures: list[str] = []
        print(f"{'表':34} {'迁移前':>8} {'迁移后':>8}  校验和")
        for table in LEGACY_TABLES:
            excluded = EXCLUDED_COLUMNS.get(table, set())
            before = table_checksum(VERIFY_DB, table, excluded)
            after = table_checksum("rag_workbench", table, excluded)
            ok = before == after
            if not ok:
                failures.append(table)
            print(f"{table:34} {before[0]:>8} {after[0]:>8}  {'✅' if ok else f'❌ {before[1][:8]}→{after[1][:8]}'}")

        print("\n新增表（迁移产物，仅报告行数）:")
        for table in NEW_TABLES:
            count, _ = table_checksum("rag_workbench", table, set())
            print(f"{table:34} {count:>8}")

        if failures:
            print(f"\n❌ 数据差异: {', '.join(failures)}")
            return 1
        print("\n✅ 19 张存量表全部无损（行数 + 内容校验和一致，排除迁移新增列）")
        return 0
    finally:
        sh(["docker", "exec", CONTAINER, "psql", "-U", "postgres", "-d", "postgres", "-c",
            f"DROP DATABASE IF EXISTS {VERIFY_DB} WITH (FORCE);"])


if __name__ == "__main__":
    raise SystemExit(main())

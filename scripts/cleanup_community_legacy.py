#!/usr/bin/env python
"""社区体系历史数据清理（G3 退役，2026-10-01）。

幂等清理五处社区遗留，dry-run 先行：
  1. PostgreSQL：graph_community_state 表 DROP；rag_llm_cache scene=graph_summary；
     studio_pipeline_artifacts stage=graph_community；studio_pipeline_jobs
     job_type=graph_community；cfg_prompt_template 模板类型 21（标记删除）。
  2. Neo4j：Community 节点 + IN_COMMUNITY 边 + 相关索引。
  3. Milvus：{graph_id}_graphrag 集合（G3R 重建行构成，实体+关系行）。
  4. 文件系统：*_graphrag_community_*.jsonl 产物。

用法：
  python scripts/cleanup_community_legacy.py --dry-run   # 只报告，不动数据
  python scripts/cleanup_community_legacy.py --execute   # 实际清理
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

REPORT: list[str] = []


def _say(msg: str) -> None:
    print(msg)
    REPORT.append(msg)


def _load_env() -> None:
    """读取 src/rag_workbench/.env（存在则注入环境变量，已设变量不覆盖）。"""
    env_file = Path(__file__).resolve().parents[1] / "src" / "rag_workbench" / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _pg_dsn() -> str:
    for key in ("POSTGRES_URL", "DATABASE_URL", "POSTGRES_DSN"):
        v = os.environ.get(key)
        if v:
            return v
    user = os.environ.get("DB_USER", os.environ.get("POSTGRES_USER", "postgres"))
    pwd = os.environ.get("DB_PASSWORD", os.environ.get("POSTGRES_PASSWORD", ""))
    host = os.environ.get("DB_HOST", "localhost")
    port = os.environ.get("DB_PORT", "5432")
    db = os.environ.get("DB_NAME", os.environ.get("POSTGRES_DB", "rag_workbench"))
    return f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}"


def cleanup_postgres(execute: bool) -> None:
    from sqlalchemy import create_engine, text

    engine = create_engine(_pg_dsn(), isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        checks = [
            ("rag_llm_cache scene=graph_summary",
             "SELECT count(*) FROM rag_llm_cache WHERE scene = 'graph_summary'",
             "DELETE FROM rag_llm_cache WHERE scene = 'graph_summary'"),
            ("产物登记 stage=graph_community",
             "SELECT count(*) FROM studio_pipeline_artifacts WHERE stage = 'graph_community'",
             "DELETE FROM studio_pipeline_artifacts WHERE stage = 'graph_community'"),
            ("任务行 job_type=graph_community",
             "SELECT count(*) FROM studio_pipeline_jobs WHERE job_type = 'graph_community'",
             "DELETE FROM studio_pipeline_jobs WHERE job_type = 'graph_community'"),
            ("模板类型 21（社区摘要）",
             "SELECT count(*) FROM cfg_prompt_template WHERE template_type = 21 AND deleted_flag = false",
             "UPDATE cfg_prompt_template SET deleted_flag = true, updated_at = now() WHERE template_type = 21 AND deleted_flag = false"),
        ]
        for label, count_sql, action_sql in checks:
            try:
                n = conn.execute(text(count_sql)).scalar()
            except Exception as e:
                _say(f"[PG] 跳过 {label}：查询失败 {str(e)[:120]}")
                continue
            if not n:
                _say(f"[PG] {label}：0 行（干净）")
                continue
            if execute:
                conn.execute(text(action_sql))
                _say(f"[PG] {label}：已清理 {n} 行")
            else:
                _say(f"[PG] {label}：待清理 {n} 行（dry-run）")

        # 表 DROP（含序列/索引随表级联）
        try:
            exists = conn.execute(text(
                "SELECT to_regclass('public.graph_community_state')")).scalar()
            if exists:
                if execute:
                    conn.execute(text("DROP TABLE public.graph_community_state CASCADE"))
                    _say("[PG] graph_community_state 表已 DROP")
                else:
                    _say("[PG] graph_community_state 表存在：待 DROP（dry-run）")
            else:
                _say("[PG] graph_community_state 表不存在（干净）")
        except Exception as e:
            _say(f"[PG] 表 DROP 检查失败：{str(e)[:120]}")
    engine.dispose()


def cleanup_neo4j(execute: bool) -> None:
    try:
        from neo4j import GraphDatabase
    except ImportError:
        _say("[Neo4j] 驱动未安装，跳过")
        return
    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "")
    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
        with driver.session(database=os.environ.get("NEO4J_DATABASE", "neo4j")) as s:
            n = s.run("MATCH (c:Community) RETURN count(c) AS n").single()["n"]
            e = s.run(
                "MATCH ()-[r:IN_COMMUNITY]->() RETURN count(r) AS n").single()["n"]
            if n == 0 and e == 0:
                _say("[Neo4j] Community/IN_COMMUNITY：0（干净）")
            elif execute:
                s.run("MATCH (c:Community) DETACH DELETE c")
                _say(f"[Neo4j] 已删除 {n} Community 节点 / {e} IN_COMMUNITY 边")
            else:
                _say(f"[Neo4j] 待删除 {n} Community 节点 / {e} IN_COMMUNITY 边（dry-run）")
            for idx in ("graph_community_gid_id", "graph_community_gid_level"):
                try:
                    exists = s.run(
                        "SHOW INDEXES YIELD name WHERE name = $name RETURN count(*) AS n",
                        name=idx,
                    ).single()["n"]
                    if not exists:
                        _say(f"[Neo4j] 索引 {idx}：不存在（干净）")
                    elif execute:
                        s.run(f"DROP INDEX {idx} IF EXISTS")
                        _say(f"[Neo4j] 索引 {idx}：已 DROP")
                    else:
                        _say(f"[Neo4j] 索引 {idx}：待 DROP（dry-run）")
                except Exception:
                    pass
        driver.close()
    except Exception as ex:
        _say(f"[Neo4j] 连接/执行失败：{str(ex)[:160]}")


def cleanup_milvus(execute: bool) -> None:
    """删除全部 *_graphrag 集合（G3R 重建时按实体+关系行重灌）。"""
    try:
        from rag_workbench.engine.vector.collection.factory import (
            CollectionStrategyFactory,
        )
        from rag_workbench.rag.services.graph.graph_vector_index import (
            is_graph_derived_collection,
        )
    except Exception as e:
        _say(f"[Milvus] 导入失败，跳过：{str(e)[:120]}")
        return
    try:
        strategy = CollectionStrategyFactory.get_strategy("Milvus", {})
        resp = strategy.list_collections(page=1, page_size=200)
        names = [getattr(c, "name", None) or (c[0] if isinstance(c, tuple) else c)
                 for c in (getattr(resp, "items", None) or [])]
        targets = [n for n in names if n and is_graph_derived_collection(str(n))]
        if not targets:
            _say("[Milvus] 无 *_graphrag 集合（干净）")
        elif execute:
            for n in targets:
                strategy.delete_collection(n)
            _say(f"[Milvus] 已删除集合：{'、'.join(targets)}")
        else:
            _say(f"[Milvus] 待删除集合（dry-run）：{'、'.join(targets)}")
    except Exception as e:
        _say(f"[Milvus] 执行失败：{str(e)[:160]}")


def cleanup_files(execute: bool) -> None:
    from rag_workbench.utils.runtime_paths_util import GRAPH_DIR

    targets = sorted(GRAPH_DIR.glob("*graphrag_community_*.jsonl"))
    if not targets:
        _say("[文件] 无 *_graphrag_community_*.jsonl（干净）")
    elif execute:
        for p in targets:
            p.unlink()
        _say(f"[文件] 已删除 {len(targets)} 个产物 JSONL")
    else:
        _say(f"[文件] 待删除 {len(targets)} 个产物 JSONL（dry-run）：")
        for p in targets:
            _say(f"       - {p.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="只报告不执行")
    group.add_argument("--execute", action="store_true", help="实际清理")
    args = parser.parse_args()
    execute = args.execute

    _load_env()
    print(f"=== 社区遗留清理（{'EXECUTE 实删' if execute else 'DRY-RUN 只读'}）===\n")
    cleanup_postgres(execute)
    cleanup_neo4j(execute)
    cleanup_milvus(execute)
    cleanup_files(execute)
    print("\n=== 完成 ===")
    out = Path(__file__).resolve().parent / "tmp" / (
        "cleanup_community_execute.log" if execute else "cleanup_community_dryrun.log")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(REPORT), encoding="utf-8")
    print(f"报告已写入 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""G1 DoD 埋点/图实数核查（真实 Neo4j + Postgres）。

在全量抽取完成后运行，输出验收报告所需指标（数值仅观测，不作通过标准）。

用法：
  cd src/rag_workbench && uv run python ../../scripts/g1_dod_check.py --collection knowledge_news_v2
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rag_workbench.core.config import config  # noqa: E402,F401
from rag_workbench.core.database import get_sync_db  # noqa: E402
from sqlalchemy import text  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--collection", default="knowledge_news_v2")
    args = parser.parse_args()
    g = args.collection

    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(
        os.getenv("NEO4J_URI"),
        auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD")),
    )

    def q(cypher: str):
        with driver.session() as s:
            return s.run(cypher, g=g).single()["n"]

    entities = q("MATCH (e:Entity {graph_id:$g}) RETURN count(e) AS n")
    relations = q("MATCH ()-[r:REL {graph_id:$g}]->() RETURN count(r) AS n")
    chunks = q("MATCH (c:Chunk {graph_id:$g}) RETURN count(c) AS n")
    docs = q("MATCH (c:Chunk {graph_id:$g}) RETURN count(DISTINCT c.doc_id) AS n")
    build_states = q("MATCH (b:BuildState {graph_id:$g}) RETURN count(b) AS n")
    orphans = q("MATCH (e:Entity {graph_id:$g}) WHERE NOT (e)-[:REL]-() RETURN count(e) AS n")
    quoted = q(
        "MATCH (e:Entity {graph_id:$g})-[:SOURCED_FROM]->(c:Chunk) "
        "WHERE c.quote IS NOT NULL RETURN count(DISTINCT e) AS n"
    )
    events = q("MATCH (e:Entity {graph_id:$g, type:'事件'}) RETURN count(e) AS n")
    events_t = q(
        "MATCH (e:Entity {graph_id:$g, type:'事件'}) WHERE e.start_time IS NOT NULL RETURN count(e) AS n"
    )
    timed = q(
        "MATCH (e:Entity {graph_id:$g}) WHERE e.start_time IS NOT NULL RETURN count(e) AS n"
    )

    print("== G1 DoD（collection=%s） ==" % g)
    print("entities=%d relations=%d chunks=%d docs=%d build_states=%d" % (
        entities, relations, chunks, docs, build_states))
    print("orphan_rate=%.1f%% (%d/%d)" % (100.0 * orphans / max(entities, 1), orphans, entities))
    print("quote_coverage=%.1f%% (%d/%d)" % (100.0 * quoted / max(entities, 1), quoted, entities))
    print("event_time_coverage=%.1f%% (%d/%d)  all_start_time=%d" % (
        100.0 * events_t / max(events, 1), events_t, events, timed))

    with driver.session() as s:
        rel_types = s.run(
            "MATCH ()-[r:REL {graph_id:$g}]->() RETURN r.type AS t, count(*) AS n "
            "ORDER BY n DESC LIMIT 20", g=g,
        ).data()
        ent_types = s.run(
            "MATCH (e:Entity {graph_id:$g}) RETURN e.type AS t, count(*) AS n ORDER BY n DESC", g=g,
        ).data()
        idx = [r.get("name") for r in s.run("SHOW INDEXES")]
    print("entity_types:", [(r["t"], r["n"]) for r in ent_types])
    print("relation_types:", [(r["t"], r["n"]) for r in rel_types])
    print("indexes(relevant):", [i for i in idx if i and ("start_time" in i or "buildstate" in i)])
    driver.close()

    db = get_sync_db()
    try:
        cache = db.execute(text(
            "select count(*) from rag_llm_cache where scene='graph_extract'"
        )).scalar()
        print("graph_extract cache rows:", cache)
    finally:
        db.close()


if __name__ == "__main__":
    main()

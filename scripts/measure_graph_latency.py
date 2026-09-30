"""G2 收尾：局部图检索额外延迟实测（≤1.5s 门槛）。

对 Golden 题集（eval_set_items）逐题执行 retrieve_graph_evidence
（link → expand → serialize，与生产 local 模式同一代码路径），
统计总耗时与分相耗时的 mean / P95 / max。
"""
import asyncio
import os
import sys
from types import SimpleNamespace

import psycopg2

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# .env 里的 NEO4J_* / DB 凭据注入进程环境（neo4j_store 按 os.getenv 取值）
ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "src", "rag_workbench", ".env")
with open(ENV_PATH, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

from rag_workbench.rag.services.retrieval.graph_retrieve import (  # noqa: E402
    retrieve_graph_evidence,
)

DSN = "host=localhost port=5432 user=postgres password=123456 dbname=rag_workbench"
EVAL_SET_ID = 4  # 新闻知识_测试集V4（Golden 100 题）


def load_questions() -> list[str]:
    conn = psycopg2.connect(DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT question FROM eval_set_items "
                "WHERE eval_set_id=%s AND deleted_flag=false ORDER BY id",
                (EVAL_SET_ID,),
            )
            return [row[0] for row in cur.fetchall()]
    finally:
        conn.close()


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(round((p / 100.0) * (len(sorted_vals) - 1))))
    return sorted_vals[idx]


async def main() -> None:
    questions = load_questions()
    print(f"题集: {len(questions)} 题")

    # 与生产编排一致的图检索参数（默认编排 graph_* 配置）
    retrieval_config = SimpleNamespace(
        enable_graph_retrieve=True,
        graph_store="neo4j",
        graph_id="knowledge_news",
        graph_max_hops=2,
        graph_result_limit=20,
        graph_edge_type_allowlist=[],
    )

    totals, links, expands, serializes = [], [], [], []
    statuses = {"ok": 0, "no_link": 0, "error": 0}
    blocks = 0
    for q in questions:
        items, trace = await retrieve_graph_evidence(q, retrieval_config)
        status = trace.get("status")
        statuses[status] = statuses.get(status, 0) + 1
        blocks += len(items)
        totals.append(float(trace.get("elapsed_ms", 0)))
        timings = (trace.get("link") or {}).get("timings") or {}
        links.append(float(timings.get("link_ms", 0)))
        if "expand_ms" in timings:
            expands.append(float(timings["expand_ms"]))
        if "serialize_ms" in timings:
            serializes.append(float(timings["serialize_ms"]))

    def stats(name: str, vals: list[float]) -> None:
        if not vals:
            print(f"{name}: 无样本")
            return
        s = sorted(vals)
        print(
            f"{name}: mean={sum(s)/len(s):.0f}ms p95={percentile(s,95):.0f}ms "
            f"max={max(s):.0f}ms"
        )

    print(f"状态分布: {statuses} 证据块总数={blocks}")
    stats("总耗时", totals)
    stats("link", links)
    stats("expand", expands)
    stats("serialize", serializes)


if __name__ == "__main__":
    asyncio.run(main())

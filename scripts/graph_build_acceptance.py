"""G1 真实建图验收脚本：对 knowledge_news 跑真实 LLM 图谱构建。

用法（在 src/rag_workbench 下，config 自动加载 repo 根 .env）：
  uv run python ../../scripts/graph_build_acceptance.py --mode dry
  uv run python ../../scripts/graph_build_acceptance.py --mode build --max-windows 50
  uv run python ../../scripts/graph_build_acceptance.py --mode cachecheck --max-windows 50
  uv run python ../../scripts/graph_build_acceptance.py --mode provenance --sample 20

模式说明：
  dry        只抽前 10 窗口出样例与 token 报价，不入图；
  build      真实构建（默认 max_windows=50 采样，DoD 口径「采样构建跑通」）；
  cachecheck 以相同参数重跑，验证全部命中缓存（llm_tokens==0）；
  provenance 抽检最新图谱产物 N 条实体/关系的溯源可回原文；
  sweep      并发基准：按 --sweep-levels 各取一段不相交窗口（互不命中缓存）
             真实调用 LLM，对比墙钟时间取拐点，用于敲定 GRAPH_EXTRACT_CONCURRENCY。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rag_workbench.core.config import config  # noqa: E402  (触发 .env 加载)
from rag_workbench.engine.graph.factory import GraphStorageFactory  # noqa: E402
from rag_workbench.rag.services.configuration.qa_config_resolver import (  # noqa: E402
    QAConfigResolver,
)
from rag_workbench.rag.services.graph.graph_extract_service import (  # noqa: E402
    GraphExtractService,
    load_chunk_rows,
)
from rag_workbench.services.configuration.llm_config_crud_service import (  # noqa: E402
    LLMConfigCRUDService,
)
from rag_workbench.utils.runtime_paths_util import GRAPH_DIR, TEMP_DIR  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402
from sqlmodel.ext.asyncio.session import AsyncSession  # noqa: E402

COLLECTION = "knowledge_news"
CHUNK_ARTIFACT_SQL = (
    "SELECT file_path FROM studio_pipeline_artifacts "
    "WHERE stage='chunk' AND status='completed' "
    "AND doc_name LIKE '新闻知识_V4%' ORDER BY id DESC LIMIT 1"
)
def make_session_factory():
    engine = create_async_engine(config.DATABASE_URL, poolclass=NullPool)
    return engine, sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def chunk_file_path_sync() -> str:
    out = subprocess_run_psql(CHUNK_ARTIFACT_SQL)
    if not out:
        raise SystemExit("未找到 knowledge_news 切块产物（doc_name LIKE '新闻知识_V4%'）")
    return out


def subprocess_run_psql(sql: str) -> str:
    import subprocess

    return subprocess.run(
        ["docker", "exec", "rag-postgres", "psql", "-t", "-A", "-U", "postgres",
         "-d", "rag_workbench", "-c", sql],
        capture_output=True, text=True,
    ).stdout.strip()


async def load_llm(session, llm_config_id):
    llm = None
    if llm_config_id:
        llm = await LLMConfigCRUDService(session).get_by_id(llm_config_id)
    if llm is None:
        resolved = await QAConfigResolver(session).resolve_active()
        llm = resolved.intent_llm or resolved.rewrite_llm or resolved.answer_llm
    if llm is None:
        raise SystemExit("LLM 配置不可用")
    print(f"LLM: {llm.provider}/{llm.model_name}")
    return llm


def resolve_vocab(collection: str):
    """解析构建词表：全局预设 ⊕ 本库覆盖（graph_schema_type）；DB 不可用回退 ontology。"""
    try:
        from rag_workbench.core.database import get_sync_db
        from rag_workbench.rag.services.graph.graph_schema_service import (
            resolve_vocabulary,
        )

        db = get_sync_db()
        try:
            vocab = resolve_vocabulary(db, collection)
        finally:
            db.close()
        return vocab["entity_types"], vocab["relation_types"]
    except Exception as e:  # pragma: no cover - 兜底路径
        print(f"[词表] DB 解析失败，回退 ontology: {e}")
        from rag_workbench.rag.services.graph.ontology_loader import load_ontology_terms

        terms = load_ontology_terms()
        return terms["entity_types"], terms["relation_types"]


def _slice_chunk_artifact(file_path: str, rows, n: int) -> Path:
    """采样：把前 n 块写成切片产物（服务侧已无 max_windows 参数）。"""
    src = Path(file_path)
    dst = TEMP_DIR / f"accept_slice_{n}_{src.stem}{src.suffix}"
    with open(src, encoding="utf-8") as f:
        meta_line = f.readline()
    with open(dst, "w", encoding="utf-8") as out:
        out.write(meta_line)
        for r in rows[:n]:
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
    return dst


def make_service(llm, entity_types, relation_types, adapter=None, cache=None, dry_run=False, concurrency=None, progress=None):
    return GraphExtractService(
        llm_config=llm,
        template_system="",
        template_user="",
        entity_types=entity_types,
        relation_types=relation_types,
        adapter=adapter,
        cache=cache,
        dry_run=dry_run,
        concurrency=concurrency,
        progress=progress,
    )


async def run_build(llm, mode, max_windows, concurrency=None, file_path=None):
    """mode：build=真实入图；dry=10 窗样例报价；extract=全量抽取但只出产物不入图。

    extract 供 sweep 使用：服务端 dry_run=False 不触发 10 窗上限，
    adapter=None 跳过入图（见 service.run 的 upsert 门控）。
    """
    file_path = file_path or chunk_file_path_sync()
    _, rows = load_chunk_rows(file_path)
    if max_windows and mode in ("build", "dry") and len(rows) > max_windows:
        file_path = str(_slice_chunk_artifact(file_path, rows, max_windows))
        _, rows = load_chunk_rows(file_path)
    entity_types, relation_types = resolve_vocab(COLLECTION)
    print(f"切块产物: {file_path}（{len(rows)} 块）；实体 {len(entity_types)} / 关系 {len(relation_types)}")
    engine, factory = make_session_factory()
    adapter = GraphStorageFactory.get_adapter("neo4j", {}) if mode == "build" else None
    cache = None
    if mode == "build":
        from rag_workbench.rag.services.graph.llm_response_cache import LlmResponseCache

        cache = LlmResponseCache(factory)
    def progress(done, total, msg):
        print(f"[{done}/{total}] {msg}", flush=True)

    service = make_service(llm, entity_types, relation_types, adapter=adapter, cache=cache,
                           dry_run=(mode == "dry"),
                           concurrency=concurrency or config.GRAPH_EXTRACT_CONCURRENCY,
                           progress=progress)
    result = await service.run(file_path, COLLECTION)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return result


async def run_sweep(llm, levels, windows_per_level):
    """并发基准：每档取一段不相交窗口（切片文件），墙钟时间对比取拐点。

    extract 模式不带 LlmResponseCache、不入图，各档全部真实调用 LLM，
    互不命中缓存，只测纯抽取吞吐。
    """
    file_path = chunk_file_path_sync()
    _, rows = load_chunk_rows(file_path)
    need = len(levels) * windows_per_level
    if len(rows) < need:
        raise SystemExit(f"需要 {need} 块做切片，产物只有 {len(rows)} 块，调小 --max-windows")
    with open(file_path, encoding="utf-8") as f:
        meta_line = f.readline()
    print(f"并发基准：levels={levels}，每档 {windows_per_level} 窗（共 {need} 块，互不相交）")
    summary = []
    for i, c in enumerate(levels):
        slice_rows = rows[i * windows_per_level : (i + 1) * windows_per_level]
        slice_path = GRAPH_DIR / f"{COLLECTION}_sweep_c{c}.jsonl"
        GRAPH_DIR.mkdir(parents=True, exist_ok=True)
        with open(slice_path, "w", encoding="utf-8") as out:
            out.write(meta_line)
            for r in slice_rows:
                out.write(json.dumps(r, ensure_ascii=False) + "\n")
        started = time.monotonic()
        result = await run_build(llm, "extract", max_windows=None,
                                 concurrency=c, file_path=str(slice_path))
        elapsed = time.monotonic() - started
        summary.append({"concurrency": c, "seconds": round(elapsed, 1),
                        "windows": result.get("executed_windows"),
                        "tokens": result.get("llm_tokens")})
        print(f"[sweep] concurrency={c} 耗时={elapsed:.1f}s "
              f"windows={result.get('executed_windows')} tokens={result.get('llm_tokens')}")
    print("\n===== Sweep 汇总 =====")
    for s in summary:
        print(f"concurrency={s['concurrency']:>3}  耗时={s['seconds']:>7.1f}s  "
              f"窗口={s['windows']}  tokens={s['tokens']}")
    best = min(summary, key=lambda x: x["seconds"])
    print(f"推荐并发: {best['concurrency']}（耗时 {best['seconds']}s）— "
          f"写入 .env GRAPH_EXTRACT_CONCURRENCY={best['concurrency']}")


async def run_build_with_replay(llm, mapping):
    file_path = chunk_file_path_sync()
    adapter = GraphStorageFactory.get_adapter("neo4j", {})
    entity_types, relation_types = resolve_vocab(COLLECTION)
    service = make_service(llm, entity_types, relation_types, adapter=adapter)
    result = await service.run_replay(file_path, COLLECTION, mapping)
    print(json.dumps(result, ensure_ascii=False, indent=1))


async def run_provenance(sample: int):
    graph_files = sorted(
        GRAPH_DIR.glob(f"{COLLECTION}_graph_*.jsonl"),
        key=lambda p: p.stat().st_mtime,
    )
    if not graph_files:
        raise SystemExit("没有图谱产物文件")
    latest = graph_files[-1]
    print("产物:", latest.name)
    lines = [
        json.loads(line)
        for line in latest.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    entries = [line for line in lines[1:] if line.get("type") in ("entity", "relation")]
    file_path = chunk_file_path_sync()
    source_doc_id, rows = load_chunk_rows(file_path)  # 切块产物源 doc_id（溯源应指向它）
    chunk_by_id = {r["id"]: r for r in rows}
    entity_names = {
        line["id"]: [line["name"]] + [alias for alias in line.get("aliases", []) if alias]
        for line in lines[1:]
        if line.get("type") == "entity"
    }
    file_path = chunk_file_path_sync()
    _, rows = load_chunk_rows(file_path)
    chunk_by_id = {r["id"]: r for r in rows}

    bad_doc = [
        e for e in entries
        if not e.get("sources")
        or any(s.get("doc_id") != source_doc_id for s in e["sources"])
    ]
    print(f"总条目: {len(entries)} | 溯源缺失/源 doc 不一致: {len(bad_doc)}（应指向切块产物 doc_id={source_doc_id[:12]}…）")

    random.seed(42)
    sample_entries = random.sample(entries, min(sample, len(entries)))
    ok = 0
    for e in sample_entries:
        checks = []
        for s in e["sources"]:
            chunk = chunk_by_id.get(s.get("chunk_id"))
            if chunk is None:
                checks.append(False)
                continue
            content = chunk.get("content") or ""
            if e["type"] == "entity":
                hit = e["name"] in content or any(a in content for a in e.get("aliases", []))
                if e.get("quote"):
                    hit = hit or (e["quote"] in content)
            else:
                # 关系：任一端点实体名命中原文，或 quote 命中
                src_names = entity_names.get(e.get("source"), [])
                tgt_names = entity_names.get(e.get("target"), [])
                hit = any(n in content for n in src_names + tgt_names)
                q = e.get("quote") or ""
                if q:
                    hit = hit or (q in content)
            checks.append(hit)
        passed = any(checks) if checks else False
        ok += passed
        tag = "PASS" if passed else "FAIL"
        label = e.get("name") or f'{e.get("source")}→{e.get("target")}'
        first_chunk = e["sources"][0]["chunk_id"] if e.get("sources") else "无"
        print(f"[{tag}] {e['type']}: {label} | chunk={first_chunk}")
    rate = ok / len(sample_entries) if sample_entries else 0
    print(f"\n抽检通过率: {ok}/{len(sample_entries)} = {rate:.0%}")


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True,
                        choices=["dry", "build", "cachecheck", "provenance", "replay", "sweep"])
    parser.add_argument("--max-windows", type=int, default=50)
    parser.add_argument("--sample", type=int, default=20)
    parser.add_argument("--llm-config-id", type=int, default=None)
    parser.add_argument("--concurrency", type=int, default=None,
                        help="缺省读 .env GRAPH_EXTRACT_CONCURRENCY")
    parser.add_argument("--sweep-levels", type=str, default="4,8,16,32",
                        help="sweep 模式的并发档位，逗号分隔")
    args = parser.parse_args()

    engine, factory = make_session_factory()
    async with factory() as session:
        llm = await load_llm(session, args.llm_config_id)

    if args.mode == "dry":
        await run_build(llm, "dry", max_windows=None, concurrency=args.concurrency)
    elif args.mode == "build":
        await run_build(llm, "build", args.max_windows, concurrency=args.concurrency)
    elif args.mode == "sweep":
        import logging

        logging.basicConfig(level=logging.WARNING, format="%(message)s")
        levels = [int(x) for x in args.sweep_levels.split(",") if x.strip()]
        await run_sweep(llm, levels, args.max_windows)
    elif args.mode == "cachecheck":
        result = await run_build(llm, "build", args.max_windows)
        assert result["cache_hits"] == result["executed_windows"], "存在未命中缓存的窗口"
        assert result["llm_tokens"] == 0, "缓存重跑仍产生 token 计费"
        print("缓存验证通过：全部窗口命中，零 LLM 计费")
    elif args.mode == "replay":
        mapping = {
            "entities": [
                {"field": "event", "type": "事件"},
                {"field": "region", "type": "地点"},
            ],
            "relations": [
                {"source_field": "region", "target_field": "event",
                 "type": "涉及", "source_type": "地点", "target_type": "事件"},
            ],
        }
        await run_build_with_replay(llm, mapping)
    elif args.mode == "provenance":
        await run_provenance(args.sample)


if __name__ == "__main__":
    asyncio.run(main())

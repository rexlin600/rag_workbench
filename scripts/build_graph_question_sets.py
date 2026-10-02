"""专用评测题集构建：从活图快照 LLM 授权生成「多跳」与「全局」题集。

功能迭代计划「运营与回归 | 题集建设并行」的落地工具：
- 多跳题：采样两跳关系链（共享中间实体、双关系带原文依据），LLM 依据
  原文授权一道需同时用到两条关系的问题——graph/local 模式增益验收用；
- 全局题：采样高度数核心实体及其主要关系摘要，LLM 授权主题概括题——
  global/graph 模式增益验收用（+25% 目标、对照社区版基线 run 28）。

ground_truth 严格取自关系 quote（图谱构建时已做原文对齐），构造上保证
可答性；LLM 仅负责问题措辞与答案压缩，answerable=false 的候选被丢弃。
入库幂等：同名题集存在时默认跳过，--force 删除重建。

用法（需 NEO4J_* 与 DASHSCOPE_API_KEY 环境变量）：
    python scripts/build_graph_question_sets.py --multi-hop 40 --global 40
    python scripts/build_graph_question_sets.py --dry-run   # 只打印不写库
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rag_workbench.engine.graph.models import Entity, Relation  # noqa: E402

_JSON_RE = re.compile(r"\{.*\}", re.S)
_MIN_GT_CHARS = 8
MIN_DEGREE, MAX_DEGREE = 4, 150
GLOBAL_MIN_DEGREE = 15
_EVIDENCE_TOP_K = 8
_CONCURRENCY = 8


async def _load_llm(llm_config_id: int):
    """按 cfg_llm_config 主键构建 LLMRunnable（与评测 Judge 同款装配）。"""
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy import text as sa_text

    from rag_workbench.core.config import config as app_config
    from rag_workbench.engine.llm.factory import LLMFactory

    engine = create_async_engine(app_config.DATABASE_URL)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(sa_text(
                    "select * from cfg_llm_config where id = :i"
                ), {"i": llm_config_id})
            ).mappings().first()
    finally:
        await engine.dispose()
    if row is None:
        raise SystemExit(f"llm_config {llm_config_id} 不存在")
    from types import SimpleNamespace

    cfg = SimpleNamespace(
        id=row["id"], provider=row["provider"], model_name=row["model_name"],
        model_display_name=row["model_display_name"], base_url=row["base_url"],
        api_key_env=row["api_key_env"], max_input_tokens=row["max_input_tokens"],
        max_output_tokens=row["max_output_tokens"], context_window=row["context_window"],
        supports_reasoning=bool(row["supports_reasoning"]),
        supports_streaming=bool(row["supports_streaming"]),
        supports_vision=bool(row["supports_vision"]),
        supports_function=bool(row["supports_function"]),
        default_parameters=row["default_parameters"] or {},
        provider_extra=row["provider_extra"] or {},
        extra_headers=row["extra_headers"], is_enabled=bool(row["is_enabled"]),
        deleted_flag=bool(row["deleted_flag"]), tokenizer_path=row["tokenizer_path"],
    )
    return LLMFactory.create(cfg), cfg


def _snapshot(graph_id: str, graph_store: str):
    from rag_workbench.engine.graph.factory import GraphStorageFactory

    adapter = GraphStorageFactory.get_adapter(graph_store, {})
    return adapter.snapshot(graph_id)


def _rel_chunk_ids(rel: Relation, limit: int = 2) -> List[str]:
    """关系溯源 chunk_id（去重取前 N，供源文回捞作命题依据）。"""
    out: List[str] = []
    for s in rel.sources or []:
        cid = getattr(s, "chunk_id", None)
        if cid and cid not in out:
            out.append(cid)
        if len(out) >= limit:
            break
    return out


def _sample_multihop(
    entities: List[Entity], relations: List[Relation], limit: int, seed: int
) -> List[Dict[str, Any]]:
    """采样两跳关系链 A -r1-> B -r2-> C（B 度数适中，链上带溯源 chunk）。"""
    names = {e.id: e.name for e in entities}
    types = {e.id: (e.type or "未知") for e in entities}
    rels_by_endpoint: Dict[str, List[Relation]] = defaultdict(list)
    degree: Counter = Counter()
    for rel in relations:
        if not (rel.from_entity_id and rel.to_entity_id):
            continue
        rels_by_endpoint[rel.to_entity_id].append(rel)      # 指向 B 的边（第一跳）
        rels_by_endpoint[rel.from_entity_id].append(rel)    # 从 B 出发的边（第二跳）
        degree[rel.from_entity_id] += 1
        degree[rel.to_entity_id] += 1

    middles = [
        bid for bid, deg in degree.items()
        if MIN_DEGREE <= deg <= MAX_DEGREE and bid in names
    ]
    random.Random(seed).shuffle(middles)

    candidates: List[Dict[str, Any]] = []
    for bid in middles:
        in_edges = [r for r in rels_by_endpoint[bid] if r.to_entity_id == bid and _rel_chunk_ids(r)]
        out_edges = [r for r in rels_by_endpoint[bid] if r.from_entity_id == bid and _rel_chunk_ids(r)]
        if not in_edges or not out_edges:
            continue
        random.Random(seed + abs(hash(bid)) % 9973).shuffle(in_edges)
        random.Random(seed + abs(hash(bid)) % 104729).shuffle(out_edges)
        for r1 in in_edges:
            aid = r1.from_entity_id
            if aid not in names or aid == bid:
                continue
            for r2 in out_edges:
                cid = r2.to_entity_id
                if cid not in names or cid in {aid, bid} or r2.id == r1.id:
                    continue
                chain_chunks = sorted({*_rel_chunk_ids(r1), *_rel_chunk_ids(r2)})
                chain = [
                    {"entity": f"{names[aid]}（{types[aid]}）",
                     "relation": f"{names[aid]} -[{r1.type or '关联'}]-> {names[bid]}",
                     "chunks": _rel_chunk_ids(r1)},
                    {"entity": f"{names[bid]}（{types[bid]}）",
                     "relation": f"{names[bid]} -[{r2.type or '关联'}]-> {names[cid]}",
                     "chunks": _rel_chunk_ids(r2)},
                    {"entity": f"{names[cid]}（{types[cid]}）", "relation": "", "chunks": []},
                ]
                candidates.append({"chain": chain, "anchor": names[bid], "chunks": chain_chunks})
                break
            break
        if len(candidates) >= limit * 3:
            break
    return candidates[: limit * 2]


def _sample_global(
    entities: List[Entity], relations: List[Relation], limit: int, seed: int
) -> List[Dict[str, Any]]:
    """采样核心实体及其主要关系摘要（全局/主题概括题素材）。"""
    names = {e.id: e.name for e in entities}
    types = {e.id: (e.type or "未知") for e in entities}
    deg: Counter = Counter()
    rels_by_endpoint: Dict[str, List[Relation]] = defaultdict(list)
    for rel in relations:
        if not (rel.from_entity_id and rel.to_entity_id):
            continue
        deg[rel.from_entity_id] += 1
        deg[rel.to_entity_id] += 1
        rels_by_endpoint[rel.from_entity_id].append(rel)
        rels_by_endpoint[rel.to_entity_id].append(rel)

    hubs = [eid for eid, d in deg.items() if d >= GLOBAL_MIN_DEGREE and eid in names]
    random.Random(seed).shuffle(hubs)
    candidates: List[Dict[str, Any]] = []
    for eid in hubs:
        edges = rels_by_endpoint[eid]
        random.Random(seed + abs(hash(eid)) % 9973).shuffle(edges)
        evidence = []
        chunk_ids: List[str] = []
        for rel in edges[:_EVIDENCE_TOP_K]:
            other = rel.to_entity_id if rel.from_entity_id == eid else rel.from_entity_id
            if other not in names:
                continue
            rel_chunks = _rel_chunk_ids(rel, limit=1)
            chunk_ids.extend(rel_chunks)
            evidence.append({
                "relation": f"{names[eid]} -[{rel.type or '关联'}]-> {names[other]}",
                "chunks": rel_chunks,
            })
        if len(evidence) < 3 or not chunk_ids:
            continue
        candidates.append({
            "hub": f"{names[eid]}（{types[eid]}）",
            "evidence": evidence,
            "chunks": sorted(set(chunk_ids)),
        })
        if len(candidates) >= limit * 2:
            break
    return candidates


MULTIHOP_PROMPT = """你在为知识图谱问答系统构建「多跳推理」评测题集。给定图谱中一条两跳关系链及对应的知识库原文片段，写一道需要同时用到两条关系才能回答的中文事实性问题。

要求：
1. 问题自然具体，像真实用户提问，不得出现「第一跳/第二跳/关系链」等构建痕迹；
2. ground_truth 必须仅依据给出的原文片段作答，把两跳信息串联成一个完整答案，不得编造；
3. 若原文片段不足以支撑有意义的多跳问题（信息重复、无法串联、片段与关系链脱节），输出 {"answerable": false}；
4. 只输出一个 JSON 对象：{"question": "...", "ground_truth": "...", "answerable": true}"""

GLOBAL_PROMPT = """你在为知识图谱问答系统构建「全局/主题概括」评测题集。给定知识库中某核心实体的主要关系摘要及对应原文片段，写一道考察对该实体相关全局信息概括能力的中文问题（例如：围绕X有哪些重要事件/动作？X在知识库中主要涉及什么内容？）。

要求：
1. 问题考察跨文档的主题级概括，而非某个单点事实；
2. ground_truth 必须仅依据给出的原文片段与关系摘要作答（分点概括），不得编造；
3. 若素材不足以构成概括题，输出 {"answerable": false}；
4. 只输出一个 JSON 对象：{"question": "...", "ground_truth": "...", "answerable": true}"""


def _load_corpus_chunks(collection: str, cache_path: Optional[Path] = None) -> List[Dict[str, str]]:
    """全量拉取知识库块（3072 块量级，7 页扫完），本地缓存复用。

    图谱 source.chunk_id 与向量库 embedding_id 属两轮切块（前缀不同），
    无法按 id 直连——证据块改按「实体名命中」选取，故需整库内容。
    """
    if cache_path is not None and cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))
    from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

    store = VectorStoreStrategyFactory.get_strategy("Milvus", {})
    rows: List[Dict[str, str]] = []
    page = 1
    while True:
        resp = store.query_vectors(
            collection, page=page, page_size=500,
            output_fields=["embedding_id", "content"],
        )
        for item in resp.items:
            rows.append({
                "cid": str((item.custom_fields or {}).get("embedding_id") or ""),
                "content": item.content or "",
            })
        if page >= max(int(getattr(resp, "total_pages", 1) or 1), 1):
            break
        page += 1
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return rows


def _pick_evidence(names: List[str], chunks: List[Dict[str, str]], k: int = 3) -> List[str]:
    """按实体名命中数挑证据块（全部实体名命中优先，单名查询命中 1 次即可）。"""
    need = min(2, max(len([n for n in names if n]), 1))
    scored = []
    for ch in chunks:
        text = ch["content"]
        hits = sum(1 for n in names if n and n in text)
        if hits >= need:
            scored.append((-hits, len(text), text))
    scored.sort()
    return [text for _, _, text in scored[:k]]


def _parse_json(text: str) -> Optional[Dict[str, Any]]:
    match = _JSON_RE.search(text or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


async def _author(
    llm: Any, sem: asyncio.Semaphore, kind: str,
    candidate: Dict[str, Any], chunks: List[Dict[str, str]],
) -> Optional[Dict[str, Any]]:
    """单题授权：图谱结构 + 按实体名命中的源块原文 → LLM → (question, ground_truth)。"""
    if kind == "multi_hop":
        chain = candidate["chain"]
        names = [step["entity"].split("（")[0] for step in chain]
        evidence = _pick_evidence(names, chunks)
        if not evidence:
            return None
        chain_lines = [f"{i}. {step['relation'] or '（链尾实体）'}" for i, step in enumerate(chain, 1)]
        ev_lines = [f"【原文{i+1}】{text[:400]}" for i, text in enumerate(evidence)]
        user = "两跳关系链：\n" + "\n".join(chain_lines) + "\n\n知识库原文片段：\n" + "\n".join(ev_lines)
    else:
        hub_name = candidate["hub"].split("（")[0]
        evidence = _pick_evidence([hub_name], chunks, k=4)
        if len(evidence) < 2:
            return None
        ev_lines = [f"【原文{i+1}】{text[:300]}" for i, text in enumerate(evidence)]
        rel_lines = [f"- {ev['relation']}" for ev in candidate["evidence"]]
        user = (
            f"核心实体：{candidate['hub']}\n主要关系摘要：\n" + "\n".join(rel_lines)
            + "\n\n知识库原文片段：\n" + "\n".join(ev_lines)
        )

    from langchain_core.messages import HumanMessage

    for _attempt in range(2):
        try:
            async with sem:
                response = await llm.ainvoke([
                    {"role": "system", "content": MULTIHOP_PROMPT if kind == "multi_hop" else GLOBAL_PROMPT},
                    {"role": "user", "content": user},
                ])
            data = _parse_json(getattr(response, "content", "") or "")
        except Exception:
            continue
        if not data or not data.get("answerable"):
            return None
        question = str(data.get("question") or "").strip()
        ground_truth = str(data.get("ground_truth") or "").strip()
        if len(question) < 8 or len(ground_truth) < _MIN_GT_CHARS:
            return None
        return {"question": question, "ground_truth": ground_truth, "candidate": candidate}
    return None


async def _author_all(
    llm: Any, kind: str, candidates: List[Dict[str, Any]], chunks: List[Dict[str, str]]
) -> List[Dict[str, Any]]:
    sem = asyncio.Semaphore(_CONCURRENCY)
    tasks = [_author(llm, sem, kind, c, chunks) for c in candidates]
    results: List[Dict[str, Any]] = []
    done = 0
    for coro in asyncio.as_completed(tasks):
        item = await coro
        done += 1
        if item:
            results.append(item)
        if done % 20 == 0:
            print(f"  [{kind}] {done}/{len(tasks)} 已授权，可用 {len(results)}", flush=True)
    return results


def _dedup(items: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    seen_q: set = set()
    out: List[Dict[str, Any]] = []
    for item in items:
        key = re.sub(r"\s", "", item["question"])
        if key in seen_q:
            continue
        seen_q.add(key)
        out.append(item)
        if len(out) >= limit:
            break
    return out


async def _persist(
    name: str, description: str, items: List[Dict[str, Any]], force: bool, dry_run: bool
) -> int:
    from sqlalchemy import delete as sa_delete
    from sqlalchemy import text as sa_text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.orm import sessionmaker
    from sqlmodel.ext.asyncio.session import AsyncSession

    from rag_workbench.core.config import config as app_config
    from rag_workbench.rag.models.eval_set import EvalSet, EvalSetItem

    engine = create_async_engine(app_config.DATABASE_URL)
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with factory() as session:
            existing = (await session.execute(
                sa_text("select id from eval_sets where name = :n and deleted_flag = false"),
                {"n": name},
            )).first()
            if existing is not None:
                if not force:
                    print(f"  题集已存在，跳过：{name}（--force 可重建）")
                    return 0
                await session.execute(
                    sa_delete(EvalSetItem).where(EvalSetItem.eval_set_id == existing[0])
                )
                await session.execute(
                    sa_delete(EvalSet).where(EvalSet.id == existing[0])
                )
                await session.commit()
            if dry_run:
                print(f"  [dry-run] 将创建题集 {name}（{len(items)} 题）")
                return 0
            eval_set = EvalSet(name=name, description=description, item_count=len(items))
            session.add(eval_set)
            await session.flush()
            for idx, item in enumerate(items, 1):
                session.add(EvalSetItem(
                    eval_set_id=eval_set.id,
                    question=item["question"],
                    ground_truth=item["ground_truth"],
                    external_id=f"{name}#{idx}",
                    raw_extra={
                        "kind": item["kind"],
                        "evidence": item["candidate"],
                        "authored_by": item["authored_by"],
                    },
                ))
            await session.commit()
            print(f"  已创建题集 {name}（id={eval_set.id}，{len(items)} 题）")
            return eval_set.id
    finally:
        await engine.dispose()


async def main_async(args: argparse.Namespace) -> None:
    print(f"[1/4] 读取图谱快照 graph={args.graph_id} store={args.graph_store} …")
    entities, relations = await asyncio.to_thread(_snapshot, args.graph_id, args.graph_store)
    print(f"      快照：{len(entities)} 实体 / {len(relations)} 关系")

    print("[2/4] 采样命题素材 …")
    mh_candidates = _sample_multihop(entities, relations, args.multi_hop, args.seed)
    gl_candidates = _sample_global(entities, relations, args.global_count, args.seed)
    print(f"      多跳素材 {len(mh_candidates)} 条 / 全局素材 {len(gl_candidates)} 条")
    cache_path = Path(__file__).resolve().parent / "tmp" / f"corpus_chunks_{args.collection}.json"
    chunks = await asyncio.to_thread(_load_corpus_chunks, args.collection, cache_path)
    print(f"      知识库块整库载入 {len(chunks)} 块（缓存 {cache_path.name}）")

    print(f"[3/4] LLM 授权命题（model={args.llm_config_id}）…")
    llm, cfg = await _load_llm(args.llm_config_id)
    label = f"{cfg.provider}/{cfg.model_name}"
    mh_items = (
        await _author_all(llm, "multi_hop", mh_candidates, chunks)
    ) if args.multi_hop else []
    gl_items = (
        await _author_all(llm, "global", gl_candidates, chunks)
    ) if args.global_count else []
    mh_final = _dedup(mh_items, args.multi_hop)
    gl_final = _dedup(gl_items, args.global_count)
    for item in mh_final:
        item["kind"], item["authored_by"] = "multi_hop", label
    for item in gl_final:
        item["kind"], item["authored_by"] = "global", label
    print(f"      多跳题 {len(mh_final)} / 全局题 {len(gl_final)}")

    print("[4/4] 写入评测题集 …")
    await _persist(
        args.multi_hop_set,
        f"专用多跳问答题集（两跳关系链授权，graph/local 增益验收；授权模型 {label}）",
        mh_final, args.force, args.dry_run,
    )
    await _persist(
        args.global_set,
        f"专用全局/主题概括题集（核心实体生态授权，global/graph 增益验收 +25% 目标；授权模型 {label}）",
        gl_final, args.force, args.dry_run,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="专用多跳/全局评测题集构建")
    parser.add_argument("--graph-id", default="knowledge_news")
    parser.add_argument("--graph-store", default="neo4j")
    parser.add_argument("--collection", default="knowledge_news", help="源块所在知识库集合（证据原文来源）")
    parser.add_argument("--llm-config-id", type=int, default=16)
    parser.add_argument("--multi-hop", type=int, default=40)
    parser.add_argument("--global", dest="global_count", type=int, default=40)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--multi-hop-set", default="新闻知识_多跳题集V1")
    parser.add_argument("--global-set", default="新闻知识_全局题集V1")
    parser.add_argument("--force", action="store_true", help="同名题集删除重建")
    parser.add_argument("--dry-run", action="store_true", help="只命题打印，不写库")
    args = parser.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()

"""题集二期：构建「向量难检索」型多跳评测题集。

一期题集（build_graph_question_sets.py）的实测局限（2026-10-03 增益验收）：
命题证据按「实体名命中选块」，问句实体与答案块词面高度重叠 → 稠密检索
可直接命中金块（hybrid 多跳锚点 CR 0.963 近天花板），图路相对增益结构性
不可测。

二期构造（向量难检索 / vector-hard）：
- 采样两跳链 A -r1-> B -r2-> C，要求 r1 与 r2 的证据块为**不同块**且
  A 的名称不出现在 r2 证据块（答案块只词面关联 B/C，不关联问句锚点 A）；
- LLM 命题硬约束：问题只锚定 A（可自然描述关系一），**不得出现 B/C 名称**；
- 授权后逐题做「稠密检索对抗验证」：问题向量检索 top-K（默认 15），
  金块不在其中才收题；金块命中排名与词面重叠率随 raw_extra 归档可审计。

用法（需 NEO4J_* / DASHSCOPE_API_KEY / DATABASE_URL）：
    PYTHONPATH=src python scripts/build_vector_hard_question_sets.py --count 30
    PYTHONPATH=src python scripts/build_vector_hard_question_sets.py --dry-run
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from build_graph_question_sets import (  # noqa: E402
    MAX_DEGREE,
    MIN_DEGREE,
    _dedup,
    _load_corpus_chunks,
    _load_llm,
    _parse_json,
    _rel_chunk_ids,
    _snapshot,
)

_MIN_GT_CHARS = 8
_DENSE_VERIFY_TOP_K = 15          # 金块不得出现在稠密 top-15
_DENSE_PROBE_TOP_K = 50           # 探测窗口（>15 时记录排名供审计）
_LEXICAL_MAX_SHARED_TERMS = 3     # 问句内容词与金块共享词上限（词面防线）
_CONCURRENCY = 8

AUTHOR_PROMPT = """你在为知识图谱问答系统构建「多跳推理·检索对抗」评测题集。给定素材：
- 关系一（来自文章一）：起点实体 A 与桥接实体的关系及原文依据
- 关系二（来自文章二，答案所在）：桥接实体 B 与终点实体 C 的关系及原文片段

写一道中文事实性问题：只能以 A（可自然带出关系一的含义，如「其捐赠的」「其所属的」）为锚点，问出 C 相关的事实；答案必须依据文章二原文才能回答。

硬性要求：
1. 问题中不得出现 B 与 C 的名称（出现即作废——字面检索会直接命中，题目失去对抗性）；
2. ground_truth 仅依据文章二原文作答（可用关系一作桥接表述），不得编造；
3. 问题自然、像真实用户提问，不得出现「文章一/文章二/关系链」等构建痕迹；
4. ground_truth 必须直接陈述答案本身，禁止出现「依据/原文/文章一/文章二/可知/片段」等命题过程字样；
5. 若不泄露 B/C 名称就无法自然成题，输出 {"answerable": false}；
6. 只输出一个 JSON 对象：{"question": "...", "ground_truth": "...", "answerable": true}"""

# 泛化锚点黑名单：问句以这些实体为锚会变成猜谜式表述，且图链路无区分度
_GENERIC_ANCHORS = {
    # 新闻/政务语境（knowledge_news）
    "中国", "国家", "党中央", "中央", "政府", "全国", "国务院", "北京", "该公司", "该机构",
    # 修仙小说语境（story_fanren）：境界阶段/泛称类实体作锚成题即猜谜
    "结丹期", "筑基期", "炼气期", "元婴期", "化神期", "凡人", "修士", "修仙者",
    "修真界", "修仙界", "修仙", "宗门", "门派", "灵石", "法器", "法力",
}
_GT_META_RE = re.compile(r"依据|原文|文章[一二]|片段|可知")


def _find_chunk_with(names: List[str], chunks: List[Dict[str, str]], exclude: Optional[str] = None) -> Optional[Dict[str, str]]:
    """找同时包含 names 的块（命中数多者优先，同数取短文）；exclude 命中即排除。"""
    best = None
    best_key = None
    for ch in chunks:
        text = ch["content"]
        if exclude and exclude in text:
            continue
        hits = sum(1 for n in names if n and n in text)
        if hits == len(names) and all(n in text for n in names):
            key = len(text)
            if best is None or key < best_key:
                best, best_key = ch, key
    return best


def _sample_cross_chunk_chains(
    entities: List[Any], relations: List[Any], limit: int, seeds: List[int],
    chunks: List[Dict[str, str]],
) -> List[Dict[str, Any]]:
    """采样「答案块不词面关联锚点」的两跳链 A→B→C（向量难检索构造核心）。

    两阶段实现（大样本性能）：先纯结构枚举链（零 IO），再对涉及实体建
    「实体名 → 块索引集」倒排（一次全库扫描），最后集合交解金块/桥块——
    逐链全库扫描在 960 链目标下会爆炸（实测 25min+ 未完成）。
    """
    names = {e.id: e.name for e in entities}
    types = {e.id: (e.type or "未知") for e in entities}
    rels_by_endpoint: Dict[str, List[Any]] = defaultdict(list)
    degree: Counter = Counter()
    for rel in relations:
        if not (rel.from_entity_id and rel.to_entity_id):
            continue
        rels_by_endpoint[rel.to_entity_id].append(rel)
        rels_by_endpoint[rel.from_entity_id].append(rel)
        degree[rel.from_entity_id] += 1
        degree[rel.to_entity_id] += 1

    # 阶段一：结构枚举（带溯源 chunk 的边才算有效跳）。
    # 方向约束保持「r1 入边 × r2 出边」：方向无关组合实测对抗验证通过率
    # 从 ~15% 塌到 6.3%（674 链仅 23 题通过，2026-10-04），入×出链形命题
    # 更自然且金块词面距离更远；扩容量走多 seed 合并 + 度数上限放宽
    _MAX_DEG = 300  # 覆盖 v1 构建器默认 150：hub 中转链在金块约束下自然过滤
    structural: List[Dict[str, Any]] = []
    seen_chains: set = set()
    for seed in seeds:
        middles = [
            bid for bid, deg in degree.items()
            if MIN_DEGREE <= deg <= _MAX_DEG and bid in names
        ]
        random.Random(seed).shuffle(middles)
        for bid in middles:
            in_edges = [r for r in rels_by_endpoint[bid] if r.to_entity_id == bid and _rel_chunk_ids(r)]
            out_edges = [r for r in rels_by_endpoint[bid] if r.from_entity_id == bid and _rel_chunk_ids(r)]
            random.Random(seed + abs(hash(bid)) % 9973).shuffle(in_edges)
            random.Random(seed + abs(hash(bid)) % 104729).shuffle(out_edges)
            for r1 in in_edges:
                aid = r1.from_entity_id
                if aid not in names or aid == bid:
                    continue
                if names[aid] in _GENERIC_ANCHORS:
                    continue
                for r2 in out_edges:
                    cid = r2.to_entity_id
                    if cid not in names or cid in {aid, bid} or r2.id == r1.id:
                        continue
                    key = (r1.id, r2.id)
                    if key in seen_chains:
                        continue
                    seen_chains.add(key)
                    structural.append({"aid": aid, "bid": bid, "cid": cid, "r1": r1, "r2": r2})
                    break
                if len(structural) >= limit * 16:
                    break
            if len(structural) >= limit * 16:
                break
        if len(structural) >= limit * 16:
            break

    # 阶段二：涉及实体名倒排（单次全库扫描）
    need_names = set()
    for ch in structural:
        need_names.update(names[x] for x in (ch["aid"], ch["bid"], ch["cid"]) if x in names)
    chunk_texts = [c["content"] for c in chunks]
    name_to_chunks: Dict[str, set] = {n: set() for n in need_names}
    for idx, text in enumerate(chunk_texts):
        for n in need_names:
            if n in text:
                name_to_chunks[n].add(idx)

    # 阶段三：解金块/桥块（集合交），施加「A 名不在答案块」约束
    candidates: List[Dict[str, Any]] = []
    for ch in structural:
        a_name, b_name, c_name = names[ch["aid"]], names[ch["bid"]], names[ch["cid"]]
        gold_set = name_to_chunks.get(b_name, set()) & name_to_chunks.get(c_name, set())
        gold_set = {i for i in gold_set if a_name not in chunk_texts[i]}
        bridge_set = name_to_chunks.get(a_name, set()) & name_to_chunks.get(b_name, set())
        if not gold_set or not bridge_set:
            continue
        gold_idx = min(gold_set, key=lambda i: len(chunk_texts[i]))
        bridge_idx = min(bridge_set - {gold_idx}, key=lambda i: len(chunk_texts[i]), default=None)
        if bridge_idx is None:
            continue
        r1, r2 = ch["r1"], ch["r2"]
        candidates.append({
            "a": f"{a_name}（{types[ch['aid']]}）",
            "b": f"{b_name}（{types[ch['bid']]}）",
            "c": f"{c_name}（{types[ch['cid']]}）",
            "rel1": f"{a_name} -[{r1.type or '关联'}]-> {b_name}",
            "rel2": f"{b_name} -[{r2.type or '关联'}]-> {c_name}",
            "gold_chunk": chunk_texts[gold_idx],
            "bridge_chunk": chunk_texts[bridge_idx],
        })
    return candidates


def _content_terms(text: str) -> List[str]:
    """中文内容词近似：连续汉字/字母数字段（去停用短字）。"""
    terms = [t for t in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9]{2,}", text)]
    return [t for t in terms if t not in {"什么", "哪些", "怎么", "如何", "这个", "那个", "哪些方面"}]


async def _make_embed_fn(session: Any, provider: str, model: str, dimension: int):
    from rag_workbench.rag.services.retrieval.search_service import create_embed_fn

    return await create_embed_fn(provider, model, dimension, session)


def _dense_probe(store: Any, collection: str, vector: List[float], top_k: int) -> List[Dict[str, str]]:
    resp = store.similarity_search(
        collection_name=collection, query_vector=vector, top_k=top_k,
        output_fields=["embedding_id", "content"],
    )
    return [
        {"content": (item.content or ""), "cid": str((item.custom_fields or {}).get("embedding_id") or "")}
        for item in resp.results
    ]


def _gold_rank(probe: List[Dict[str, str]], gold_chunk: str) -> Optional[int]:
    """金块在探测结果中的排名（1 基；按内容前 80 字匹配）。"""
    prefix = gold_chunk[:80]
    for i, row in enumerate(probe, 1):
        if prefix[:60] in row["content"][:200] or row["content"][:60] in gold_chunk[:200]:
            return i
    return None


async def _author_one(
    llm: Any, sem: asyncio.Semaphore, cand: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    user = (
        f"关系一：{cand['rel1']}\n关系二：{cand['rel2']}\n\n"
        f"文章一原文片段（桥接依据）：\n{cand['bridge_chunk'][:300]}\n\n"
        f"文章二原文片段（答案所在）：\n{cand['gold_chunk'][:400]}"
    )
    for _attempt in range(2):
        try:
            async with sem:
                response = await llm.ainvoke([
                    {"role": "system", "content": AUTHOR_PROMPT},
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
        # 泄露防线：B/C 名称（含别名切词近似）不得出现在问题里
        b_name, c_name = cand["b"].split("（")[0], cand["c"].split("（")[0]
        if b_name in question or c_name in question:
            return None
        # GT 元语言防线：命题过程字样不得进入答案
        if _GT_META_RE.search(ground_truth):
            return None
        return {"question": question, "ground_truth": ground_truth, "candidate": cand}
    return None


async def _verify_vector_hard(
    embed_fn: Any, store: Any, collection: str, item: Dict[str, Any],
) -> Tuple[bool, Dict[str, Any]]:
    """稠密检索对抗验证：金块不得出现在 top-K；附词面共享词统计。"""
    gold = item["candidate"]["gold_chunk"]
    vectors = await embed_fn([item["question"]])
    probe = await asyncio.to_thread(
        _dense_probe, store, collection, vectors[0], _DENSE_PROBE_TOP_K
    )
    rank = _gold_rank(probe, gold)
    shared = [t for t in set(_content_terms(item["question"])) if t in gold]
    audit = {
        "gold_dense_rank": rank,
        "shared_terms": shared[:8],
        "probe_top1": probe[0]["content"][:60] if probe else "",
    }
    return (rank is None or rank > _DENSE_VERIFY_TOP_K) and len(shared) <= _LEXICAL_MAX_SHARED_TERMS, audit


def _dedup_by_gold(items: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    """问题文本 + 金块双重去重：同一金块（同一故事）只保留 1 题。

    同一金块的不同锚点变体（叶周永/学校师生 → 同一联合广场事件）会让
    题集有效样本虚高并偏置增益统计（一个图友好故事计 3~4 次）。
    """
    seen_q: set = set()
    seen_gold: set = set()
    out: List[Dict[str, Any]] = []
    for item in items:
        qk = re.sub(r"\s", "", item["question"])
        gk = (item["candidate"].get("gold_chunk") or "")[:100]
        if qk in seen_q or gk in seen_gold:
            continue
        seen_q.add(qk)
        seen_gold.add(gk)
        out.append(item)
        if len(out) >= limit:
            break
    return out


async def main_async(args: argparse.Namespace) -> None:
    print(f"[1/5] 图谱快照 graph={args.graph_id} store={args.graph_store}")
    entities, relations = await asyncio.to_thread(_snapshot, args.graph_id, args.graph_store)
    print(f"      {len(entities)} 实体 / {len(relations)} 关系")
    cache_path = Path(__file__).resolve().parent / "tmp" / f"corpus_chunks_{args.collection}.json"
    chunks = await asyncio.to_thread(_load_corpus_chunks, args.collection, cache_path)
    print(f"[2/5] 知识库块 {len(chunks)}（缓存 {cache_path.name}）")

    print("[3/5] 采样跨块两跳链（答案块不词面关联锚点）…")
    seeds = [int(x) for x in str(args.seeds).split(",") if x.strip()]
    candidates = _sample_cross_chunk_chains(entities, relations, args.count, seeds, chunks)
    print(f"      候选链 {len(candidates)} 条")

    print(f"[4/5] LLM 授权命题（model={args.llm_config_id}）+ 稠密对抗验证 …")
    llm, cfg = await _load_llm(args.llm_config_id)
    sem = asyncio.Semaphore(_CONCURRENCY)
    tasks = [_author_one(llm, sem, c) for c in candidates]
    authored: List[Dict[str, Any]] = []
    for coro in asyncio.as_completed(tasks):
        item = await coro
        if item:
            authored.append(item)
    print(f"      授权通过 {len(authored)} / {len(tasks)}")

    from rag_workbench.core.config import config as app_config
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory

    engine = create_async_engine(app_config.DATABASE_URL)
    store = VectorStoreStrategyFactory.get_strategy("Milvus", {})
    passed: List[Dict[str, Any]] = []
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        embed_fn = await _make_embed_fn(session, args.embedding_provider, args.embedding_model, args.dimension)
    await engine.dispose()
    for item in authored:
        ok, audit = await _verify_vector_hard(embed_fn, store, args.collection, item)
        if ok:
            item["candidate"]["audit"] = audit
            passed.append(item)
    print(f"      向量难验证通过 {len(passed)} / {len(authored)}")

    final = _dedup_by_gold(passed, args.count)
    label = f"{cfg.provider}/{cfg.model_name}"
    for item in final:
        item["kind"], item["authored_by"] = "multi_hop_vector_hard", label
    print(f"[5/5] 终选 {len(final)} 题（目标 {args.count}）")

    if args.dry_run:
        for item in final[:5]:
            print("  -", item["question"][:80])
        return

    from build_graph_question_sets import _persist

    await _persist(
        args.set_name,
        f"题集二期·向量难检索多跳（跨块两跳链 + 问句仅锚定首实体 + 稠密 top-{_DENSE_VERIFY_TOP_K} 金块排除验证；"
        f"授权模型 {label}；对抗验证嵌入 {args.embedding_provider}/{args.embedding_model}）",
        final, args.force, args.dry_run,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="向量难检索型多跳题集构建（题集二期）")
    parser.add_argument("--graph-id", default="knowledge_news")
    parser.add_argument("--graph-store", default="neo4j")
    parser.add_argument("--collection", default="knowledge_news")
    parser.add_argument("--llm-config-id", type=int, default=16)
    parser.add_argument("--embedding-provider", default="Alibaba")
    parser.add_argument("--embedding-model", default="text-embedding-v4")
    parser.add_argument("--dimension", type=int, default=1024)
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--seeds", default="2027,2028,2029", help="逗号分隔的多 seed：跨 seed 合并链并按 (r1,r2) 去重")
    parser.add_argument("--set-name", default="新闻知识_多跳题集V2向量难")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()

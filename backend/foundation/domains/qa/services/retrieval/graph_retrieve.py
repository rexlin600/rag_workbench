"""图检索前置步骤：实体链接 → 受限展开 → 序列化为证据块。

默认关闭（``enable_graph_retrieve=false``）；开启时图块经 must-recall
保送进精排候选池，不做与稠密/稀疏的等权 RRF 第三路。任何失败 fail-open，
图路缺席不影响主链；纯图模式（local/graph）下的失败回退由 qa_service
统一处理（fail-open 到 hybrid）。
"""
from __future__ import annotations

import asyncio
import logging
import math
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from foundation.engine.provider.graph.domain_adapter import GraphDomainAdapter
from foundation.engine.provider.graph.factory import GraphStorageFactory
from foundation.engine.provider.graph.models import Subgraph
from foundation.domains.qa.services.retrieval.search_types import (
    VectorSearchResultItem,
)

logger = logging.getLogger(__name__)

# 候选生成：无分隔中文问句整段匹配几乎链接不到实体，故抽取
# 中文连续段（2~8 字）并对每段生成 2~8 字子串作候选名。链接层
# link_query_entities 在此之上做 name/aliases 精确匹配 + 跨度去重叠选优
# ——候选生成只是候选来源，链接判定由链接层负责。
_NAME_PATTERN = re.compile(r"[\u4e00-\u9fff]{2,}")
_MAX_NAME_SPAN = 8
_MAX_CANDIDATE_NAMES = 96


def extract_entity_candidates(query_text: str) -> List[str]:
    """从检索句抽取候选实体名（子串去重，位置早者优先，最多 96 个）。"""
    candidates: List[str] = []
    seen: set[str] = set()
    for run in _NAME_PATTERN.findall(query_text or ""):
        max_len = min(len(run), _MAX_NAME_SPAN)
        for start in range(0, len(run) - 1):
            for span_len in range(min(max_len, len(run) - start), 1, -1):
                span = run[start : start + span_len]
                if span not in seen:
                    seen.add(span)
                    candidates.append(span)
    return candidates[:_MAX_CANDIDATE_NAMES]


def resolve_graph_id(retrieval_config: Any, kb_snapshot: Optional[Dict[str, Any]]) -> str:
    """图作用域：显式 graph_id > 知识库快照的 collection 标识 > default。"""
    explicit = (getattr(retrieval_config, "graph_id", None) or "").strip()
    if explicit:
        return explicit
    snapshot = kb_snapshot or {}
    return str(
        snapshot.get("collection_name")
        or snapshot.get("collection_id")
        or "default"
    )


_MAX_LINKED_ENTITIES = 8
# 桥接延续边保底席位数：2-hop 桥边（B→C，双端均非链接实体）基础分 0，
# 锚点 1-hop 边多了会在 graph_result_limit 截断中挤掉桥边——多跳问句的
# 答案恰在桥边的 quote/原文里（向量难题集 10 题 CR=0 的根因）
_BRIDGE_SEATS = 6


def link_query_entities(
    adapter: GraphDomainAdapter,
    graph_id: str,
    query_text: str,
    *,
    max_entities: int = _MAX_LINKED_ENTITIES,
) -> Tuple[List[Any], Dict[str, Any]]:
    """问句实体链接：候选名精确匹配为主 + 跨度去重叠选优。

    链接策略：extract_entity_candidates 产出的候选名（无分隔中文问句依赖
    子串爆炸生成）一次性交给 ``link_entities`` 做大小写不敏感精确匹配
    （name/aliases）。命中后按「出现位置早者优先、跨度长者优先」贪心选取
    互不重叠的命中跨度——同一句里「韩立」与包含它的更长实体只保留更长者，
    避免 substring 噪声实体挤占展开配额。

    Returns:
        (选中实体列表, 链接 trace)；未链接到返回 ([], trace)。
    """
    names = extract_entity_candidates(query_text)
    if not names:
        return [], {"strategy": "exact+deoverlap", "candidates": 0, "linked": 0}

    linked = adapter.link_entities(graph_id, names)
    if not linked:
        return [], {
            "strategy": "exact+deoverlap",
            "candidates": len(names),
            "linked": 0,
        }

    lowered = (query_text or "").lower()
    # 每个实体取其在问句中的最佳命中跨度（位置最早、名字最长）。
    # 别名包含匹配的跨度回退：实体经「别名 ⊇ 候选」命中时（如问「天哭」
    # 命中别名「天哭先生」），完整别名不在问句中——改用被包含的候选子串
    # 在问句中的位置作跨度，保证该实体不被丢弃且参与去重叠
    candidate_pool = sorted({n.lower() for n in names if n}, key=len, reverse=True)
    spans: List[Tuple[int, int, int, Any]] = []  # (start, -length, 匹配类, entity)
    matched_variant: Dict[str, str] = {}  # entity_id -> 问句命中的变体/子串
    for ent in linked:
        variants = [str(ent.name or "")] + [str(a) for a in (ent.aliases or []) if a]
        best: Optional[Tuple[int, int]] = None  # (start, length)
        best_variant = ""
        exact_match = False
        for v in variants:
            if not v:
                continue
            idx = lowered.find(v.lower())
            if idx < 0:
                continue
            length = len(v)
            if best is None or idx < best[0] or (idx == best[0] and length > best[1]):
                best = (idx, length)
                best_variant = v
                exact_match = True
        if best is None:
            variant_lows = [v.lower() for v in variants if v]
            for cand in candidate_pool:
                if not any(cand in v for v in variant_lows):
                    continue
                # 包含回退闸门：别名远长于候选（超过 2.5 倍且多出 ≥3 字）视为
                # 泛化短词误命中长别名（问「期间」命中别名「本期业绩预告期间」
                # 这类跨文噪声，向量难题集实测 linked=92 的根因）；G2 的
                # 「天哭 → 天哭先生」（差 2 字）不受影响
                containing = [v for v in variants if cand in v.lower()]
                shortest = min(containing, key=len)
                if len(shortest) > max(len(cand) + 2, 2.5 * len(cand)):
                    continue
                idx = lowered.find(cand)
                if idx >= 0:
                    best = (idx, len(cand))
                    # 包含回退：以包含该候选的最短变体作指代注（更贴近问句称呼）
                    best_variant = shortest
                    break
        if best is not None:
            # 精确（变体原文出现）优先于包含回退：问「印度」时，别名
            # 「印度尼西亚」⊇「印度」的包含命中不得抢占同名精确实体的跨度
            spans.append((best[0], -best[1], 0 if exact_match else 1, ent))
            matched_variant[ent.id] = best_variant

    # 两遍贪心去重叠：先精确命中（变体原文出现在问句），再包含回退补位。
    # 单遍位置贪心会让「别名 ⊇ 泛化词」的包含命中凭早位置挤掉靠后的精确
    # 锚点实体（向量难题集间接指代问句的主要污染路径）
    spans.sort(key=lambda s: (s[0], s[1], s[2]))
    selected: List[Any] = []
    intervals: List[Tuple[int, int]] = []  # 已占用的问句跨度 [start, end)

    def _pick(start: int, length: int, ent: Any) -> bool:
        end = start + length
        if any(start < e and s < end for s, e in intervals):
            return False
        intervals.append((start, end))
        selected.append(ent)
        return True

    for cls in (0, 1):
        for start, neg_len, _cls, ent in spans:
            if _cls == cls and len(selected) < max_entities:
                _pick(start, -neg_len, ent)

    return selected, {
        "strategy": "exact+deoverlap",
        "candidates": len(names),
        "linked": len(linked),
        "matched_variants": matched_variant,
        "selected": [
            {
                "name": e.name,
                "type": getattr(e, "type", ""),
                "id": e.id,
                "matched": matched_variant.get(e.id, e.name),
            }
            for e in selected
        ],
    }


def _relation_score(
    rel: Any, linked_ids: set, query_text: str,
    anchor_priority: Optional[Dict[str, int]] = None,
) -> int:
    """查询感知的关系选择打分（hub 实体 BFS 任意序截断的修复）。

    - 双端都是问句链接实体（实体对直达边）：保送级 +40；
    - 关系谓词命中问句（如问「击杀」、边类型=击杀）：+30；
    - 单端为链接实体（1-hop）：+20；
    - 锚点优先级加分（可选，1~N）：边挂在问句更早跨度的锚点上加分。
      实测教训（2026-10-04，run 156 负结果已回退默认不启用）：mega-hub
      锚点（「印度」类）拿到优先分后其海量边会系统性淹没低优先锚点的
      关键边——仅在小锚点场景手工启用，主链保持等权；
    - 其余（2-hop 上下文）：0。
    对齐 MS local search「只取链接实体直接相关关系 + 相关性排序」口径。
    """
    score = 0
    frm_in = rel.from_entity_id in linked_ids
    to_in = rel.to_entity_id in linked_ids
    if frm_in and to_in:
        score += 40
    elif frm_in or to_in:
        score += 20
    if anchor_priority:
        for endpoint in (rel.from_entity_id, rel.to_entity_id):
            bonus = anchor_priority.get(endpoint)
            if bonus:
                score += bonus
                break
    rel_type = str(rel.type or "")
    if rel_type and rel_type in (query_text or ""):
        score += 30
    return score


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """余弦相似度（纯 Python 实现：桥边候选 ≤ 百级 × 1024 维，开销可忽略）。"""
    if not a or not b or len(a) != len(b):
        return -1.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a <= 0.0 or norm_b <= 0.0:
        return -1.0
    return dot / (norm_a * norm_b)


def fetch_relation_row_vectors(
    store: Any, graph_id: str, rel_ids: List[str],
) -> Dict[str, List[float]]:
    """按关系 id 批量反查图检索索引（{graph_id}_graphrag）的关系行向量。

    查询期只读不嵌：桥边的关系行向量在图谱索引构建期已写入（content =
    「头 -[类型]-> 尾：依据摘要」，quote 摘要是主要语义信号）。集合不存在
    （索引未构建）/ graph_id 非法返回空 dict——调用方据此回退原序。
    """
    if store is None or not rel_ids:
        return {}
    from foundation.domains.graph.services.vector_index import (
        graph_vector_collection_name,
    )

    try:
        collection = graph_vector_collection_name(graph_id)
    except ValueError:
        return {}
    vectors: Dict[str, List[float]] = {}
    for i in range(0, len(rel_ids), 50):
        part = rel_ids[i : i + 50]
        id_list = ", ".join(f'"{r}"' for r in part)
        try:
            resp = store.query_vectors(
                collection,
                page=1,
                page_size=len(part),
                expr=f'ref_type == "relation" and ref_id in [{id_list}]',
                output_fields=["ref_id", "vector"],
            )
        except Exception as e:
            message = str(e).lower()
            if "not exist" in message or "can't find collection" in message:
                return {}
            raise
        for item in getattr(resp, "items", None) or []:
            ref_id = str((item.custom_fields or {}).get("ref_id") or "")
            vec = list(getattr(item, "vector", None) or [])
            if ref_id and vec:
                vectors[ref_id] = vec
    return vectors


def rank_bridge_relations(
    bridge_rels: List[Any],
    query_vector: Sequence[float],
    store: Any,
    graph_id: str,
) -> Tuple[List[Any], Dict[str, Any]]:
    """桥边专查结果按问句相似度排序（查询时嵌入评分选桥）。

    存储层专查是任意序 LIMIT——只保证「有桥边」，不保证「是问句想要的
    那条」：专查候选 40~80 条里问句真正指向的桥边按任意序命中保送席位
    的概率 ≈15%（graph 单模墙 ≈0.3 的根因）。以索引关系行向量与问句
    嵌入的余弦相似度重排，保送席位优先给语义最相关的桥边；无向量行/
    维度不齐的候选沉底并保持原相对序（stable 排序）。

    Returns:
        (排序后列表, trace)；trace.mode=fallback 表示无任何行命中（原序）。
    """
    row_vectors = fetch_relation_row_vectors(
        store, graph_id, [r.id for r in bridge_rels]
    )
    scored: List[Tuple[float, int, Any]] = []
    matched = 0
    for idx, rel in enumerate(bridge_rels):
        row_vec = row_vectors.get(rel.id)
        score = _cosine_similarity(query_vector, row_vec) if row_vec else -1.0
        if row_vec:
            matched += 1
        scored.append((score, idx, rel))
    scored.sort(key=lambda t: (-t[0], t[1]))
    top_score = scored[0][0] if scored and matched else None
    return (
        [rel for _, _, rel in scored],
        {
            "mode": "embed" if matched else "fallback",
            "candidates": len(bridge_rels),
            "matched": matched,
            "top_score": round(top_score, 4) if top_score is not None else None,
        },
    )


def _collect_sync(
    adapter: GraphDomainAdapter,
    graph_id: str,
    query_text: str,
    hops: int,
    limit: int,
    edge_types: Optional[List[str]],
    bridge_query_vector: Optional[Sequence[float]] = None,
    graphrag_store: Any = None,
    bridge_candidate_limit: Optional[int] = None,
) -> Tuple[List[VectorSearchResultItem], Dict[str, Any]]:
    """同步链路：link（去重叠选优）→ 直达边专查 + expand → 查询感知排序 → serialize。

    trace 携带分相耗时 timings（毫秒）：link / expand / serialize。

    直达边保送（hub 实体缺陷修复）：问句链接出的实体对之间的全部边由
    ``pair_edges`` 专查兜底——主角类实体边数上千，BFS 展开按任意序截断
    在 limit 内，问句最想要的「实体对直接关系」反而进不了子图（实测
    韩立 7512 度，「韩立-击杀->墨大夫」在 limit=100 的子图中缺席）。
    """
    t0 = time.perf_counter()
    linked, link_trace = link_query_entities(adapter, graph_id, query_text)
    t_link = time.perf_counter() - t0
    timings: Dict[str, float] = {"link_ms": round(t_link * 1000, 1)}
    if not linked:
        return [], {**link_trace, "timings": timings}

    linked_ids = [e.id for e in linked]
    linked_id_set = set(linked_ids)
    # 链接实体的关联切块（MS local search 的 text units 候选池来源）：
    # 新闻事实型问题的答案不在关系边上，而在实体出现的原文切块里。
    # 不做每实体截断（hub 实体上百源、答案块位置随机，任意截断即丢证据），
    # 总量上限 300 平衡 Milvus expr 长度与检索开销
    entity_chunk_ids: List[str] = []
    seen_cid: set[str] = set()
    for ent in linked:
        for s in ent.sources or []:
            cid = str(s.chunk_id or "")
            if cid and cid not in seen_cid:
                seen_cid.add(cid)
                entity_chunk_ids.append(cid)
        if len(entity_chunk_ids) >= 300:
            break

    # 直达边专查（能力缺失的后端跳过保送，退回纯展开）
    try:
        pair_rels = adapter.pair_relations(graph_id, linked_ids)
    except NotImplementedError:
        pair_rels = []
    # 两跳桥接边专查（同构保送）：BFS 在 mega-hub 中转处被预算截断时，
    # A→B→C 的桥边（答案证据）必须确定性入池——向量难题集 graph 单模
    # CR 0.290 的根因修复（run 162，2026-10-04）
    # 专查候选窗口：评分通道在场时放宽——任意序 LIMIT 40 只覆盖 13/38 题
    # 的金桥（漏斗实测），放宽到 200 覆盖 24/38；排序在更大池内择优，
    # 窗口即召回面。评分关闭时维持 max(limit*2, 40) 现状口径
    bridge_fetch_limit = max(limit * 2, 40)
    if bridge_query_vector is not None and graphrag_store is not None:
        bridge_fetch_limit = max(
            bridge_fetch_limit, int(bridge_candidate_limit or 200)
        )
    try:
        bridge_rels = adapter.bridge_relations(
            graph_id, linked_ids, limit=bridge_fetch_limit
        )
    except NotImplementedError:
        bridge_rels = []
    # 嵌入评分选桥：任意序 LIMIT 的候选按「关系行向量 × 问句嵌入」余弦
    # 相似度重排——保送席位（guaranteed_bridges 按序切前 N）优先给问句
    # 语义最相关的桥边；评分通道缺席/失败 fail-open 回退原序
    bridge_rank_trace: Dict[str, Any] = {}
    if bridge_rels and bridge_query_vector is not None and graphrag_store is not None:
        try:
            bridge_rels, bridge_rank_trace = rank_bridge_relations(
                bridge_rels, bridge_query_vector, graphrag_store, graph_id
            )
        except Exception as e:
            logger.warning("[图检索] 桥边嵌入评分失败（回退原序）: %s", e)
            bridge_rank_trace = {"mode": "error", "error": str(e)}

    t1 = time.perf_counter()
    subgraph = adapter.expand(
        graph_id,
        linked_ids,
        hops=hops,
        edge_types=edge_types,
        limit=max(limit * 5, 50),
    )
    timings["expand_ms"] = round((time.perf_counter() - t1) * 1000, 1)

    # 候选池 = 直达边 ∪ 桥接专查边 ∪ 展开边（按 id 去重，前两者优先入池）
    pool: Dict[str, Any] = {}
    for rel in pair_rels:
        pool[rel.id] = rel
    for rel in bridge_rels:
        pool.setdefault(rel.id, rel)
    for rel in subgraph.relations:
        pool.setdefault(rel.id, rel)
    # 专查桥边保送集合：选取换席时与直达边同级保护
    bridge_query_ids = {rel.id for rel in bridge_rels}

    # 桥接延续边识别：端点在「链接实体的 1-hop 邻居集」且自身双端均非链接
    # 实体——即 A→B→C 链路的 B→C 段。多跳问句的答案证据在此段边上，
    # 但基础分 0，无保底时会被锚点/噪声锚点的大量 1-hop 边(+20)挤出截断
    one_hop_neighbors: set = set()
    for rel in pool.values():
        if rel.from_entity_id in linked_id_set:
            one_hop_neighbors.add(rel.to_entity_id)
        if rel.to_entity_id in linked_id_set:
            one_hop_neighbors.add(rel.from_entity_id)

    def _is_bridge(rel: Any) -> bool:
        return (
            rel.from_entity_id not in linked_id_set
            and rel.to_entity_id not in linked_id_set
            and (rel.from_entity_id in one_hop_neighbors or rel.to_entity_id in one_hop_neighbors)
        )

    # 锚点优先级默认不启用（mega-hub 锚点淹没低优先锚点关键边的负结果，
    # 见 _relation_score 文档）；保留参数与计算供定向场景手工启用
    anchor_priority: Optional[Dict[str, int]] = None

    scored = sorted(
        pool.values(),
        key=lambda r: (-_relation_score(r, linked_id_set, query_text, anchor_priority), r.id),
    )
    pair_ids = {r.id for r in pair_rels}
    # 专查桥边保送：确定性入席，不参与分数竞争——BFS 桥边基础分 0，靠
    # 分数永远竞争不过锚点 1-hop 边。仅保送「真桥边」（双端均非链接实体，
    # 排除 e1-e0-nX 型路径返回的锚点自身 1-hop 边重复占席），席位上限
    # min(_BRIDGE_SEATS, limit//3) 防止小 limit 场景被桥边全占
    guaranteed_bridges = [
        r for r in bridge_rels
        if r.id in pool and r.id not in pair_ids
        and r.from_entity_id not in linked_id_set
        and r.to_entity_id not in linked_id_set
    ][: min(_BRIDGE_SEATS, max(limit // 3, 1))]
    guaranteed_ids = {r.id for r in guaranteed_bridges}
    selected = [
        r for r in scored[:limit] if r.id not in guaranteed_ids
    ][: max(limit - len(guaranteed_bridges), 0)] + guaranteed_bridges
    kept_ids = {r.id for r in selected}
    # 嵌入评分已决出胜者：落选的专查桥边不再经换席通道回流（换席兜底
    # 只服务 BFS 发现、未经评分竞争的桥边），否则评分形同虚设
    bridge_ranked = bridge_rank_trace.get("mode") == "embed"
    bridge_missing = [
        r for r in scored[limit:]
        if _is_bridge(r) and r.id not in kept_ids
        and not (bridge_ranked and r.id in bridge_query_ids and r.id not in guaranteed_ids)
    ]
    if bridge_missing:
        seats = min(len(bridge_missing), _BRIDGE_SEATS)
        # 换出已选尾部中分数最低的非保送边（直达边/专查桥边不换出）
        swap_out = [
            r for r in reversed(selected)
            if r.id not in pair_ids and r.id not in bridge_query_ids
        ][:seats]
        swap_ids = {r.id for r in swap_out}
        selected = [r for r in selected if r.id not in swap_ids]
        selected.extend(bridge_missing[:seats])
    # 选取策略实验记录（2026-10-04，25 题向量难题集，n 小 ±1 题即 ±0.04）：
    # 全局分数截断 CR 0.600（本实现，保留）；锚点加分 0.520、每锚点轮转
    # 配额 0.560（AR/CP 升但 CR/F 降）均回退——微策略差异低于测量噪声，
    # 改进需换代际（存储层路径查询 / 接受图单模定位为 mix 证据供体）

    # 序列化需要的实体：链接实体 + 展开子图实体 + 专查边端点补全
    # （BFS 预算截断时 C 不在子图实体集，serialize_subgraph 会静默丢块）
    ent_map = {e.id: e for e in linked}
    for e in subgraph.entities:
        ent_map.setdefault(e.id, e)
    missing_eps: List[str] = []
    for rel in (*pair_rels, *bridge_rels):
        for eid in (rel.from_entity_id, rel.to_entity_id):
            if eid and eid not in ent_map:
                missing_eps.append(eid)
    if missing_eps:
        for e in adapter.entities_by_ids(graph_id, list(dict.fromkeys(missing_eps))):
            ent_map.setdefault(e.id, e)
    t2 = time.perf_counter()
    blocks = adapter.serialize_subgraph(
        graph_id, Subgraph(entities=list(ent_map.values()), relations=selected)
    )[:limit]
    # 指代注：问句用别名/简称命中而证据块用规范名时（问「天哭」、块写
    # 「黑袍人」），模型无从建立同一性——在规范名首次出现处标注问句称呼
    for ent in linked:
        matched = (link_trace.get("matched_variants") or {}).get(ent.id, "")
        name = ent.name or ""
        if (
            matched
            and matched != name
            and matched.lower() not in name.lower()
            and name.lower() not in matched.lower()
        ):
            for block in blocks:
                if name in block.content:
                    block.content = block.content.replace(
                        name, f"{name}（即问句中的「{matched}」）", 1
                    )
                    break
    timings["serialize_ms"] = round((time.perf_counter() - t2) * 1000, 1)

    items: List[VectorSearchResultItem] = []
    for rank, block in enumerate(blocks, start=1):
        key = block.stable_key or block.chunk_id or str(rank)
        items.append(
            VectorSearchResultItem(
                id=f"graph:{key}",
                content=block.content,
                score=0.0,
                rank=rank,
                custom_fields={
                    "source": "graph",
                    # 保送桥块标记：rerank 后由检索层钉回证据窗口头部——
                    # 桥边块与问句词面无关（向量难构造），相关性排序必然
                    # 把它压到窗口外，保送必须贯穿到最终注入序
                    "guaranteed_bridge": any(
                        rid in guaranteed_ids for rid in (block.relation_ids or [])
                    ),
                    "doc_id": block.doc_id,
                    "chunk_id": block.chunk_id,
                    # 多源证据：块内全部源切块与引文，供富化按源开窗
                    "chunk_ids": list(block.chunk_ids or [block.chunk_id]),
                    "quotes": list(block.quotes or []),
                    "must_recall": True,
                    "entity_ids": block.entity_ids,
                    "relation_ids": block.relation_ids,
                },
            )
        )
    return items, {
        **link_trace,
        "pair_edges": len(pair_rels),
        "bridge_query_edges": len(bridge_rels),
        **({"bridge_rank": bridge_rank_trace} if bridge_rank_trace else {}),
        "candidate_edges": len(pool),
        "entity_chunk_ids": entity_chunk_ids,
        "timings": timings,
    }


async def retrieve_graph_evidence(
    query_text: str,
    retrieval_config: Any,
    kb_snapshot: Optional[Dict[str, Any]] = None,
    adapter: Optional[GraphDomainAdapter] = None,
    *,
    source_store: Any = None,
    source_collection: Optional[str] = None,
    embed_fn: Any = None,
) -> Tuple[List[VectorSearchResultItem], Dict[str, Any]]:
    """执行图检索并返回 (证据块列表, trace)。

    Args:
        query_text: 改写后的检索句。
        retrieval_config: 已解析的 RetrievalConfig（读 enable_graph_retrieve 等开关）。
        kb_snapshot: 会话知识库快照（graph_id 兜底解析用）。
        adapter: 可注入的图适配器（测试用）；缺省按 graph_store 配置创建。
        source_store: 可注入的向量库策略（源文回捞/text units 用；None 跳过）。
        source_collection: 源 chunk 所在集合（文档集合名；缺省回退 graph_id）。
        embed_fn: 问句嵌入通道（text units 语义选取用；None 跳过补充）。

    Returns:
        (items, trace)。开关关闭返回 ``([], {"status": "skipped"})``；
        任何异常 fail-open 返回 ``([], {"status": "error", "error": ...})``。
    """
    if not getattr(retrieval_config, "enable_graph_retrieve", False):
        return [], {"status": "skipped"}

    t_start = time.perf_counter()
    try:
        if adapter is None:
            store_name = getattr(retrieval_config, "graph_store", None) or "neo4j"
            adapter = GraphStorageFactory.get_adapter(store_name, {})
        graph_id = resolve_graph_id(retrieval_config, kb_snapshot)
        hops = int(getattr(retrieval_config, "graph_max_hops", 2) or 2)
        limit = int(getattr(retrieval_config, "graph_result_limit", 20) or 20)
        edge_types = list(
            getattr(retrieval_config, "graph_edge_type_allowlist", None) or []
        )

        # 桥边嵌入评分的问句向量（一次嵌入，text units 补充另有同款通道）；
        # 通道缺席（embed_fn=None）/ 嵌入失败时 _collect_sync 按原序保送
        bridge_query_vector: Optional[List[float]] = None
        if (
            bool(getattr(retrieval_config, "graph_bridge_embed_rank", True))
            and embed_fn is not None
        ):
            try:
                bridge_query_vector = list((await embed_fn([query_text]))[0])
            except Exception as e:
                logger.warning("[图检索] 问句嵌入失败（桥边评分回退原序）: %s", e)

        items, link_trace = await asyncio.to_thread(
            _collect_sync,
            adapter,
            graph_id,
            query_text,
            hops,
            limit,
            edge_types or None,
            bridge_query_vector=bridge_query_vector,
            graphrag_store=source_store,
            bridge_candidate_limit=int(
                getattr(retrieval_config, "graph_bridge_candidate_limit", 200) or 200
            ),
        )
        # ：top-K 图证据块回捞源 chunk 原文拼入（fail-open）
        enrich_trace: Dict[str, Any] = {}
        if items:
            from foundation.domains.qa.services.retrieval.graph_source_enrich import (
                enrich_with_source_text,
            )

            collection = (source_collection or "").strip() or graph_id
            items, enrich_trace = await enrich_with_source_text(
                items, retrieval_config, store=source_store, collection=collection
            )
        # text units 补充（MS local search 口径）——链接实体关联切块按
        # 问句语义相似度选入；已富化切块排除防同文重复
        text_trace: Dict[str, Any] = {}
        text_k = int(getattr(retrieval_config, "graph_text_unit_top_k", 0) or 0)
        entity_cids = list(link_trace.get("entity_chunk_ids") or [])
        if items and text_k > 0 and entity_cids:
            from foundation.domains.qa.services.retrieval.graph_source_enrich import (
                text_unit_supplement,
            )

            enriched = {
                str(cid)
                for it in items
                for cid in ((it.custom_fields or {}).get("chunk_ids") or [])
            } | {
                str((it.custom_fields or {}).get("chunk_id") or "")
                for it in items
                if (it.custom_fields or {}).get("chunk_id")
            }
            candidates = [c for c in entity_cids if c not in enriched]
            text_items, text_trace = await text_unit_supplement(
                query_text, embed_fn, source_store,
                (source_collection or "").strip() or graph_id,
                candidates,
                top_k=text_k,
                max_chars=int(
                    getattr(retrieval_config, "graph_source_enrich_max_chars", 0)
                    or 800
                ),
            )
            items = [*items, *text_items]
        elapsed_ms = round((time.perf_counter() - t_start) * 1000, 1)
        return items, {
            "status": "ok" if items else "no_link",
            "graph_id": graph_id,
            "hops": hops,
            "block_count": len(items),
            "elapsed_ms": elapsed_ms,
            "link": link_trace,
            "source_enrich": enrich_trace,
            "text_units": text_trace,
        }
    except Exception as e:  # fail-open：图路缺席不阻塞主链
        logger.exception("[图检索] fail-open 错误=%s", e)
        return [], {"status": "error", "error": str(e)}

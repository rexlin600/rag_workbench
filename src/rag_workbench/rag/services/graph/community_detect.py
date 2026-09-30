"""Leiden 层次化社区检测（G3，对齐 MS GraphRAG / graspologic 语义）。

主流口径（graspologic ``hierarchical_leiden``）：
- level 0 为全图首划分（最粗层）；成员数 ≥ ``max_cluster_size`` 的社区在
  level+1 递归细分（把该社区隔离为子网重新跑 Leiden），直至全部社区
  < max_cluster_size 或无法再分——层次自顶向下越来越细；
- 模块度型划分（leidenalg ``RBConfigurationVertexPartition``，
  resolution=1 时即模块度）；边权 = 关系观测强度；
- 孤立点（无边实体）不参与社区划分（MS 同款丢弃；孤立实体的检索死角
  由实体描述向量化兜底，非社区职责）。

社区 id 沿用 G1 确定性 ID 风格：``"c" + sha1(level|sorted(member_ids))[:16]``
——同构图重跑 id 稳定，摘要缓存与摘要向量集合可幂等重建。
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import igraph as ig
import leidenalg

from rag_workbench.engine.graph.models import Community, Entity, Relation

logger = logging.getLogger(__name__)

DEFAULT_MAX_CLUSTER_SIZE = 100
DEFAULT_RESOLUTION = 1.0
DEFAULT_SEED = 633416  # graspologic 文档示例同款种子位；任意固定值保证可复现


def community_id(level: int, member_ids: Sequence[str]) -> str:
    base = f"{int(level)}|" + "|".join(sorted(member_ids))
    return "c" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


def _edge_weight(rel: Relation) -> float:
    """关系观测强度：抽取 strength > 来源次数 > 1.0（MS 以共现次数为权重）。"""
    strength = (rel.props or {}).get("strength")
    try:
        if strength is not None and float(strength) > 0:
            return float(strength)
    except (TypeError, ValueError):
        pass
    return max(float(len(rel.sources or [])), 1.0) if getattr(rel, "sources", None) else 1.0


def _build_graph(
    entities: Sequence[Entity], relations: Sequence[Relation]
) -> Tuple[ig.Graph, List[str], List[float]]:
    """实体/关系 → 无向带权 igraph（重边权重合并，孤立点剔除）。"""
    edges: List[Tuple[str, str]] = []
    weights: Dict[Tuple[str, str], float] = {}
    known = {e.id for e in entities}
    for rel in relations:
        src, tgt = rel.from_entity_id, rel.to_entity_id
        if src not in known or tgt not in known or src == tgt:
            continue
        key = (src, tgt) if src <= tgt else (tgt, src)
        weights[key] = weights.get(key, 0.0) + _edge_weight(rel)
        if weights[key] == _edge_weight(rel):  # 首次出现才登记边（避免重边）
            edges.append(key)
    if not edges:
        return ig.Graph(n=0, directed=False), [], []

    involved = sorted({n for pair in edges for n in pair})
    index = {nid: i for i, nid in enumerate(involved)}
    graph = ig.Graph(
        n=len(involved),
        edges=[(index[a], index[b]) for a, b in edges],
        directed=False,
    )
    graph.vs["node_id"] = involved
    graph.es["weight"] = [weights[e] for e in edges]
    return graph, involved, [weights[e] for e in edges]


def hierarchical_leiden(
    entities: Sequence[Entity],
    relations: Sequence[Relation],
    *,
    max_cluster_size: int = DEFAULT_MAX_CLUSTER_SIZE,
    resolution: float = DEFAULT_RESOLUTION,
    seed: int = DEFAULT_SEED,
) -> List[Community]:
    """层次化 Leiden 社区划分，返回全部层级社区（level 0 = 最粗）。

    细分终止条件（graspologic 同款）：社区成员 < max_cluster_size，或
    该社区作为子网已无法再分（划分结果只剩 1 个社区）。
    """
    graph, involved, _ = _build_graph(entities, relations)
    if graph.vcount() == 0:
        logger.info("[社区检测] 无边关系，跳过（孤立实体由描述向量兜底）")
        return []

    out: List[Community] = []

    def _partition(graph: ig.Graph) -> List[List[int]]:
        part = leidenalg.find_partition(
            graph,
            leidenalg.RBConfigurationVertexPartition,
            weights=graph.es["weight"],
            resolution_parameter=resolution,
            seed=seed,
            n_iterations=-1,
        )
        return [list(members) for members in part]

    # BFS 细分队列：(层级, 子图, parent_community_id, 是否根层)。
    # 关键语义：模块度零模型是图相对的——社区在全局可能合并，孤立为子网
    # 后因零模型收缩而分裂，这正是 graspologic 层次细分的驱动力。孤立后
    # 无法再分（单社区）则不产出该层，杜绝与父社区同尺寸的重复节点。
    from collections import deque

    queue: deque = deque([(0, graph, None, True)])
    while queue:
        level, sub, parent_cid, is_root = queue.popleft()
        clusters = _partition(sub)
        if not is_root and len(clusters) <= 1:
            continue
        node_ids: List[str] = list(sub.vs["node_id"])
        for members_idx in clusters:
            member_ids = sorted(node_ids[i] for i in members_idx)
            cid = community_id(level, member_ids)
            out.append(
                Community(
                    id=cid,
                    level=level,
                    parent_id=parent_cid,
                    entity_ids=member_ids,
                )
            )
            # 大社区隔离为子网，level+1 递归细分（graspologic max_cluster_size 语义）
            if len(member_ids) < max_cluster_size or len(clusters) == 1:
                continue
            keep = set(members_idx)
            child = sub.subgraph([i for i in sub.vs.indices if i in keep])
            if child.vcount() < max_cluster_size:
                continue
            queue.append((level + 1, child, cid, False))

    # 层次健全性检核（开发期断言口径，出错早暴露）
    _assert_hierarchy_sane(out, involved)
    logger.info(
        "[社区检测] 实体=%d 参与划分=%d 社区=%d 层级=%s max_cluster_size=%d",
        len(entities), len(involved), len(out),
        {lv: sum(1 for c in out if c.level == lv) for lv in sorted({c.level for c in out})},
        max_cluster_size,
    )
    return out


def _assert_hierarchy_sane(communities: List[Community], involved: List[str]) -> None:
    """检核：① level 0 全覆盖参与实体且互斥；② 深层社区 parent 存在且更小。"""
    if not communities:
        return
    level0 = [c for c in communities if c.level == 0]
    covered = [e for c in level0 for e in c.entity_ids]
    assert len(covered) == len(set(covered)) == len(involved), (
        f"level 0 覆盖不全: covered={len(covered)} unique={len(set(covered))} involved={len(involved)}"
    )
    by_id = {c.id: c for c in communities}
    for c in communities:
        if c.level == 0:
            assert c.parent_id is None
            continue
        parent = by_id.get(c.parent_id or "")
        assert parent is not None, f"社区 {c.id} 的 parent 缺失"
        assert parent.level == c.level - 1, f"社区 {c.id} 层级跳变: parent.level={parent.level}"
        assert set(c.entity_ids) <= set(parent.entity_ids), (
            f"社区 {c.id} 成员越出父社区 {c.parent_id}"
        )
        assert len(c.entity_ids) < len(parent.entity_ids), (
            f"社区 {c.id} 不小于父社区（细分无进展，违反层次语义）"
        )

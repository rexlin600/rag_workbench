"""Leiden 层次化社区检测单测（G3）：语义对齐 graspologic hierarchical_leiden。"""
from typing import List
import pytest

from rag_workbench.engine.graph.models import Community, Entity, Relation, Source
from rag_workbench.rag.services.graph.community_detect import (
    community_id,
    hierarchical_leiden,
)

SRC = Source(doc_id="d1", chunk_id="c1", quote="依据")


def _cluster_pair(n_per: int = 4, cross_weight: float = 1.0):
    """两个稠密簇 + 一条弱跨簇边。"""
    entities = [
        Entity(id=f"e{i}", name=f"实体{i}", type="人物", sources=[SRC]) for i in range(n_per * 2)
    ]
    relations = []
    for base in (0, n_per):
        for i in range(n_per):
            for j in range(i + 1, n_per):
                relations.append(
                    Relation(
                        id=f"r{base}{i}{j}",
                        type="同盟",
                        from_entity_id=f"e{base + i}",
                        to_entity_id=f"e{base + j}",
                        sources=[SRC],
                    )
                )
    relations.append(
        Relation(
            id="rcross",
            type="往来",
            from_entity_id="e0",
            to_entity_id=f"e{n_per}",
            sources=[SRC],
            props={"strength": cross_weight},
        )
    )
    return entities, relations


def test_two_clusters_detected_at_level0():
    entities, relations = _cluster_pair()
    communities = hierarchical_leiden(entities, relations)
    assert communities, "应至少检测出社区"
    level0 = [c for c in communities if c.level == 0]
    assert len(level0) == 2
    # 全覆盖且互斥
    covered = sorted(e for c in level0 for e in c.entity_ids)
    assert covered == sorted(e.id for e in entities)
    # 弱跨簇边不足以合并两簇（Leiden 模块度判定）
    sizes = sorted(len(c.entity_ids) for c in level0)
    assert sizes == [4, 4]


def _three_blocks():
    """A(K4) – B(两个 K4 + 两条 w=2 桥) – C(K4)，A/C 各以单边挂接 B。

    实验验证（igraph/leidenalg）：该结构下全局划分 B 保持 8 节点一体
    （level 0 社区），而 B 孤立为零模型收缩后分裂为两个 K4——层次细分
    的标准形态（graspologic 语义：细分由图相对的模块度零模型驱动）。
    """
    names = (
        [f"a{i}" for i in range(4)]
        + [f"b1_{i}" for i in range(4)]
        + [f"b2_{i}" for i in range(4)]
        + [f"c{i}" for i in range(4)]
    )
    entities = [Entity(id=n, name=n, type="人物", sources=[SRC]) for n in names]
    relations: List[Relation] = []

    def _rel(src: str, tgt: str, weight: float):
        relations.append(
            Relation(
                id=f"r-{src}-{tgt}", type="同盟",
                from_entity_id=src, to_entity_id=tgt,
                sources=[SRC], props={"strength": weight},
            )
        )

    for prefix in ("a", "b1_", "b2_", "c"):
        ids = [f"{prefix}{i}" for i in range(4)]
        for i in range(4):
            for j in range(i + 1, 4):
                _rel(ids[i], ids[j], 1.0)
    # B 内部两半的双桥（w=2 保证全局合并）
    _rel("b1_0", "b2_0", 2.0)
    _rel("b1_1", "b2_1", 2.0)
    # A/C 与 B 的弱挂接
    _rel("a0", "b1_2", 1.0)
    _rel("c0", "b2_2", 1.0)
    return entities, relations


def test_level0_is_coarsest_and_children_subdivide():
    entities, relations = _three_blocks()
    communities = hierarchical_leiden(entities, relations, max_cluster_size=4)
    level0 = {c.id: c for c in communities if c.level == 0}
    assert len(level0) == 3, "全局划分应为 A / B(8) / C 三个社区"
    b0 = next(c for c in level0.values() if len(c.entity_ids) == 8)
    deeper = [c for c in communities if c.level > 0]
    assert deeper, "B(8) ≥ max_cluster_size=4 且孤立可分，应产生细分层"
    for child in deeper:
        assert child.parent_id == b0.id and child.level == 1
        assert set(child.entity_ids) <= set(b0.entity_ids)
        assert len(child.entity_ids) < len(b0.entity_ids)
    # B 孤立后分裂为两个 K4
    halves = [sorted(c.entity_ids) for c in deeper]
    assert any(all(e.startswith("b1_") for e in half) for half in halves)
    assert any(all(e.startswith("b2_") for e in half) for half in halves)


def test_isolated_entities_excluded():
    entities, relations = _cluster_pair()
    isolated = Entity(id="e_iso", name="孤立实体", type="人物", sources=[SRC])
    communities = hierarchical_leiden(entities + [isolated], relations)
    covered = {e for c in communities if c.level == 0 for e in c.entity_ids}
    assert "e_iso" not in covered, "无边实体不参与社区（graspologic 丢弃孤立点）"


def test_empty_and_edgeless_return_empty():
    assert hierarchical_leiden([], []) == []
    only_iso = [Entity(id="e1", name="甲", type="人物", sources=[SRC])]
    assert hierarchical_leiden(only_iso, []) == []


def test_deterministic_community_ids():
    entities, relations = _cluster_pair()
    first = hierarchical_leiden(entities, relations)
    second = hierarchical_leiden(entities, relations)
    assert [c.id for c in first] == [c.id for c in second], "同图重跑 id 必须稳定（缓存/向量幂等前提）"
    # id 含层级与成员：同成员不同层 id 不同
    a = community_id(0, ["e1", "e2"])
    b = community_id(1, ["e1", "e2"])
    assert a != b and a.startswith("c") and len(a) == 17


def test_relation_strength_used_as_weight():
    # 权重决定归属：单条弱跨簇边 → 两社区；稠密跨簇连接（16 条）→ 一社区
    entities, relations = _cluster_pair(cross_weight=1.0)
    assert len([c for c in hierarchical_leiden(entities, relations) if c.level == 0]) == 2

    n = 8
    entities = [Entity(id=f"e{i}", name=f"实体{i}", type="人物", sources=[SRC]) for i in range(n)]
    relations = []
    for base in (0, 4):
        for i in range(4):
            for j in range(i + 1, 4):
                relations.append(
                    Relation(
                        id=f"r{base}{i}{j}", type="同盟",
                        from_entity_id=f"e{base + i}", to_entity_id=f"e{base + j}",
                        sources=[SRC],
                    )
                )
    for i in range(4):
        for j in range(4, 8):
            relations.append(
                Relation(
                    id=f"rx{i}{j}", type="同盟",
                    from_entity_id=f"e{i}", to_entity_id=f"e{j}",
                    sources=[SRC],
                )
            )
    communities = hierarchical_leiden(entities, relations)
    assert len([c for c in communities if c.level == 0]) == 1, "稠密跨簇连接应合并为一社区"


def test_hierarchy_assertion_guards():
    """健全性检核自身的行为：父链缺失/成员越界会 AssertionError。"""
    with pytest.raises(AssertionError):
        from rag_workbench.rag.services.graph.community_detect import _assert_hierarchy_sane
        _assert_hierarchy_sane(
            [
                Community(id="c0", level=0, entity_ids=["a", "b"]),
                Community(id="c1", level=1, parent_id="missing", entity_ids=["a"]),
            ],
            involved=["a", "b"],
        )

"""图检索前置步骤单测：默认关闭 / 实体链接 / fail-open / trace / 延迟埋点。"""
import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from foundation.domains.qa.services.retrieval.graph_retrieve import (
    extract_entity_candidates,
    link_query_entities,
    resolve_graph_id,
    retrieve_graph_evidence,
)
from foundation.engine.provider.graph.domain_adapter import GraphDomainAdapter
from foundation.engine.provider.graph.models import Entity, Relation, Source
from tests.foundation.engine.provider.graph.storage_fake import InMemoryGraphStorage

SRC = Source(doc_id="d1", chunk_id="c1", quote="原文依据")


def _retrieval_config(**overrides):
    base = {
        "enable_graph_retrieve": True,
        "graph_max_hops": 2,
        "graph_result_limit": 20,
        "graph_edge_type_allowlist": [],
        "graph_id": None,
        "graph_store": "neo4j",
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _adapter_with_triangle() -> GraphDomainAdapter:
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities(
        "kb1",
        [
            Entity(id="a", name="张三丰", type="人物", sources=[SRC]),
            Entity(id="b", name="张翠山", type="人物", sources=[SRC]),
        ],
    )
    adapter.upsert_relations(
        "kb1",
        [Relation(id="r1", type="师承", from_entity_id="a", to_entity_id="b", sources=[SRC])],
    )
    return adapter


async def test_disabled_by_default_returns_skipped():
    items, trace = await retrieve_graph_evidence(
        "张三丰的徒弟是谁", _retrieval_config(enable_graph_retrieve=False)
    )
    assert items == []
    assert trace == {"status": "skipped"}


async def test_linked_query_returns_must_recall_items():
    items, trace = await retrieve_graph_evidence(
        "张三丰的徒弟是谁", _retrieval_config(graph_id="kb1"), adapter=_adapter_with_triangle()
    )
    assert trace["status"] == "ok"
    assert len(items) == 1
    item = items[0]
    assert item.id == "graph:r1"
    assert item.custom_fields["source"] == "graph"
    assert item.custom_fields["must_recall"] is True
    assert item.custom_fields["doc_id"] == "d1"
    assert "张三丰 -[师承]-> 张翠山" in item.content


async def test_no_linked_entity_returns_no_link():
    items, trace = await retrieve_graph_evidence(
        "爱因斯坦提出了相对论", _retrieval_config(graph_id="kb1"), adapter=_adapter_with_triangle()
    )
    assert items == []
    assert trace["status"] == "no_link"


async def test_adapter_failure_fails_open():
    broken = MagicMock(spec=GraphDomainAdapter)
    broken.link_entities.side_effect = RuntimeError("neo4j down")
    items, trace = await retrieve_graph_evidence(
        "张三丰的徒弟是谁", _retrieval_config(), adapter=broken
    )
    assert items == []
    assert trace["status"] == "error"
    assert "neo4j down" in trace["error"]


async def test_graph_id_resolution_priority():
    explicit = _retrieval_config(graph_id="g_explicit")
    assert resolve_graph_id(explicit, {"collection_name": "kb_snapshot"}) == "g_explicit"
    assert resolve_graph_id(_retrieval_config(), {"collection_name": "kb_snapshot"}) == "kb_snapshot"
    assert resolve_graph_id(_retrieval_config(), {"collection_id": "cid"}) == "cid"
    assert resolve_graph_id(_retrieval_config(), None) == "default"


async def test_explicit_graph_id_scopes_lookup():
    # 图数据挂在 kb1；显式指定其他作用域应链接不到
    items, trace = await retrieve_graph_evidence(
        "张三丰的徒弟是谁",
        _retrieval_config(graph_id="kb_other"),
        adapter=_adapter_with_triangle(),
    )
    assert items == []
    assert trace["status"] == "no_link"


def test_extract_entity_candidates_dedupes_and_caps():
    candidates = extract_entity_candidates("张三丰的徒弟是谁")
    assert "张三丰" in candidates  # 无分隔中文问句也能抽出实体子串
    assert candidates[0] == "张三丰的徒弟是谁"  # 首位长串优先
    assert len(candidates) == len(set(candidates))
    assert len(candidates) <= 96
    assert extract_entity_candidates("english only text") == []


def test_extract_entity_candidates_early_position_preferred():
    # 长问句中靠前出现的实体名不会被后面的子串挤出名额
    candidates = extract_entity_candidates("武当派结盟了哪些门派以及还和谁有往来")
    assert "武当派" in candidates


def test_extract_entity_candidates_substring_semantics():
    # 重复子串只保留一次；跨段去重
    candidates = extract_entity_candidates("武当派与少林派，武当派在湖北")
    assert candidates.count("武当派") == 1
    assert "少林派" in candidates


def test_result_limit_caps_blocks():
    # 武当派 → 少林派/峨眉派/昆仑派 3 条关系，limit=2 只保留 2 块
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities(
        "kb1",
        [
            Entity(id="wd", name="武当派", type="门派", sources=[SRC]),
            Entity(id="sl", name="少林派", type="门派", sources=[SRC]),
            Entity(id="em", name="峨眉派", type="门派", sources=[SRC]),
            Entity(id="kl", name="昆仑派", type="门派", sources=[SRC]),
        ],
    )
    adapter.upsert_relations(
        "kb1",
        [
            Relation(id=f"r{i}", type="结盟", from_entity_id="wd", to_entity_id=t, sources=[SRC])
            for i, t in enumerate(["sl", "em", "kl"])
        ],
    )
    items, trace = asyncio.run(
        retrieve_graph_evidence(
            "武当派结盟了哪些门派", _retrieval_config(graph_result_limit=2, graph_id="kb1"), adapter=adapter
        )
    )
    assert len(items) == 2
    assert trace["block_count"] == 2


def _adapter_with_entities(graph_id: str, names: list[tuple[str, str, list[str]]]) -> GraphDomainAdapter:
    """按 (id, name, aliases) 批量建实体。"""
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities(
        graph_id,
        [Entity(id=eid, name=name, type="人物", aliases=aliases, sources=[SRC]) for eid, name, aliases in names],
    )
    return adapter


def test_link_deoverlap_prefers_longer_span():
    # 「张三」与「张三丰」都在图中且都能命中：同一起点的重叠跨度只留长者
    adapter = _adapter_with_entities(
        "kb1", [("zs", "张三", []), ("zsf", "张三丰", [])]
    )
    selected, trace = link_query_entities(adapter, "kb1", "张三丰的徒弟是谁")
    assert [e.name for e in selected] == ["张三丰"]
    assert trace["linked"] == 2 and trace["selected"][0]["id"] == "zsf"


def test_link_keeps_non_overlapping_entities():
    adapter = _adapter_with_entities(
        "kb1", [("zsf", "张三丰", []), ("ls", "李四", [])]
    )
    selected, _ = link_query_entities(adapter, "kb1", "张三丰和李四是什么关系")
    assert {e.name for e in selected} == {"张三丰", "李四"}


def test_link_early_position_preferred_under_cap():
    # 配额 2：位置靠前的实体优先占据名额，靠后的被挤出
    names = [("e1", "武当派", []), ("e2", "少林派", []), ("e3", "峨眉派", [])]
    adapter = _adapter_with_entities("kb1", names)
    selected, _ = link_query_entities(
        adapter, "kb1", "武当派少林派峨眉派谁更早成立", max_entities=2
    )
    assert [e.name for e in selected] == ["武当派", "少林派"]


def test_link_matches_via_alias():
    # name 不在问句中，但别名「康熙」在——按别名命中并取别名跨度
    adapter = _adapter_with_entities("kb1", [("xy", "玄烨", ["康熙", "清圣祖"])])
    selected, trace = link_query_entities(adapter, "kb1", "康熙做了什么事")
    assert [e.name for e in selected] == ["玄烨"]
    assert trace["selected"][0]["id"] == "xy"


def test_trace_carries_latency_timings():
    # 总耗时 + link/expand/serialize 分相耗时（毫秒）
    items, trace = asyncio.run(
        retrieve_graph_evidence(
            "张三丰的徒弟是谁",
            _retrieval_config(graph_id="kb1"),
            adapter=_adapter_with_triangle(),
        )
    )
    assert trace["status"] == "ok"
    assert trace["elapsed_ms"] >= 0
    timings = trace["link"]["timings"]
    assert timings["link_ms"] >= 0
    assert timings["expand_ms"] >= 0
    assert timings["serialize_ms"] >= 0


def _hub_adapter() -> GraphDomainAdapter:
    """hub 场景：主角 e0 连 12 个泛化邻居（任职），与 e1 有 击杀/师徒 直达边。"""
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    entities = [Entity(id="e0", name="主角", type="人物", sources=[SRC]),
                Entity(id="e1", name="对手", type="人物", sources=[SRC])]
    entities += [Entity(id=f"n{i}", name=f"邻居{i}", type="人物", sources=[SRC]) for i in range(12)]
    relations = [
        Relation(id="rk", type="击杀", from_entity_id="e0", to_entity_id="e1", sources=[SRC]),
        Relation(id="rs", type="师徒", from_entity_id="e0", to_entity_id="e1", sources=[SRC]),
    ] + [
        Relation(id=f"rn{i}", type="任职", from_entity_id="e0", to_entity_id=f"n{i}", sources=[SRC])
        for i in range(12)
    ]
    adapter.upsert_entities("kb1", entities)
    adapter.upsert_relations("kb1", relations)
    return adapter


async def test_direct_pair_edges_pinned_over_hub_noise():
    """hub 缺陷修复：实体对直达边保送——即使 hub 邻边占满候选，直达边稳居前列。"""
    items, trace = await retrieve_graph_evidence(
        "主角如何击杀对手", _retrieval_config(graph_id="kb1", graph_result_limit=5),
        adapter=_hub_adapter(),
    )
    contents = [i.content.split("\n")[0] for i in items]
    # 直达边（击杀/师徒）应占据前两位；击杀因谓词命中问句排第一
    assert contents[0] == "主角 -[击杀]-> 对手"
    assert contents[1] == "主角 -[师徒]-> 对手"
    assert trace["link"]["pair_edges"] == 2
    # 12 条泛化任职边只能竞争剩余名额
    assert sum(1 for c in contents if "任职" in c) <= 3


async def test_type_predicate_match_ranks_first():
    """谓词命中问句加分：同为直达边时，问句提到的关系类型排最前。"""
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities("kb1", [
        Entity(id="a", name="张三", type="人物", sources=[SRC]),
        Entity(id="b", name="李四", type="人物", sources=[SRC]),
    ])
    adapter.upsert_relations("kb1", [
        Relation(id="r1", type="结盟", from_entity_id="a", to_entity_id="b", sources=[SRC]),
        Relation(id="r2", type="敌对", from_entity_id="a", to_entity_id="b", sources=[SRC]),
    ])
    items, _ = await retrieve_graph_evidence(
        "张三和李四的敌对关系", _retrieval_config(graph_id="kb1"), adapter=adapter
    )
    assert items[0].content.startswith("张三 -[敌对]-> 李四")


async def test_pair_edges_not_duplicated_in_pool():
    """直达边与展开边同 id 去重（池按 id 合并且直达边优先）。"""
    items, trace = await retrieve_graph_evidence(
        "张三丰和徒弟张翠山是什么关系", _retrieval_config(graph_id="kb1"), adapter=_adapter_with_triangle()
    )
    kill_like = [i for i in items if "师承" in i.content]
    assert len(kill_like) == 1  # r1 只出现一次（直达边与展开边按 id 去重）
    assert trace["link"]["pair_edges"] == 1  # 双实体链接 → 直达边专查命中 1 条


async def test_alias_contains_match_links_short_reference():
    """别名包含匹配：问句用简称（天哭），别名为全称（天哭先生）也能链接。"""
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities("kb1", [
        Entity(id="a", name="韩立", type="人物", sources=[SRC]),
        Entity(id="b", name="黑袍人", type="人物", aliases=["天哭先生"], sources=[SRC]),
    ])
    adapter.upsert_relations("kb1", [
        Relation(id="rk", type="击杀", from_entity_id="a", to_entity_id="b", sources=[SRC]),
    ])
    items, trace = await retrieve_graph_evidence(
        "韩立如何击杀天哭", _retrieval_config(graph_id="kb1"), adapter=adapter
    )
    link_trace = trace["link"]
    linked_names = {s["name"] for s in link_trace["selected"]}
    assert linked_names == {"韩立", "黑袍人"}, f"简称应经别名包含命中: {linked_names}"
    assert link_trace["pair_edges"] == 1
    assert any("击杀" in i.content for i in items)


async def test_coreference_annotation_for_alias_linked_entity():
    """指代注：别名包含命中的实体，证据块规范名处标注问句称呼（模型可建立同一性）。"""
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities("kb1", [
        Entity(id="a", name="韩立", type="人物", sources=[SRC]),
        Entity(id="b", name="黑袍人", type="人物", aliases=["天哭先生"], sources=[SRC]),
    ])
    adapter.upsert_relations("kb1", [
        Relation(id="rk", type="击杀", from_entity_id="a", to_entity_id="b", sources=[SRC]),
    ])
    items, trace = await retrieve_graph_evidence(
        "韩立如何击杀天哭", _retrieval_config(graph_id="kb1"), adapter=adapter
    )
    top = items[0].content.replace("\n", " ")
    assert "黑袍人（即问句中的「天哭先生" in top or "黑袍人（即问句中的「天哭」" in top
    # 规范名与问句称呼一致的实体（韩立）不加注
    assert "韩立（即问句" not in top


async def test_source_enrichment_appends_chunk_text():
    """注入 source_store 时 top-K 图证据块拼入源 chunk 原文。"""

    class _FakeSourceStore:
        def get_capabilities(self):
            return SimpleNamespace(fetch_by_doc_id=True)

        def get_vectors_by_doc_ids(self, collection, doc_ids):
            assert collection == "docs_kb1"
            return {
                cid: SimpleNamespace(content=f"源文[{cid}]")
                for cid in doc_ids
                if cid == "c1"
            }

    items, trace = await retrieve_graph_evidence(
        "张三丰的徒弟是谁",
        _retrieval_config(graph_id="kb1", graph_source_enrich=True),
        adapter=_adapter_with_triangle(),
        source_store=_FakeSourceStore(),
        source_collection="docs_kb1",
    )
    assert trace["status"] == "ok"
    assert "源文[c1]" in items[0].content
    assert "原文：" in items[0].content
    assert trace["source_enrich"]["enriched"] == 1
    # 未注入 store → 富化跳过，块保持三元组形态
    items2, trace2 = await retrieve_graph_evidence(
        "张三丰的徒弟是谁",
        _retrieval_config(graph_id="kb1"),
        adapter=_adapter_with_triangle(),
    )
    assert "原文：" not in items2[0].content
    assert trace2["source_enrich"]["status"] == "skipped"


async def test_generic_short_candidate_not_linked_via_long_alias():
    """包含回退闸门：泛化短词（期间）不得经长别名（本期业绩预告期间）误命中。

    向量难题集实测根因：问句「……会谈的那座建筑位于哪座城市？」中的「期间」
    类 2 字泛化候选被无关实体的长别名包含命中，linked 膨胀到 92 个。
    """
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities("kb1", [
        Entity(id="a", name="卢拉", type="人物", sources=[SRC]),
        Entity(id="b", name="业绩预告期间", type="时期", aliases=["本期业绩预告期间"], sources=[SRC]),
    ])
    selected, trace = link_query_entities(adapter, "kb1", "卢拉总统访华期间举行了会谈")
    linked_names = {e.name for e in selected}
    assert "卢拉" in linked_names
    assert "业绩预告期间" not in linked_names, "泛化短词经长别名包含命中的实体应被闸门拦截"


async def test_exact_match_preferred_over_earlier_containment_match():
    """两遍选取：靠后的精确锚点优先于早位置的包含回退命中。"""
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities("kb1", [
        # 精确实体：名字出现在问句靠后位置
        Entity(id="real", name="柳雅欣", type="人物", sources=[SRC]),
        # 包含回退实体：别名「天哭先生」⊇ 候选「天哭」，出现在问句开头
        Entity(id="alias", name="黑袍人", type="人物", aliases=["天哭先生"], sources=[SRC]),
    ])
    selected, trace = link_query_entities(adapter, "kb1", "天哭相关的赛事里，柳雅欣拿了几块金牌")
    names = [e.name for e in selected]
    # 两个都应入选（互不重叠），但精确实体排在包含回退之前
    assert set(names) == {"柳雅欣", "黑袍人"}
    assert names[0] == "柳雅欣", "精确命中应先于包含回退入选"


async def test_bridge_edges_keep_seats_under_hop_crowding():
    """桥接延续边保底席位：锚点 1-hop 噪声边挤满 limit 时，2-hop 桥边仍入选。

    向量难题集 10 题 CR=0 根因：A→B→C 链路的 B→C 桥边基础分 0，锚点
    直连边(+20)占满 graph_result_limit 截断后桥边被淘汰，答案证据丢失。
    """
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    entities = [
        Entity(id="a", name="锚点公司", type="组织", sources=[SRC]),
        Entity(id="b", name="桥接基金会", type="组织", sources=[SRC]),
        Entity(id="c", name="山村教育项目", type="项目", sources=[SRC]),
    ] + [
        Entity(id=f"x{i}", name=f"合作伙伴{i}", type="组织", sources=[SRC])
        for i in range(25)
    ]
    relations = [
        Relation(id="r1", type="捐赠", from_entity_id="a", to_entity_id="b", sources=[SRC]),
        Relation(id="r2", type="资助", from_entity_id="b", to_entity_id="c", sources=[SRC]),
    ] + [
        Relation(id=f"n{i}", type="合作", from_entity_id="a", to_entity_id=f"x{i}", sources=[SRC])
        for i in range(25)
    ]
    adapter.upsert_entities("kb1", entities)
    adapter.upsert_relations("kb1", relations)

    items, trace = await retrieve_graph_evidence(
        "锚点公司捐赠支持的机构后来重点开展了什么工作",
        _retrieval_config(graph_id="kb1", graph_result_limit=20),
        adapter=adapter,
    )
    contents = [i.content for i in items]
    # 桥边（桥接基金会 -[资助]-> 山村教育项目）必须在证据块中
    assert any("山村教育项目" in c and "资助" in c for c in contents), (
        "2-hop 桥边被 1-hop 噪声边挤出截断，多跳答案证据丢失"
    )
    # 桥边入选但不是全部占席：1-hop 高分边仍在
    assert any("合作伙伴" in c for c in contents)


async def test_two_hop_bridge_query_guarantees_path_evidence():
    """两跳桥接边专查保送：锚点 1-hop 洪水 + BFS 截断下，A→B→C 桥边必达。

    mega-hub 中转场景（向量难题集 graph 单模 CR 0.290 根因）：锚点自身有
    30 条直连边占满展开预算，桥边靠 BFS 永远进不了池——专查保送兜底。
    """
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    entities = [
        Entity(id="a", name="锚点公司", type="组织", sources=[SRC]),
        Entity(id="b", name="国家基金", type="组织", sources=[SRC]),
        Entity(id="c", name="山村教育计划", type="项目", sources=[SRC]),
    ] + [
        Entity(id=f"x{i}", name=f"伙伴{i}", type="组织", sources=[SRC]) for i in range(30)
    ]
    relations = [
        Relation(id="r1", type="捐赠", from_entity_id="a", to_entity_id="b", sources=[SRC]),
        Relation(id="r2", type="资助", from_entity_id="b", to_entity_id="c", sources=[SRC]),
    ] + [
        Relation(id=f"n{i}", type="合作", from_entity_id="a", to_entity_id=f"x{i}", sources=[SRC])
        for i in range(30)
    ]
    adapter.upsert_entities("kb1", entities)
    adapter.upsert_relations("kb1", relations)

    # limit=10：1-hop 洪水（30 条 +20 分）远超席位，桥边 r2 基础分 0
    items, trace = await retrieve_graph_evidence(
        "锚点公司捐赠支持的机构后来开展了什么",
        _retrieval_config(graph_id="kb1", graph_result_limit=10),
        adapter=adapter,
    )
    contents = [i.content for i in items]
    assert any("山村教育计划" in c for c in contents), (
        "专查桥边未保送：mega-hub/洪水场景下路径答案证据丢失"
    )
    assert (trace.get("link") or {}).get("bridge_query_edges", 0) >= 1, "桥边专查应透出 trace"


# ── 查询时嵌入评分选桥（P0：替代任意序 LIMIT） ─────────────────────


class _FakeGraphragStore:
    """按 ref_id 返回预置关系行向量的假向量库策略（其余查询回空）。"""

    def __init__(self, row_vectors=None):
        self.row_vectors = row_vectors or {}
        self.queries: list = []

    def query_vectors(self, collection_name, page=1, page_size=20,
                      expr=None, output_fields=None):
        self.queries.append((collection_name, expr))
        items = []
        if expr and "ref_id in [" in expr:
            id_part = expr.split("ref_id in [", 1)[1].split("]", 1)[0]
            for ref_id in (s.strip().strip('"') for s in id_part.split(",")):
                vec = self.row_vectors.get(ref_id)
                if vec is not None:
                    items.append(SimpleNamespace(
                        id=f"row:{ref_id}", content="", vector=list(vec),
                        custom_fields={"ref_id": ref_id},
                    ))
        return SimpleNamespace(items=items, total=len(items), total_pages=1)


def _bridge_rank_graph() -> GraphDomainAdapter:
    """锚点 a 经 b 有两条候选桥边（r2 金桥 / r3 噪声桥）+ 1-hop 噪声边。

    关系插入序 r3 先于 r2：任意序保送（现状）选中的是噪声桥——嵌入评分
    应反转这一结果。
    """
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    entities = [
        Entity(id="a", name="锚点公司", type="组织", sources=[SRC]),
        Entity(id="b", name="桥接基金会", type="组织", sources=[SRC]),
        Entity(id="cg", name="黄金教育项目", type="项目", sources=[SRC]),
        Entity(id="cn", name="噪声贸易项目", type="项目", sources=[SRC]),
    ] + [
        Entity(id=f"x{i}", name=f"伙伴{i}", type="组织", sources=[SRC])
        for i in range(5)
    ]
    relations = [
        Relation(id="r1", type="捐赠", from_entity_id="a", to_entity_id="b", sources=[SRC]),
        # 任意序在前：无评分时占掉唯一保送席位
        Relation(id="r3", type="合作", from_entity_id="b", to_entity_id="cn", sources=[SRC]),
        Relation(id="r2", type="资助", from_entity_id="b", to_entity_id="cg", sources=[SRC]),
    ] + [
        Relation(id=f"n{i}", type="合作", from_entity_id="a", to_entity_id=f"x{i}", sources=[SRC])
        for i in range(5)
    ]
    adapter.upsert_entities("kb1", entities)
    adapter.upsert_relations("kb1", relations)
    return adapter


async def _fake_embed(texts):
    return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


async def test_bridge_embed_rank_selects_similar_bridge_over_arbitrary_order():
    """嵌入评分选桥：问句语义最近的金桥优先占保送席位，噪声桥出局。"""
    store = _FakeGraphragStore({
        "r2": [0.9, 0.1, 0.0, 0.0],   # 与问句向量近（cos≈0.994）
        "r3": [0.0, 1.0, 0.0, 0.0],   # 正交（cos=0）
    })
    # limit=3 → 保送席位 min(_BRIDGE_SEATS, 3//3)=1，评分定胜负
    items, trace = await retrieve_graph_evidence(
        "锚点公司捐赠支持的机构后来重点开展了什么工作",
        _retrieval_config(
            graph_id="kb1", graph_result_limit=3,
            graph_source_enrich=False, graph_text_unit_top_k=0,
        ),
        adapter=_bridge_rank_graph(),
        source_store=store,
        embed_fn=_fake_embed,
    )
    contents = [i.content for i in items]
    assert any("黄金教育项目" in c for c in contents), "评分最高的金桥未占保送席位"
    assert not any("噪声贸易项目" in c for c in contents), (
        "评分落选的专查桥边经换席通道回流，评分未生效"
    )
    bridge_rank = (trace.get("link") or {}).get("bridge_rank") or {}
    assert bridge_rank.get("mode") == "embed"
    assert bridge_rank.get("matched") == 2
    assert bridge_rank.get("top_score", 0) > 0.9
    # 反查落在图检索索引集合（{graph_id}_graphrag 的 relation 行）
    assert store.queries and store.queries[0][0] == "kb1_graphrag"
    assert 'ref_type == "relation"' in store.queries[0][1]


async def test_bridge_embed_rank_fallback_keeps_original_order():
    """索引行缺失（索引未构建）时 fail-open 回退原序，不报错不阻塞。"""
    store = _FakeGraphragStore()  # 无行命中 → fallback
    items, trace = await retrieve_graph_evidence(
        "锚点公司捐赠支持的机构后来重点开展了什么工作",
        _retrieval_config(
            graph_id="kb1", graph_result_limit=3,
            graph_source_enrich=False, graph_text_unit_top_k=0,
        ),
        adapter=_bridge_rank_graph(),
        source_store=store,
        embed_fn=_fake_embed,
    )
    assert trace["status"] == "ok"
    bridge_rank = (trace.get("link") or {}).get("bridge_rank") or {}
    assert bridge_rank.get("mode") == "fallback"
    assert bridge_rank.get("matched") == 0


async def test_bridge_embed_rank_disabled_skips_embedding():
    """开关关闭：不做问句嵌入，不反查索引（任意序现状行为）。"""
    calls = {"embed": 0}

    async def _counting_embed(texts):
        calls["embed"] += 1
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    store = _FakeGraphragStore({"r2": [1.0, 0.0, 0.0, 0.0]})
    items, trace = await retrieve_graph_evidence(
        "锚点公司捐赠支持的机构后来重点开展了什么工作",
        _retrieval_config(
            graph_id="kb1", graph_result_limit=3, graph_bridge_embed_rank=False,
            graph_source_enrich=False, graph_text_unit_top_k=0,
        ),
        adapter=_bridge_rank_graph(),
        source_store=store,
        embed_fn=_counting_embed,
    )
    assert calls["embed"] == 0, "开关关闭不应触发问句嵌入"
    assert not store.queries, "开关关闭不应反查图检索索引"
    assert "bridge_rank" not in (trace.get("link") or {})


async def test_bridge_embed_rank_no_channels_keeps_arbitrary_order():
    """嵌入通道/向量库缺席（如知识库无嵌入配置）：任意序现状行为不回归。"""
    items, trace = await retrieve_graph_evidence(
        "锚点公司捐赠支持的机构后来重点开展了什么工作",
        _retrieval_config(
            graph_id="kb1", graph_result_limit=3,
            graph_source_enrich=False, graph_text_unit_top_k=0,
        ),
        adapter=_bridge_rank_graph(),
    )
    assert trace["status"] == "ok"
    contents = [i.content for i in items]
    # 任意序：r3 在前占席位；换席兜底可再捞回 r2（现状行为）
    assert any("噪声贸易项目" in c or "黄金教育项目" in c for c in contents)


def test_rank_bridge_relations_partial_rows_sink_to_tail():
    """部分关系无索引行：命中行按相似度降序，未命中沉底保持原相对序。"""
    from foundation.domains.qa.services.retrieval.graph_retrieve import (
        rank_bridge_relations,
    )

    rels = [
        Relation(id="ra", type="合作", from_entity_id="b", to_entity_id="cn", sources=[SRC]),
        Relation(id="rb", type="资助", from_entity_id="b", to_entity_id="cg", sources=[SRC]),
        Relation(id="rc", type="投资", from_entity_id="b", to_entity_id="cx", sources=[SRC]),
    ]
    store = _FakeGraphragStore({
        "ra": [0.0, 1.0, 0.0],   # cos 0
        "rb": [1.0, 0.0, 0.0],   # cos 1 → 最优
        # rc 无行 → 沉底
    })
    ranked, rank_trace = rank_bridge_relations(rels, [1.0, 0.0, 0.0], store, "kb1")
    assert [r.id for r in ranked] == ["rb", "ra", "rc"]
    assert rank_trace == {
        "mode": "embed", "candidates": 3, "matched": 2, "top_score": 1.0,
    }


def test_cosine_similarity_basics():
    from foundation.domains.qa.services.retrieval.graph_retrieve import (
        _cosine_similarity,
    )

    assert _cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert _cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert _cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)
    assert _cosine_similarity([1.0, 0.0], [1.0, 0.0, 0.0]) == -1.0  # 维度不齐
    assert _cosine_similarity([], []) == -1.0

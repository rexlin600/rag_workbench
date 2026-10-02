"""检索模式路由器（规划器路由）单测：门控 / 规则命中 / fail-open 语义。"""
from types import SimpleNamespace

from rag_workbench.rag.graph.pipeline_steps import build_mode_context
from rag_workbench.rag.services.retrieval.mode_router import route_retrieval_mode


def _routing(enabled: bool = True):
    return SimpleNamespace(enabled=enabled)


class TestRouteRetrievalMode:
    def test_disabled_returns_none(self):
        assert route_retrieval_mode("总结一下主要主题", _routing(enabled=False)) is None

    def test_no_config_returns_none(self):
        assert route_retrieval_mode("总结一下主要主题", None) is None

    def test_macro_question_routes_global(self):
        """宏观/全局题（计划风险表「宏观用小样本约束」样例）→ global。"""
        for question in (
            "这个知识库主要涉及哪些主题？",
            "总结一下近期行业的发展趋势",
            "请概述这批新闻的整体情况",
        ):
            route = route_retrieval_mode(question, _routing())
            assert route is not None and route.mode == "global", question
            assert route.rule == "macro_summary"

    def test_relational_question_routes_graph(self):
        """关系/多跳题（计划风险表「多跳用小样本约束」样例）→ graph。"""
        for question in (
            "韩立和墨大夫之间有什么关系？",
            "这次政策调整为什么导致了市场波动？",
            "两家公司是如何互相影响的？",
        ):
            route = route_retrieval_mode(question, _routing())
            assert route is not None and route.mode == "graph", question
            assert route.rule == "relational_multihop"

    def test_plain_factoid_not_routed(self):
        """普通单跳事实题不路由——跟随编排默认 hybrid（v2 基线口径）。"""
        for question in (
            "本次发布会的主办单位是谁？",
            "项目中标金额是多少？",
        ):
            assert route_retrieval_mode(question, _routing()) is None

    def test_empty_question_returns_none(self):
        assert route_retrieval_mode("", _routing()) is None
        assert route_retrieval_mode("   ", _routing()) is None

    def test_macro_signal_wins_over_relational(self):
        """两类信号同时命中时宏观优先（语料面优先于关系面）。"""
        route = route_retrieval_mode("总结一下这些公司之间的合作趋势", _routing())
        assert route is not None and route.mode == "global"


class TestRouteShrinkIntegration:
    def test_routed_mode_shrinks_without_graph_products(self):
        """路由值走同一套可用性收缩：图产物缺失时自动 fail-open 回 hybrid。"""
        from types import SimpleNamespace as NS

        retrieval = NS()
        route = route_retrieval_mode("韩立和墨大夫之间有什么关系？", _routing())
        assert route is not None
        mode_ctx = build_mode_context(
            route.mode, retrieval, graph_paths_available=set()
        )
        assert mode_ctx["requested_mode"] == "graph"
        assert mode_ctx["effective_mode"] == "hybrid"
        assert mode_ctx["shrink_reasons"]

"""Snake-wrap VueFlow layout for the RAG graph dialog."""

from rag_workbench.rag.graph.flow_layout import (
    NODE_H,
    NODE_W,
    build_flow_data,
    _compute_layout,
)


def _group_map():
    groups, _positions = _compute_layout()
    return {g["id"]: g for g in groups}


class TestSnakeWrapLayout:
    def test_stages_follow_three_column_snake(self):
        groups = _group_map()

        assert groups["S1"]["position"]["y"] == groups["S2"]["position"]["y"] == groups["S3"]["position"]["y"]
        assert groups["S4"]["position"]["y"] > groups["S3"]["position"]["y"]
        assert groups["S6"]["position"]["y"] > groups["S5"]["position"]["y"]
        s4_bottom = groups["S4"]["position"]["y"] + groups["S4"]["size"]["height"]
        s5_bottom = groups["S5"]["position"]["y"] + groups["S5"]["size"]["height"]
        assert abs(s4_bottom - s5_bottom) <= 1

        assert groups["S1"]["position"]["x"] == groups["S5"]["position"]["x"]
        assert groups["S3"]["position"]["x"] == groups["S4"]["position"]["x"] == groups["S6"]["position"]["x"]
        assert groups["S3"]["position"]["x"] > groups["S2"]["position"]["x"] > groups["S1"]["position"]["x"]

    def test_retrieval_backbone_is_linear_top_down(self):
        groups, positions = _compute_layout()
        s4 = next(g for g in groups if g["id"] == "S4")
        assert s4["size"]["width"] >= 2 * NODE_W

        assert positions["vector_retrieve"]["y"] == positions["bm25_retrieve"]["y"]
        assert positions["vector_retrieve"]["y"] == positions["graph_retrieve"]["y"]
        assert positions["vector_retrieve"]["x"] < positions["bm25_retrieve"]["x"] < positions["graph_retrieve"]["x"]
        assert positions["vector_retrieve"]["y"] < positions["merge_results"]["y"]
        assert positions["merge_results"]["y"] < positions["rerank"]["y"] < positions["top_k_filter"]["y"]
        assert positions["top_k_filter"]["y"] < positions["inject_parent"]["y"] < positions["web_search_retrieve"]["y"]
        # 三路时 merge 居中（与稀疏同列），左右侧路汇入
        assert positions["bm25_retrieve"]["x"] == positions["merge_results"]["x"]
        assert positions["merge_results"]["x"] == positions["rerank"]["x"]
        assert positions["rerank"]["x"] == positions["top_k_filter"]["x"]
        assert positions["top_k_filter"]["x"] == positions["inject_parent"]["x"]
        assert positions["inject_parent"]["x"] == positions["web_search_retrieve"]["x"]
        assert positions["early_return"]["y"] - positions["classify_intent"]["y"] > NODE_H + 50

    def test_canvas_is_compact_enough_for_the_dialog(self):
        groups, positions = _compute_layout()
        min_x = min(p["x"] for p in positions.values())
        max_x = max(p["x"] + NODE_W for p in positions.values())
        max_y = max(
            g["position"]["y"] + g["size"]["height"] for g in groups
        )
        width = max_x - min_x
        height = max_y - min(p["y"] for p in positions.values())
        assert width < 2000
        assert height < 1300

    def test_build_flow_data_keeps_core_nodes_and_aligned_routes(self):
        data = build_flow_data()
        node_ids = {n["id"] for n in data["nodes"]}
        assert {"__start__", "rewrite_query", "vector_retrieve", "complete", "__end__", "session_summary"} <= node_ids
        assert "intent_gate" not in node_ids

        edge_handles = {
            (e["source"], e["target"]): (e.get("sourceHandle"), e.get("targetHandle"))
            for e in data["edges"]
        }
        by_pair = {(e["source"], e["target"]): e for e in data["edges"]}
        assert all(e["type"] == "ragEdge" for e in data["edges"])
        assert by_pair[("__start__", "resolve_config")]["data"]["route"] == "h"
        assert by_pair[("resolve_config", "classify_intent")]["data"]["route"] == "h"
        assert by_pair[("classify_intent", "preload_memory")]["data"]["route"] == "h"
        assert by_pair[("web_search_retrieve", "complete")]["data"]["route"] == "h"
        assert by_pair[("complete", "__end__")]["data"]["route"] == "h"
        assert by_pair[("merge_results", "rerank")]["data"]["route"] == "v"
        assert by_pair[("top_k_filter", "inject_parent")]["data"]["route"] == "v"
        assert by_pair[("inject_parent", "web_search_retrieve")]["data"]["route"] == "v"
        assert by_pair[("rerank", "top_k_filter")]["data"]["route"] == "v"
        assert by_pair[("rewrite_query", "vector_retrieve")]["data"]["route"] == "v"
        assert by_pair[("rewrite_query", "bm25_retrieve")]["data"]["route"] == "step"
        assert by_pair[("rewrite_query", "graph_retrieve")]["data"]["route"] == "step"
        assert by_pair[("bm25_retrieve", "merge_results")]["data"]["route"] == "v"
        assert by_pair[("vector_retrieve", "merge_results")]["data"]["route"] == "ell"
        assert by_pair[("graph_retrieve", "merge_results")]["data"]["route"] == "ell"
        assert by_pair[("early_return", "__end__")]["data"]["route"] == "hook"
        assert by_pair[("classify_intent", "early_return")]["data"].get("dashed") is True
        assert by_pair[("classify_intent", "preload_memory")]["data"].get("dashed") is True
        assert by_pair[("early_return", "__end__")]["data"].get("dashed") is True
        assert by_pair[("rewrite_query", "bm25_retrieve")]["data"].get("dashed") is True
        assert by_pair[("bm25_retrieve", "merge_results")]["data"].get("dashed") is True
        assert by_pair[("rewrite_query", "graph_retrieve")]["data"].get("dashed") is True
        assert by_pair[("graph_retrieve", "merge_results")]["data"].get("dashed") is True
        assert by_pair[("rewrite_query", "vector_retrieve")]["data"].get("dashed") is not True
        assert by_pair[("vector_retrieve", "merge_results")]["data"].get("dashed") is not True
        assert edge_handles[("rewrite_query", "vector_retrieve")] == ("s-bottom", "t-top")
        assert edge_handles[("bm25_retrieve", "merge_results")] == ("s-bottom", "t-top")
        assert edge_handles[("vector_retrieve", "merge_results")] == ("s-bottom", "t-left")
        assert edge_handles[("graph_retrieve", "merge_results")] == ("s-bottom", "t-right")
        assert edge_handles[("merge_results", "rerank")] == ("s-bottom", "t-top")
        assert edge_handles[("top_k_filter", "inject_parent")] == ("s-bottom", "t-top")
        assert edge_handles[("inject_parent", "web_search_retrieve")] == ("s-bottom", "t-top")
        assert edge_handles[("early_return", "__end__")] == ("s-bottom", "t-top")
        assert edge_handles[("complete", "__end__")] == ("s-left", "t-right")
        assert edge_handles[("web_search_retrieve", "complete")] == ("s-left", "t-right")

    def test_backbone_has_no_skip_or_async_edges(self):
        data = build_flow_data()
        pairs = {(e["source"], e["target"]) for e in data["edges"]}
        assert ("vector_retrieve", "bm25_retrieve") not in pairs
        assert ("top_k_filter", "complete") not in pairs
        assert ("inject_parent", "complete") not in pairs
        assert ("__end__", "session_summary") not in pairs
        assert ("rewrite_query", "bm25_retrieve") in pairs
        assert ("inject_parent", "web_search_retrieve") in pairs

    def test_generate_aligns_horizontally_with_web_fallback(self):
        _, positions = _compute_layout()
        assert positions["complete"]["y"] == positions["web_search_retrieve"]["y"]
        assert positions["__end__"]["y"] == positions["complete"]["y"]
        assert positions["__end__"]["x"] < positions["complete"]["x"] < positions["web_search_retrieve"]["x"]
        assert positions["__end__"]["x"] == positions["__start__"]["x"]

    def test_hybrid_recall_uses_two_path_labels(self):
        data = build_flow_data()
        by_id = {n["id"]: n for n in data["nodes"]}
        by_pair = {(e["source"], e["target"]): e for e in data["edges"]}

        assert by_id["vector_retrieve"]["data"]["label"] == "稠密检索"
        assert by_id["bm25_retrieve"]["data"]["label"] == "稀疏检索"
        assert by_id["graph_retrieve"]["data"]["label"] == "图检索"
        assert by_pair[("vector_retrieve", "merge_results")]["label"] == "稠密"
        assert by_pair[("bm25_retrieve", "merge_results")]["label"] == "稀疏"
        assert by_pair[("graph_retrieve", "merge_results")]["label"] == "图"

    def test_dual_path_keeps_merge_under_dense(self):
        """关闭图检索时拓扑仍保留图节点（灰显），三路居中汇合不变。"""
        _, positions = _compute_layout({"graph_retrieve": False})
        assert "graph_retrieve" in positions
        assert positions["bm25_retrieve"]["x"] == positions["merge_results"]["x"]
        data = build_flow_data({"graph_retrieve": False})
        by_id = {n["id"]: n for n in data["nodes"]}
        by_pair = {(e["source"], e["target"]): e for e in data["edges"]}
        assert by_id["graph_retrieve"]["data"]["status"] == "disabled"
        assert ("rewrite_query", "graph_retrieve") in by_pair
        assert by_pair[("rewrite_query", "graph_retrieve")]["data"].get("dashed") is True
        assert by_pair[("bm25_retrieve", "merge_results")]["data"]["route"] == "v"
        assert by_pair[("vector_retrieve", "merge_results")]["data"]["route"] == "ell"
        assert by_pair[("graph_retrieve", "merge_results")]["data"]["route"] == "ell"

    def test_only_intent_fork_and_recall_paths_keep_edge_labels(self):
        data = build_flow_data()
        by_pair = {(e["source"], e["target"]): e for e in data["edges"]}

        assert "label" not in by_pair[("merge_results", "rerank")]
        assert "label" not in by_pair[("top_k_filter", "inject_parent")]
        assert "label" not in by_pair[("rewrite_query", "vector_retrieve")]
        assert by_pair[("classify_intent", "preload_memory")]["label"] == "知识库问答"
        assert by_pair[("classify_intent", "early_return")]["label"] == "提前返回"
        assert by_pair[("vector_retrieve", "merge_results")]["label"] == "稠密"
        assert by_pair[("bm25_retrieve", "merge_results")]["label"] == "稀疏"
        assert by_pair[("graph_retrieve", "merge_results")]["label"] == "图"

    def test_labeled_edges_use_small_markers(self):
        data = build_flow_data()
        labeled = [e for e in data["edges"] if e.get("label")]
        assert labeled
        for edge in labeled:
            marker = edge["markerEnd"]
            assert marker["width"] == marker["height"]
            assert marker["width"] <= 12
            assert marker["type"] == "arrow"

    def test_disabled_nodes_are_omitted_and_edges_rewire(self):
        data = build_flow_data({
            "bm25_retrieve": False,
            "graph_retrieve": False,
            "rerank": False,
            "inject_parent": False,
            "web_search_retrieve": False,
            "session_summary": False,
            "memory_extract": False,
        })
        node_ids = {n["id"] for n in data["nodes"]}
        group_ids = {g["id"] for g in data["groups"]}
        pairs = {(e["source"], e["target"]) for e in data["edges"]}
        by_id = {n["id"]: n for n in data["nodes"]}

        # 召回三路骨架始终保留（未启用灰显）；精排/父块/Web/异步仍可省略
        assert "bm25_retrieve" in node_ids
        assert "graph_retrieve" in node_ids
        assert by_id["bm25_retrieve"]["data"]["status"] == "disabled"
        assert by_id["graph_retrieve"]["data"]["status"] == "disabled"
        assert "rerank" not in node_ids
        assert "inject_parent" not in node_ids
        assert "web_search_retrieve" not in node_ids
        assert "session_summary" not in node_ids
        assert "S6" not in group_ids
        assert ("rewrite_query", "bm25_retrieve") in pairs
        assert ("rewrite_query", "graph_retrieve") in pairs
        assert ("rewrite_query", "vector_retrieve") in pairs
        assert by_id["vector_retrieve"]["data"]["status"] == "active"
        assert ("merge_results", "top_k_filter") in pairs
        assert ("top_k_filter", "complete") in pairs
        assert ("complete", "__end__") in pairs

        positions = {n["id"]: n["position"] for n in data["nodes"]}
        assert positions["complete"]["y"] == positions["top_k_filter"]["y"]

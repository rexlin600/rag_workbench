from rag_workbench.rag.graph.graph import build_node_params, get_rag_graph_mermaid


class TestBuildNodeParamsRetrieve:
    def test_dense_only_shows_similarity_threshold(self):
        params = build_node_params({
            "retrieval_config": {
                "enable_hybrid_search": False,
                "retrieve_n": 200,
                "similarity_threshold": 0.4,
                "rerank_top_n": 5,
                "top_k": 5,
                "rerank_threshold": 0.55,
            }
        })
        assert params["vector_retrieve"]["params"] == "retrieve_n=200, threshold=0.4"
        assert params["merge_results"]["params"] == "直通"
        assert params["rerank"]["params"] == "top_k=5, threshold=0.55"

    def test_hybrid_omits_thresholds_and_shows_rrf_window(self):
        params = build_node_params({
            "retrieval_config": {
                "enable_hybrid_search": True,
                "retrieve_n": 200,
                "similarity_threshold": 0.4,
                "rerank_top_n": 5,
                "top_k": 5,
                "rerank_threshold": 0.55,
            }
        })
        assert params["vector_retrieve"]["params"] == "稠密全库 · retrieve_n=200"
        assert params["bm25_retrieve"]["params"] == "稀疏全库 · retrieve_n=200"
        assert params["merge_results"]["params"] == "RRF · 窗口=200"
        assert params["rerank"]["params"] == "top_k=5 · 无阈值"

    def test_mermaid_uses_sparse_dense_titles(self):
        mermaid = get_rag_graph_mermaid()
        assert "稠密检索" in mermaid
        assert "稀疏检索" in mermaid
        assert "BM25检索" not in mermaid
        assert "-->|稠密|" in mermaid
        assert "-->|稀疏|" in mermaid


class TestBuildNodeParamsComplete:
    def test_complete_subtitle_when_stm_enabled(self):
        params = build_node_params({
            "memory_config": {
                "stm_enabled": True,
                "stm_tail_turns": 3,
            }
        })
        assert params["complete"]["params"] == "STM=最近3轮"

    def test_complete_subtitle_uses_legacy_enabled(self):
        params = build_node_params({
            "memory_config": {
                "enabled": True,
                "related_top_n": 5,
            }
        })
        assert params["complete"]["params"] == "STM=最近5轮"

    def test_complete_subtitle_uses_legacy_inject(self):
        params = build_node_params({
            "memory_config": {
                "inject_enabled": True,
                "related_top_n": 3,
            }
        })
        assert params["complete"]["params"] == "STM=最近3轮"

    def test_complete_omits_subtitle_when_stm_disabled(self):
        params = build_node_params({
            "memory_config": {
                "stm_enabled": False,
                "inject_enabled": False,
                "rewrite_context_enabled": True,
                "related_top_n": 3,
            }
        })
        assert "complete" not in params

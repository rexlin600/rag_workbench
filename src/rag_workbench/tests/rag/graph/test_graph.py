from rag_workbench.rag.graph.graph import build_node_params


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

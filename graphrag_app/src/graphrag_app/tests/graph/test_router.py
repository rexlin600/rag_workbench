

class TestRouteIntent:
    def test_chitchat_returns_early_return(self):
        from graphrag_app.graph.router import route_intent
        state = {"intent": "chitchat"}
        assert route_intent(state) == "early_return"

    def test_out_of_scope_returns_early_return(self):
        from graphrag_app.graph.router import route_intent
        state = {"intent": "out_of_scope"}
        assert route_intent(state) == "early_return"

    def test_rag_intent_returns_continue(self):
        from graphrag_app.graph.router import route_intent
        state = {"intent": "rag"}
        assert route_intent(state) == "continue"

    def test_none_intent_returns_continue(self):
        from graphrag_app.graph.router import route_intent
        state = {"intent": None}
        assert route_intent(state) == "continue"

    def test_unknown_intent_returns_continue(self):
        from graphrag_app.graph.router import route_intent
        state = {"intent": "general_knowledge"}
        assert route_intent(state) == "continue"

    def test_missing_intent_returns_continue(self):
        from graphrag_app.graph.router import route_intent
        state = {}
        assert route_intent(state) == "continue"


class TestRouteAfterMemory:
    def test_rewrite_applied_true_skip_rewrite(self):
        from graphrag_app.graph.router import route_after_memory
        state = {"rewrite_applied": True}
        assert route_after_memory(state) == "skip_rewrite"

    def test_rewrite_applied_false_skip_rewrite(self):
        from graphrag_app.graph.router import route_after_memory
        state = {"rewrite_applied": False}
        assert route_after_memory(state) == "skip_rewrite"

    def test_rewrite_applied_none_standalone_rewrite(self):
        from graphrag_app.graph.router import route_after_memory
        state = {"rewrite_applied": None}
        assert route_after_memory(state) == "standalone_rewrite"

    def test_rewrite_applied_missing_standalone_rewrite(self):
        from graphrag_app.graph.router import route_after_memory
        state = {}
        assert route_after_memory(state) == "standalone_rewrite"


class TestRouteAfterGrading:
    def _make_crag_config(self, enabled=True, max_rounds=2):
        from unittest.mock import MagicMock
        cfg = MagicMock()
        cfg.enabled = enabled
        cfg.max_correction_rounds = max_rounds
        return cfg

    def _make_state(self, triggered=False, crag_cfg=None, round_=0, web_fallback=None):
        from unittest.mock import MagicMock
        config = MagicMock()
        config.crag_config = crag_cfg
        # Default to None so tests not exercising web_search_fallback are not affected
        config.web_search_fallback = web_fallback
        return {
            "grading_triggered_fallback": triggered,
            "config": config,
            "correction_round": round_,
            "web_search_triggered": False,
        }

    def test_no_fallback_returns_compress_context(self):
        from graphrag_app.graph.router import route_after_grading
        state = self._make_state(triggered=False, crag_cfg=None)
        assert route_after_grading(state) == "compress_context"

    def test_fallback_crag_disabled_returns_compress_context(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=False)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=0)
        assert route_after_grading(state) == "compress_context"

    def test_fallback_no_crag_config_returns_compress_context(self):
        from graphrag_app.graph.router import route_after_grading
        state = self._make_state(triggered=True, crag_cfg=None, round_=0)
        assert route_after_grading(state) == "compress_context"

    def test_fallback_crag_enabled_round_0_returns_correct(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=2)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=0)
        assert route_after_grading(state) == "correct"

    def test_fallback_crag_enabled_round_1_returns_correct(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=2)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=1)
        assert route_after_grading(state) == "correct"

    def test_fallback_crag_rounds_exhausted_returns_compress_context(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=2)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=2)
        assert route_after_grading(state) == "compress_context"

    def test_max_rounds_1_round_0_returns_correct(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=1)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=0)
        assert route_after_grading(state) == "correct"

    def test_max_rounds_1_round_1_returns_compress_context(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=1)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=1)
        assert route_after_grading(state) == "compress_context"

    # --- Mode A: Web Search 降级 ---

    def _make_web_fallback(self, enabled=True):
        from unittest.mock import MagicMock
        wb = MagicMock()
        wb.enabled = enabled
        return wb

    def test_crag_exhausted_web_fallback_enabled_returns_web_search_fallback(self):
        """CRAG 轮次耗尽且 Web Search 降级已启用 → web_search_fallback"""
        from graphrag_app.graph.router import route_after_grading
        from unittest.mock import MagicMock
        crag = self._make_crag_config(enabled=True, max_rounds=2)
        wb = self._make_web_fallback(enabled=True)
        config = MagicMock()
        config.crag_config = crag
        config.web_search_fallback = wb
        state = {
            "grading_triggered_fallback": True,
            "config": config,
            "correction_round": 2,
            "web_search_triggered": False,
        }
        assert route_after_grading(state) == "web_search_fallback"

    def test_web_fallback_already_triggered_returns_compress_context(self):
        """Web Search 已经触发过 → 不再触发，compress_context"""
        from graphrag_app.graph.router import route_after_grading
        from unittest.mock import MagicMock
        wb = self._make_web_fallback(enabled=True)
        config = MagicMock()
        config.crag_config = None
        config.web_search_fallback = wb
        state = {
            "grading_triggered_fallback": True,
            "config": config,
            "correction_round": 0,
            "web_search_triggered": True,  # already triggered
        }
        assert route_after_grading(state) == "compress_context"

    def test_web_fallback_disabled_crag_none_returns_compress_context(self):
        """Web Search 降级禁用且无 CRAG → compress_context"""
        from graphrag_app.graph.router import route_after_grading
        from unittest.mock import MagicMock
        wb = self._make_web_fallback(enabled=False)
        config = MagicMock()
        config.crag_config = None
        config.web_search_fallback = wb
        state = {
            "grading_triggered_fallback": True,
            "config": config,
            "correction_round": 0,
            "web_search_triggered": False,
        }
        assert route_after_grading(state) == "compress_context"

    def test_no_crag_web_fallback_enabled_returns_web_search_fallback(self):
        """无 CRAG 配置且 Web Search 降级已启用 → web_search_fallback"""
        from graphrag_app.graph.router import route_after_grading
        from unittest.mock import MagicMock
        wb = self._make_web_fallback(enabled=True)
        config = MagicMock()
        config.crag_config = None
        config.web_search_fallback = wb
        state = {
            "grading_triggered_fallback": True,
            "config": config,
            "correction_round": 0,
            "web_search_triggered": False,
        }
        assert route_after_grading(state) == "web_search_fallback"


class TestRouteIntentAdaptive:
    def test_no_retrieval_returns_early_return(self):
        """no_retrieval 意图经由 early_return 节点退出图，service 层处理 LLM 直接生成"""
        from graphrag_app.graph.router import route_intent
        state = {"intent": "no_retrieval"}
        assert route_intent(state) == "early_return"

    def test_web_search_stub_returns_continue(self):
        """web_search stub：行为等同 rag，路由到 continue"""
        from graphrag_app.graph.router import route_intent
        state = {"intent": "web_search"}
        assert route_intent(state) == "continue"

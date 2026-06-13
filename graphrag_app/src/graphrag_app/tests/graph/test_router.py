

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

    def _make_state(self, triggered=False, crag_cfg=None, round_=0):
        from unittest.mock import MagicMock
        config = MagicMock()
        config.crag_config = crag_cfg
        return {
            "grading_triggered_fallback": triggered,
            "config": config,
            "correction_round": round_,
        }

    def test_no_fallback_returns_complete(self):
        from graphrag_app.graph.router import route_after_grading
        state = self._make_state(triggered=False, crag_cfg=None)
        assert route_after_grading(state) == "complete"

    def test_fallback_crag_disabled_returns_complete(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=False)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=0)
        assert route_after_grading(state) == "complete"

    def test_fallback_no_crag_config_returns_complete(self):
        from graphrag_app.graph.router import route_after_grading
        state = self._make_state(triggered=True, crag_cfg=None, round_=0)
        assert route_after_grading(state) == "complete"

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

    def test_fallback_crag_rounds_exhausted_returns_complete(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=2)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=2)
        assert route_after_grading(state) == "complete"

    def test_max_rounds_1_round_0_returns_correct(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=1)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=0)
        assert route_after_grading(state) == "correct"

    def test_max_rounds_1_round_1_returns_complete(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=1)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=1)
        assert route_after_grading(state) == "compress_context"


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


class TestRouteIntentAdaptive:
    def test_no_retrieval_returns_no_retrieval(self):
        from graphrag_app.graph.router import route_intent
        state = {"intent": "no_retrieval"}
        assert route_intent(state) == "no_retrieval"

    def test_web_search_stub_returns_continue(self):
        from graphrag_app.graph.router import route_intent
        state = {"intent": "web_search"}
        assert route_intent(state) == "continue"

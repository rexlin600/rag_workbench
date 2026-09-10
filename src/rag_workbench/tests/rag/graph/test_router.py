

class TestRouteIntent:
    def test_chitchat_returns_early_return(self):
        from rag_workbench.rag.graph.router import route_intent
        state = {"intent": "chitchat"}
        assert route_intent(state) == "early_return"

    def test_out_of_scope_returns_early_return(self):
        from rag_workbench.rag.graph.router import route_intent
        state = {"intent": "out_of_scope"}
        assert route_intent(state) == "early_return"

    def test_rag_intent_returns_continue(self):
        from rag_workbench.rag.graph.router import route_intent
        state = {"intent": "rag"}
        assert route_intent(state) == "continue"

    def test_none_intent_returns_continue(self):
        from rag_workbench.rag.graph.router import route_intent
        state = {"intent": None}
        assert route_intent(state) == "continue"

    def test_unknown_intent_returns_continue(self):
        from rag_workbench.rag.graph.router import route_intent
        state = {"intent": "general_knowledge"}
        assert route_intent(state) == "continue"

    def test_missing_intent_returns_continue(self):
        from rag_workbench.rag.graph.router import route_intent
        state = {}
        assert route_intent(state) == "continue"


class TestRouteAfterMemory:
    def test_rewrite_applied_true_skip_rewrite(self):
        from rag_workbench.rag.graph.router import route_after_memory
        state = {"rewrite_applied": True}
        assert route_after_memory(state) == "skip_rewrite"

    def test_rewrite_applied_false_skip_rewrite(self):
        from rag_workbench.rag.graph.router import route_after_memory
        state = {"rewrite_applied": False}
        assert route_after_memory(state) == "skip_rewrite"

    def test_rewrite_applied_none_standalone_rewrite(self):
        from rag_workbench.rag.graph.router import route_after_memory
        state = {"rewrite_applied": None}
        assert route_after_memory(state) == "standalone_rewrite"

    def test_rewrite_applied_missing_standalone_rewrite(self):
        from rag_workbench.rag.graph.router import route_after_memory
        state = {}
        assert route_after_memory(state) == "standalone_rewrite"


class TestRouteAfterRetrieve:
    def _results(self, count: int):
        from unittest.mock import MagicMock
        results = MagicMock()
        results.results = [object()] * count
        return results

    def _web(self, enabled=True):
        from unittest.mock import MagicMock
        wb = MagicMock()
        wb.enabled = enabled
        return wb

    def _state(self, count=0, web_enabled=False, already_triggered=False):
        from unittest.mock import MagicMock
        config = MagicMock()
        config.web_search_fallback = self._web(web_enabled) if web_enabled is not None else None
        if web_enabled is None:
            config.web_search_fallback = None
        return {
            "search_results": self._results(count),
            "config": config,
            "web_search_triggered": already_triggered,
        }

    def test_hits_go_complete(self):
        from rag_workbench.rag.graph.router import route_after_retrieve
        assert route_after_retrieve(self._state(count=2, web_enabled=True)) == "complete"

    def test_empty_without_web_goes_complete(self):
        from rag_workbench.rag.graph.router import route_after_retrieve
        assert route_after_retrieve(self._state(count=0, web_enabled=False)) == "complete"

    def test_empty_with_web_goes_fallback(self):
        from rag_workbench.rag.graph.router import route_after_retrieve
        assert route_after_retrieve(self._state(count=0, web_enabled=True)) == "web_search_fallback"

    def test_empty_web_already_triggered_goes_complete(self):
        from rag_workbench.rag.graph.router import route_after_retrieve
        assert route_after_retrieve(self._state(count=0, web_enabled=True, already_triggered=True)) == "complete"


class TestRouteAfterTopK:
    def test_parent_enabled_routes_to_parent(self):
        from unittest.mock import MagicMock
        from rag_workbench.rag.graph.router import route_after_top_k
        config = MagicMock()
        config.retrieval_config.enable_parent_context = True
        config.web_search_fallback = None
        results = MagicMock()
        results.results = []
        assert route_after_top_k({"config": config, "search_results": results}) == "enable_parent"

    def test_no_parent_empty_web_routes_fallback(self):
        from unittest.mock import MagicMock
        from rag_workbench.rag.graph.router import route_after_top_k
        config = MagicMock()
        config.retrieval_config.enable_parent_context = False
        web = MagicMock()
        web.enabled = True
        config.web_search_fallback = web
        results = MagicMock()
        results.results = []
        assert route_after_top_k({
            "config": config,
            "search_results": results,
            "web_search_triggered": False,
        }) == "web_search_fallback"


class TestRouteIntentAdaptive:
    def test_no_retrieval_returns_early_return(self):
        """no_retrieval 意图经由 early_return 节点退出图，service 层处理 LLM 直接生成"""
        from rag_workbench.rag.graph.router import route_intent
        state = {"intent": "no_retrieval"}
        assert route_intent(state) == "early_return"

    def test_web_search_stub_returns_continue(self):
        """web_search stub：行为等同 rag，路由到 continue"""
        from rag_workbench.rag.graph.router import route_intent
        state = {"intent": "web_search"}
        assert route_intent(state) == "continue"

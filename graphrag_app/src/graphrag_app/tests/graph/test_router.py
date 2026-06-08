import pytest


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

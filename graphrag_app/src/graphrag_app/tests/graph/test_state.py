import pytest


class TestRAGState:
    def test_rag_state_is_typed_dict(self):
        from graphrag_app.graph.state import RAGState
        from typing import get_type_hints
        assert issubclass(RAGState, dict) or hasattr(RAGState, "__annotations__")

    def test_rag_state_fields_present(self):
        from graphrag_app.graph.state import RAGState
        annotations = RAGState.__annotations__
        required_fields = [
            "question", "intent", "memory_context", "query_text",
            "search_results", "expansion_queries",
        ]
        for field in required_fields:
            assert field in annotations, f"字段 {field} 缺失"

    def test_rag_state_instantiation(self):
        from graphrag_app.graph.state import RAGState
        state: RAGState = {
            "question": "test question",
            "query_text": "rewritten question",
            "intent": "rag",
            "memory_context": "",
            "expansion_queries": [],
        }
        assert state["question"] == "test question"
        assert state["intent"] == "rag"

    def test_rag_state_optional_fields_absent(self):
        from graphrag_app.graph.state import RAGState
        state: RAGState = {"question": "hi"}
        assert state.get("intent") is None
        assert state.get("early_answer") is None
        assert state.get("rerank_time") is None

    def test_rag_state_preload_fields(self):
        from graphrag_app.graph.state import RAGState
        annotations = RAGState.__annotations__
        assert "preloaded_summary" in annotations
        assert "preloaded_turns" in annotations
        assert "preloaded_context_for_rewrite" in annotations
        assert "preloaded_user_preferences" in annotations

"""
Tests for lite_graph_rag.config.resolver.QAConfigResolver
"""
from __future__ import annotations

import pytest

from lite_graph_rag.config.resolver import QAConfigResolver, LLMRuntimeConfig
from lite_graph_rag.config.sections import MemoryConfig, RetrievalConfig


def make_defaults(**overrides) -> dict:
    """Make a defaults_data dict with sensible values."""
    base = {
        "answer_llm_config": {
            "llm_config_id": None,
            "llm_parameters": {},
            "prompt_template_mode": "system",
            "prompt_template_id": None,
        },
        "evaluation_llm_config": {
            "llm_config_id": None,
            "llm_parameters": {},
            "prompt_template_mode": "system",
            "prompt_template_id": None,
        },
        "retrieval_config": {
            "retrieve_n": 100,
            "top_k": 10,
            "similarity_threshold": 0.0,
            "enable_rerank": False,
            "rerank_model_id": None,
            "rerank_top_n": 5,
            "rerank_threshold": 0.0,
            "enable_bm25": False,
            "query_expansion_enabled": False,
            "query_expansion_count": 2,
        },
        "memory_config": {
            "enabled": True,
            "related_top_n": 3,
            "scan_limit_turns": 5,
            "denoise_enabled": True,
            "dedup_threshold": 0.9,
            "relevance_min_score": 0.4,
        },
    }
    base.update(overrides)
    return base


class TestQAConfigResolver:
    def test_resolve_uses_defaults_when_no_overrides(self):
        """Resolver returns config based on defaults when no overrides provided."""
        defaults = make_defaults()
        resolver = QAConfigResolver(defaults_data=defaults)
        resolved = resolver.resolve()

        assert resolved.retrieval_config.top_k == 10
        assert resolved.memory_config.enabled is True
        assert resolved.memory_config.related_top_n == 3

    def test_resolve_overrides_take_precedence(self):
        """Overrides should take precedence over defaults."""
        defaults = make_defaults()
        resolver = QAConfigResolver(defaults_data=defaults)
        overrides = {
            "memory_config": {
                "enabled": False,
                "related_top_n": 3,
                "scan_limit_turns": 5,
                "denoise_enabled": True,
                "dedup_threshold": 0.9,
                "relevance_min_score": 0.4,
            }
        }
        resolved = resolver.resolve(overrides=overrides)
        assert resolved.memory_config.enabled is False

    def test_resolve_memory_relevance_min_score_default(self):
        """Default relevance_min_score should be 0.4."""
        defaults = make_defaults()
        resolver = QAConfigResolver(defaults_data=defaults)
        resolved = resolver.resolve()
        assert resolved.memory_config.relevance_min_score == 0.4

    def test_resolve_empty_overrides_equals_defaults(self):
        """Empty overrides dict should produce same result as no overrides."""
        defaults = make_defaults()
        resolver = QAConfigResolver(defaults_data=defaults)
        resolved_no_override = resolver.resolve()
        resolved_empty_override = resolver.resolve(overrides={})

        assert resolved_no_override.retrieval_config.top_k == resolved_empty_override.retrieval_config.top_k
        assert resolved_no_override.memory_config.enabled == resolved_empty_override.memory_config.enabled

    def test_resolve_llm_config_resolved_from_map(self):
        """If llm_configs map is provided, LLM references are resolved."""
        mock_llm = LLMRuntimeConfig(
            id=1,
            provider="openai",
            model_name="gpt-4o",
            model_display_name="GPT-4o",
            base_url=None,
            api_key_env="OPENAI_API_KEY",
            max_input_tokens=128000,
            max_output_tokens=4096,
            context_window=128000,
            supports_reasoning=False,
            supports_streaming=True,
            supports_vision=True,
            supports_function=True,
            default_parameters={"temperature": 0.7},
            provider_extra={},
            extra_headers=None,
        )

        defaults = make_defaults()
        defaults["answer_llm_config"]["llm_config_id"] = 1

        resolver = QAConfigResolver(defaults_data=defaults, llm_configs={1: mock_llm})
        resolved = resolver.resolve()

        assert resolved.answer_llm is not None
        assert resolved.answer_llm.model_name == "gpt-4o"

    def test_resolve_answer_llm_is_none_when_no_config_id(self):
        """answer_llm should be None when llm_config_id is not set."""
        defaults = make_defaults()
        resolver = QAConfigResolver(defaults_data=defaults)
        resolved = resolver.resolve()
        assert resolved.answer_llm is None

    def test_resolve_fast_llm_compatibility_alias(self):
        """fast_llm property should be an alias for rewrite_llm."""
        defaults = make_defaults()
        resolver = QAConfigResolver(defaults_data=defaults)
        resolved = resolver.resolve()
        assert resolved.fast_llm is resolved.rewrite_llm

    def test_resolve_retrieval_config_validation(self):
        """Invalid retrieval config (top_k > retrieve_n) should raise ValueError."""
        from pydantic import ValidationError
        defaults = make_defaults()
        defaults["retrieval_config"]["top_k"] = 200  # > retrieve_n=100
        with pytest.raises(ValidationError):
            resolver = QAConfigResolver(defaults_data=defaults)
            resolver.resolve()

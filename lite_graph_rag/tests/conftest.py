"""
Test fixtures for lite_graph_rag test suite.
"""
from __future__ import annotations

import pytest
from typing import List
from unittest.mock import AsyncMock, MagicMock

from lite_graph_rag.memory.builder import MemoryTurn
from lite_graph_rag.config.sections import MemoryConfig


# ── MemoryConfig fixtures ────────────────────────────────────────────────────

@pytest.fixture
def default_memory_config():
    """Default MemoryConfig for testing (looser threshold)."""
    return MemoryConfig(
        enabled=True,
        related_top_n=3,
        scan_limit_turns=5,
        denoise_enabled=True,
        dedup_threshold=0.9,
        relevance_min_score=0.0,  # No filtering by default in tests
    )


@pytest.fixture
def memory_config_with_threshold():
    """MemoryConfig with relevance filtering enabled."""
    return MemoryConfig(
        enabled=True,
        related_top_n=3,
        scan_limit_turns=5,
        denoise_enabled=True,
        dedup_threshold=0.9,
        relevance_min_score=0.5,
    )


# ── Sample turns ────────────────────────────────────────────────────────────

@pytest.fixture
def sample_turns():
    """A set of sample meaningful conversation turns."""
    return [
        MemoryTurn(question="如何申请退款？", answer="您可以在订单页面申请退款，处理时间为3-5个工作日。", timestamp=1),
        MemoryTurn(question="退款需要多少天？", answer="退款一般需要3-5个工作日到账。", timestamp=2),
        MemoryTurn(question="支持哪些支付方式？", answer="我们支持微信、支付宝和银行卡付款。", timestamp=3),
    ]


@pytest.fixture
def low_value_turns():
    """Turns that should be filtered by denoising."""
    return [
        MemoryTurn(question="好的", answer="好的", timestamp=1),
        MemoryTurn(question="谢谢", answer="不客气", timestamp=2),
        MemoryTurn(question="OK", answer="OK", timestamp=3),
    ]


# ── Mock embed_fn ────────────────────────────────────────────────────────────

@pytest.fixture
def mock_embed_fn():
    """A simple mock embed_fn that returns fixed embeddings."""
    async def embed_fn(texts: List[str]) -> List[List[float]]:
        # Return slightly different embeddings based on text content
        # to simulate real embedding behavior
        results = []
        for text in texts:
            # Hash-based fake embedding - same text = same vector
            seed = sum(ord(c) for c in text) % 100
            vec = [0.0] * 128
            vec[seed % 128] = 1.0
            vec[(seed + 1) % 128] = 0.5
            results.append(vec)
        return results
    return embed_fn


@pytest.fixture
def similar_embed_fn():
    """A mock embed_fn that returns very similar embeddings for all texts (simulates high similarity)."""
    async def embed_fn(texts: List[str]) -> List[List[float]]:
        results = []
        for i, text in enumerate(texts):
            # All vectors very similar - slight variation only for first element
            vec = [0.99] * 128
            vec[0] = 0.99 - i * 0.001  # tiny variation
            results.append(vec)
        return results
    return embed_fn


@pytest.fixture
def irrelevant_embed_fn():
    """A mock embed_fn that returns orthogonal embeddings (simulates low similarity)."""
    async def embed_fn(texts: List[str]) -> List[List[float]]:
        results = []
        for i, text in enumerate(texts):
            vec = [0.0] * 128
            vec[i % 128] = 1.0  # Each text points in a different direction
            results.append(vec)
        return results
    return embed_fn


# ── Mock LLM config ──────────────────────────────────────────────────────────

@pytest.fixture
def mock_llm_config():
    """Mock LLMConfig-like object (duck-typed)."""
    config = MagicMock()
    config.id = 1
    config.provider = "openai"
    config.model_name = "gpt-4o-mini"
    config.model_display_name = "GPT-4o Mini"
    config.base_url = None
    config.api_key_env = "TEST_OPENAI_API_KEY"
    config.max_input_tokens = 128000
    config.max_output_tokens = 4096
    config.context_window = 128000
    config.supports_reasoning = False
    config.supports_streaming = True
    config.supports_vision = False
    config.supports_function = True
    config.default_parameters = {"temperature": 0.7, "max_tokens": 2000}
    config.provider_extra = {}
    config.extra_headers = None
    return config


# ── Mock search result ───────────────────────────────────────────────────────

def make_search_result(doc_id: str, content: str, score: float = 0.8):
    """Create a mock search result object."""
    result = MagicMock()
    result.id = doc_id
    result.content = content
    result.score = score
    result.metadata = {}
    result.custom_fields = {}
    return result


@pytest.fixture
def mock_search_fn():
    """Mock search function returning 3 results."""
    async def search_fn(query_text, config):
        results_obj = MagicMock()
        results_obj.results = [
            make_search_result("doc1", "退款政策说明", 0.9),
            make_search_result("doc2", "支付方式介绍", 0.7),
            make_search_result("doc3", "常见问题解答", 0.6),
        ]
        results_obj.total = 3
        results_obj.execution_time = 100.0
        results_obj.rerank_tokens = None
        return results_obj
    return search_fn


@pytest.fixture
def mock_empty_search_fn():
    """Mock search function returning empty results."""
    async def search_fn(query_text, config):
        results_obj = MagicMock()
        results_obj.results = []
        results_obj.total = 0
        results_obj.execution_time = 50.0
        results_obj.rerank_tokens = None
        return results_obj
    return search_fn

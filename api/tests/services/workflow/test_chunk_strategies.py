"""
Tests for chunk strategies and ChunkStrategyFactory.
"""


import pytest

from src.schemas.common.document import Document
from src.services.workflow.chunks.factory.base import BaseChunkStrategy
from src.services.workflow.chunks.factory.factory import ChunkStrategyFactory

# ---------------------------------------------------------------------------
# ChunkStrategyFactory
# ---------------------------------------------------------------------------

class TestChunkStrategyFactory:
    def test_create_simple(self):
        strategy = ChunkStrategyFactory.create("simple", {"name": "test", "params": {}})
        assert strategy is not None

    def test_create_layered(self):
        strategy = ChunkStrategyFactory.create("layered", {"name": "test", "params": {}})
        assert strategy is not None

    def test_create_no_chunk(self):
        strategy = ChunkStrategyFactory.create("no_chunk", {"name": "test", "params": {}})
        assert strategy is not None

    def test_create_unknown_raises(self):
        with pytest.raises(ValueError, match="未找到切块策略"):
            ChunkStrategyFactory.create("nonexistent")

    def test_create_with_none_config(self):
        strategy = ChunkStrategyFactory.create("no_chunk")
        assert strategy is not None

    def test_is_registered(self):
        assert ChunkStrategyFactory.is_registered("simple") is True
        assert ChunkStrategyFactory.is_registered("unknown") is False


# ---------------------------------------------------------------------------
# BaseChunkStrategy._unescape_params
# ---------------------------------------------------------------------------

class ConcreteChunkStrategy(BaseChunkStrategy):
    def _chunk_impl(self, documents, **kwargs):
        return documents


class TestUnescapeParams:
    def test_unescapes_newline(self):
        strategy = ConcreteChunkStrategy("test", {})
        result = strategy._unescape_params({"sep": "\\n"})
        assert result["sep"] == "\n"

    def test_unescapes_tab(self):
        strategy = ConcreteChunkStrategy("test", {})
        result = strategy._unescape_params({"sep": "\\t"})
        assert result["sep"] == "\t"

    def test_nested_dict(self):
        strategy = ConcreteChunkStrategy("test", {})
        result = strategy._unescape_params({"outer": {"inner": "\\n"}})
        assert result["outer"]["inner"] == "\n"

    def test_list_with_strings(self):
        strategy = ConcreteChunkStrategy("test", {})
        result = strategy._unescape_params({"items": ["\\n", "\\t"]})
        assert result["items"][0] == "\n"
        assert result["items"][1] == "\t"

    def test_list_with_dicts(self):
        strategy = ConcreteChunkStrategy("test", {})
        result = strategy._unescape_params({"items": [{"sep": "\\n"}]})
        assert result["items"][0]["sep"] == "\n"

    def test_non_string_passthrough(self):
        strategy = ConcreteChunkStrategy("test", {})
        result = strategy._unescape_params({"num": 42, "flag": True})
        assert result["num"] == 42
        assert result["flag"] is True

    def test_non_dict_returns_input(self):
        strategy = ConcreteChunkStrategy("test", {})
        assert strategy._unescape_params("not a dict") == "not a dict"


# ---------------------------------------------------------------------------
# BaseChunkStrategy.chunk
# ---------------------------------------------------------------------------

class TestBaseChunkChunk:
    def test_merges_params_and_calls_impl(self):
        strategy = ConcreteChunkStrategy("test", {
            "name": "test",
            "params": {"param_a": 1}
        })
        docs = [Document(content="hello", metadata={})]
        result = strategy.chunk(docs, {"param_b": 2})
        assert result is docs


# ---------------------------------------------------------------------------
# BaseChunkStrategy properties
# ---------------------------------------------------------------------------

class TestBaseChunkProperties:
    def test_name_from_config(self):
        strategy = ConcreteChunkStrategy("code", {"name": "MyStrategy"})
        assert strategy.name == "MyStrategy"

    def test_name_fallback_to_code(self):
        strategy = ConcreteChunkStrategy("code", {})
        assert strategy.name == "code"

    def test_params_from_config(self):
        strategy = ConcreteChunkStrategy("code", {"params": {"k": "v"}})
        assert strategy.params == {"k": "v"}

    def test_params_default_empty(self):
        strategy = ConcreteChunkStrategy("code", {})
        assert strategy.params == {}


# ---------------------------------------------------------------------------
# SimpleChunk
# ---------------------------------------------------------------------------

class TestSimpleChunk:
    def test_basic_split(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {"chunk_size": 10, "chunk_overlap": 0}
        })
        docs = [Document(content="hello world this is a test", metadata={})]
        result = strategy.chunk(docs, {})
        assert len(result) > 1
        assert all(isinstance(r, Document) for r in result)

    def test_preserves_metadata(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {"chunk_size": 10, "chunk_overlap": 0}
        })
        docs = [Document(content="hello world this is a test", metadata={"source": "test"})]
        result = strategy.chunk(docs, {})
        for chunk in result:
            assert chunk.metadata.get("source") == "test"

    def test_invalid_chunk_size_raises(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="test", metadata={})]
        with pytest.raises(ValueError, match="chunk_size"):
            strategy.chunk(docs, {"chunk_size": -1})

    def test_overlap_gte_size_raises(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="test", metadata={})]
        with pytest.raises(ValueError, match="chunk_overlap"):
            strategy.chunk(docs, {"chunk_size": 10, "chunk_overlap": 10})

    def test_string_chunk_size_converted(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="test content here", metadata={})]
        result = strategy.chunk(docs, {"chunk_size": "10", "chunk_overlap": "0"})
        assert len(result) >= 1

    def test_invalid_string_chunk_size_raises(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="test", metadata={})]
        with pytest.raises(ValueError, match="chunk_size"):
            strategy.chunk(docs, {"chunk_size": "abc"})

    def test_separators_not_list_raises(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="test", metadata={})]
        with pytest.raises(ValueError, match="separators"):
            strategy.chunk(docs, {"separators": "not a list"})

    def test_empty_separators_uses_default(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="test content here", metadata={})]
        result = strategy.chunk(docs, {"separators": [], "chunk_size": 500, "chunk_overlap": 0})
        assert len(result) >= 1

    def test_keep_separator_false(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="hello\n\nworld", metadata={})]
        result = strategy.chunk(docs, {
            "chunk_size": 100, "chunk_overlap": 0,
            "keep_separator": "false",
        })
        assert len(result) >= 1

    def test_keep_separator_true(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="hello\n\nworld", metadata={})]
        result = strategy.chunk(docs, {
            "chunk_size": 100, "chunk_overlap": 0,
            "keep_separator": "true",
        })
        assert len(result) >= 1

    def test_keep_separator_bool_passthrough(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="hello world test", metadata={})]
        result = strategy.chunk(docs, {
            "chunk_size": 100, "chunk_overlap": 0,
            "keep_separator": False,
        })
        assert len(result) >= 1

    def test_keep_separator_invalid_defaults_end(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="hello world test", metadata={})]
        result = strategy.chunk(docs, {
            "chunk_size": 100, "chunk_overlap": 0,
            "keep_separator": 42,
        })
        assert len(result) >= 1

    def test_non_string_separator_element_raises(self):
        strategy = ChunkStrategyFactory.create("simple", {
            "name": "simple",
            "params": {}
        })
        docs = [Document(content="test", metadata={})]
        with pytest.raises(ValueError, match="separators"):
            strategy.chunk(docs, {"separators": [123]})


# ---------------------------------------------------------------------------
# NoChunk
# ---------------------------------------------------------------------------

class TestNoChunk:
    def test_returns_documents_unchanged(self):
        strategy = ChunkStrategyFactory.create("no_chunk", {
            "name": "no_chunk",
            "params": {}
        })
        docs = [Document(content="hello", metadata={"key": "val"})]
        result = strategy.chunk(docs, {})
        assert len(result) == len(docs)
        assert result[0].content == "hello"

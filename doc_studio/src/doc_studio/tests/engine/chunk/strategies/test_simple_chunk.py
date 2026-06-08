import pytest
from unittest.mock import MagicMock


def _make_doc(content, metadata=None):
    from schemas.pipeline.dto.load_structure_dto import Document
    return Document(content=content, metadata=metadata or {})


def _make_strategy(**kwargs):
    from services.pipeline.engine.chunk.strategies.simple_chunk import SimpleChunk
    config = {"params": kwargs}
    return SimpleChunk("simple", config)


class TestSimpleChunk:
    def test_chunk_basic(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=10)
        docs = [_make_doc("A" * 200)]
        result = strategy.chunk(docs, {})
        assert len(result) > 1

    def test_chunk_overlap_less_than_size(self):
        strategy = _make_strategy(chunk_size=100, chunk_overlap=20)
        docs = [_make_doc("word " * 100)]
        result = strategy.chunk(docs, {})
        assert all(len(d.content) <= 100 + 50 for d in result)

    def test_chunk_empty_text_returns_empty(self):
        strategy = _make_strategy(chunk_size=100, chunk_overlap=0)
        docs = [_make_doc("")]
        result = strategy.chunk(docs, {})
        assert isinstance(result, list)

    def test_chunk_preserves_metadata(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word " * 50, metadata={"source": "test.txt"})]
        result = strategy.chunk(docs, {})
        for chunk in result:
            assert chunk.metadata.get("source") == "test.txt"

    def test_chunk_adds_chunk_index_metadata(self):
        strategy = _make_strategy(chunk_size=30, chunk_overlap=0)
        docs = [_make_doc("word " * 30)]
        result = strategy.chunk(docs, {})
        for i, chunk in enumerate(result):
            assert "chunk_index" in chunk.metadata

    def test_chunk_invalid_chunk_size_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_size"):
            strategy.chunk(docs, {"chunk_size": -1, "chunk_overlap": 0})

    def test_chunk_overlap_gte_size_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_overlap"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": 100})

    def test_chunk_override_params(self):
        strategy = _make_strategy(chunk_size=1000, chunk_overlap=200)
        docs = [_make_doc("word " * 50)]
        result = strategy.chunk(docs, {"chunk_size": 50, "chunk_overlap": 5})
        assert len(result) > 1

    def test_chunk_multiple_documents(self):
        strategy = _make_strategy(chunk_size=30, chunk_overlap=0)
        docs = [_make_doc("word " * 20), _make_doc("text " * 20)]
        result = strategy.chunk(docs, {})
        assert len(result) >= 2

    def test_chunk_size_larger_than_text_returns_single_chunk(self):
        strategy = _make_strategy(chunk_size=10000, chunk_overlap=0)
        docs = [_make_doc("short text")]
        result = strategy.chunk(docs, {})
        assert len(result) == 1
        assert result[0].content == "short text"

    def test_chunk_string_chunk_size_converted(self):
        strategy = _make_strategy()
        docs = [_make_doc("word " * 50)]
        result = strategy.chunk(docs, {"chunk_size": "50", "chunk_overlap": "5"})
        assert len(result) > 0

    def test_chunk_invalid_string_chunk_size_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_size"):
            strategy.chunk(docs, {"chunk_size": "abc", "chunk_overlap": 0})

    def test_chunk_invalid_string_chunk_overlap_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_overlap"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": "xyz"})

    def test_chunk_float_chunk_size_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_size"):
            strategy.chunk(docs, {"chunk_size": 1.5, "chunk_overlap": 0})

    def test_chunk_negative_overlap_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_overlap"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": -1})

    def test_chunk_non_list_separators_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="separators 必须是数组"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": 0, "separators": "\\n"})

    def test_chunk_separators_non_string_elements_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="separators 数组中的所有元素"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": 0, "separators": [123, "\\n"]})

    def test_chunk_empty_separators_uses_default(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word " * 20)]
        result = strategy.chunk(docs, {"separators": []})
        assert len(result) > 0

    def test_chunk_keep_separator_false_string(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": "false"})
        assert len(result) > 0

    def test_chunk_keep_separator_start_string(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": "start"})
        assert len(result) > 0

    def test_chunk_keep_separator_true_string(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": "true"})
        assert len(result) > 0

    def test_chunk_keep_separator_invalid_string_uses_end(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": "invalid_value"})
        assert len(result) > 0

    def test_chunk_keep_separator_numeric_uses_end(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": 42})
        assert len(result) > 0

    def test_chunk_separators_sorted_by_length(self):
        strategy = _make_strategy(chunk_size=100, chunk_overlap=0)
        docs = [_make_doc("para1\n\npara2\n\npara3")]
        result = strategy.chunk(docs, {
            "chunk_size": 100,
            "chunk_overlap": 0,
            "separators": ["\\n", "\\n\\n", " ", ""],
        })
        assert len(result) >= 1

    def test_chunk_length_function_callable_used(self):
        call_count = [0]

        def custom_len(text):
            call_count[0] += 1
            return len(text)

        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word " * 20)]
        strategy.chunk(docs, {"length_function": custom_len})
        assert call_count[0] > 0

    def test_chunk_length_function_none_uses_default(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word " * 20)]
        result = strategy.chunk(docs, {"length_function": None})
        assert len(result) > 0

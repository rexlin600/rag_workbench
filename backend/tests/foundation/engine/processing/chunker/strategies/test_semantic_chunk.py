from unittest.mock import MagicMock, patch

import pytest


def _make_doc(content, metadata=None):
    from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document
    return Document(content=content, metadata=metadata or {})


def _make_strategy():
    from foundation.engine.processing.chunker.strategies.semantic_chunk import SemanticChunk
    return SemanticChunk("semantic", {"params": {}})


def _make_embed_fn(dimension=4):
    def embed_fn(texts):
        return [[float(i) / 10 for i in range(dimension)] for _ in texts]
    return embed_fn


class TestLangChainEmbeddingsAdapter:
    def test_embed_documents_calls_embed_fn(self):
        from foundation.engine.processing.chunker.strategies.semantic_chunk import (
            LangChainEmbeddingsAdapter,
        )

        called_with = []

        def fake_fn(texts):
            called_with.extend(texts)
            return [[0.1, 0.2] for _ in texts]

        adapter = LangChainEmbeddingsAdapter(fake_fn, dimension=2)
        result = adapter.embed_documents(["hello", "world"])

        assert called_with == ["hello", "world"]
        assert len(result) == 2

    def test_embed_query_returns_single_vector(self):
        from foundation.engine.processing.chunker.strategies.semantic_chunk import (
            LangChainEmbeddingsAdapter,
        )

        def fake_fn(texts):
            return [[0.5, 0.5] for _ in texts]

        adapter = LangChainEmbeddingsAdapter(fake_fn, dimension=2)
        result = adapter.embed_query("single query")

        assert result == [0.5, 0.5]

    def test_embed_query_empty_result_returns_empty(self):
        from foundation.engine.processing.chunker.strategies.semantic_chunk import (
            LangChainEmbeddingsAdapter,
        )

        def fake_fn(texts):
            return []

        adapter = LangChainEmbeddingsAdapter(fake_fn, dimension=2)
        result = adapter.embed_query("query")

        assert result == []


class TestSemanticChunkImpl:
    def test_chunk_requires_embed_fn_or_model(self):
        strategy = _make_strategy()
        docs = [_make_doc("Some text")]
        with pytest.raises(ValueError, match="embed_fn 或 embedding_model"):
            strategy.chunk(docs, {})

    def test_chunk_invalid_threshold_type_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("Some text")]
        embed_fn = _make_embed_fn()

        with pytest.raises(ValueError, match="breakpoint_threshold_type"):
            strategy.chunk(docs, {"embed_fn": embed_fn, "breakpoint_threshold_type": "invalid_type"})

    def test_chunk_percentile_out_of_range_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("Some text")]
        embed_fn = _make_embed_fn()

        with pytest.raises(ValueError, match="0-100"):
            strategy.chunk(docs, {
                "embed_fn": embed_fn,
                "breakpoint_threshold_type": "percentile",
                "breakpoint_threshold_amount": 150,
            })

    def test_chunk_standard_deviation_negative_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("Some text")]
        embed_fn = _make_embed_fn()

        with pytest.raises(ValueError, match="大于 0"):
            strategy.chunk(docs, {
                "embed_fn": embed_fn,
                "breakpoint_threshold_type": "standard_deviation",
                "breakpoint_threshold_amount": -1,
            })

    def test_chunk_non_numeric_threshold_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("Some text")]
        embed_fn = _make_embed_fn()

        with pytest.raises(ValueError, match="breakpoint_threshold_amount"):
            strategy.chunk(docs, {
                "embed_fn": embed_fn,
                "breakpoint_threshold_amount": "not_a_number",
            })

    def test_chunk_with_embed_fn_calls_splitter(self):
        strategy = _make_strategy()
        docs = [_make_doc("Sentence one. Sentence two. Sentence three.")]
        embed_fn = _make_embed_fn(dimension=4)

        mock_splitter = MagicMock()
        mock_splitter.split_text.return_value = ["Sentence one.", "Sentence two. Sentence three."]

        import langchain_experimental.text_splitter as lcts
        with patch.object(lcts, "SemanticChunker", return_value=mock_splitter):
            result = strategy.chunk(docs, {"embed_fn": embed_fn})

        assert len(result) == 2
        assert result[0].content == "Sentence one."
        assert result[1].content == "Sentence two. Sentence three."

    def test_chunk_adds_chunk_index_and_source_index(self):
        strategy = _make_strategy()
        docs = [_make_doc("Text one. Text two.")]
        embed_fn = _make_embed_fn()

        mock_splitter = MagicMock()
        mock_splitter.split_text.return_value = ["Text one.", "Text two."]

        import langchain_experimental.text_splitter as lcts
        with patch.object(lcts, "SemanticChunker", return_value=mock_splitter):
            result = strategy.chunk(docs, {"embed_fn": embed_fn})

        assert result[0].metadata["chunk_index"] == 0
        assert result[1].metadata["chunk_index"] == 1
        assert result[0].metadata["source_document_index"] == 0

    def test_chunk_preserves_original_metadata(self):
        strategy = _make_strategy()
        docs = [_make_doc("Some text.", metadata={"source": "file.txt", "page": 1})]
        embed_fn = _make_embed_fn()

        mock_splitter = MagicMock()
        mock_splitter.split_text.return_value = ["Some text."]

        import langchain_experimental.text_splitter as lcts
        with patch.object(lcts, "SemanticChunker", return_value=mock_splitter):
            result = strategy.chunk(docs, {"embed_fn": embed_fn})

        assert result[0].metadata["source"] == "file.txt"
        assert result[0].metadata["page"] == 1

    def test_chunk_multiple_documents(self):
        strategy = _make_strategy()
        docs = [_make_doc("Doc one text."), _make_doc("Doc two text.")]
        embed_fn = _make_embed_fn()

        mock_splitter = MagicMock()
        mock_splitter.split_text.return_value = ["chunk"]

        import langchain_experimental.text_splitter as lcts
        with patch.object(lcts, "SemanticChunker", return_value=mock_splitter):
            result = strategy.chunk(docs, {"embed_fn": embed_fn})

        assert len(result) == 2
        source_indices = {c.metadata["source_document_index"] for c in result}
        assert source_indices == {0, 1}

    def test_chunk_splitter_exception_propagates(self):
        strategy = _make_strategy()
        docs = [_make_doc("Some text.")]
        embed_fn = _make_embed_fn()

        mock_splitter = MagicMock()
        mock_splitter.split_text.side_effect = RuntimeError("splitter error")

        import langchain_experimental.text_splitter as lcts
        with patch.object(lcts, "SemanticChunker", return_value=mock_splitter):
            with pytest.raises(RuntimeError, match="splitter error"):
                strategy.chunk(docs, {"embed_fn": embed_fn})

    def test_chunk_percentile_divides_threshold_by_100(self):
        strategy = _make_strategy()
        docs = [_make_doc("Text.")]
        embed_fn = _make_embed_fn()

        captured = {}

        def capture_splitter_kwargs(**kwargs):
            captured.update(kwargs)
            mock = MagicMock()
            mock.split_text.return_value = ["Text."]
            return mock

        import langchain_experimental.text_splitter as lcts
        with patch.object(lcts, "SemanticChunker", side_effect=capture_splitter_kwargs):
            strategy.chunk(docs, {
                "embed_fn": embed_fn,
                "breakpoint_threshold_type": "percentile",
                "breakpoint_threshold_amount": 80,
            })

        assert abs(captured.get("breakpoint_threshold_amount", 0) - 0.80) < 1e-6

    def test_chunk_interquartile_mode_keeps_amount_unchanged(self):
        strategy = _make_strategy()
        docs = [_make_doc("Text.")]
        embed_fn = _make_embed_fn()

        captured = {}

        def capture_splitter_kwargs(**kwargs):
            captured.update(kwargs)
            mock = MagicMock()
            mock.split_text.return_value = ["Text."]
            return mock

        import langchain_experimental.text_splitter as lcts
        with patch.object(lcts, "SemanticChunker", side_effect=capture_splitter_kwargs):
            strategy.chunk(docs, {
                "embed_fn": embed_fn,
                "breakpoint_threshold_type": "interquartile",
                "breakpoint_threshold_amount": 1.5,
            })

        assert captured.get("breakpoint_threshold_amount") == 1.5


class TestBuildEmbedFnFromModelName:
    def test_build_embed_fn_calls_factory(self):
        from foundation.engine.processing.chunker.strategies.semantic_chunk import (
            _build_embed_fn_from_model_name,
        )

        mock_strategy = MagicMock()
        mock_strategy.dimensions = [768]
        mock_strategy.embed_batch.return_value = [[0.1] * 768]

        mock_factory_cls = MagicMock()
        mock_factory_cls.get_strategy_by_model_name.return_value = mock_strategy

        with patch.dict(
            "sys.modules",
            {"foundation.engine.provider.adapters.embed.factory": MagicMock(EmbeddingStrategyFactory=mock_factory_cls)},
        ):
            fn = _build_embed_fn_from_model_name("bge-large-zh")
            result = fn(["test text"])

        assert len(result) == 1
        assert len(result[0]) == 768

    def test_build_embed_fn_uses_first_dimension(self):
        from foundation.engine.processing.chunker.strategies.semantic_chunk import (
            _build_embed_fn_from_model_name,
        )

        mock_strategy = MagicMock()
        mock_strategy.dimensions = [1024, 512]
        mock_strategy.embed_batch.return_value = [[0.1] * 1024]

        mock_factory_cls = MagicMock()
        mock_factory_cls.get_strategy_by_model_name.return_value = mock_strategy

        with patch.dict(
            "sys.modules",
            {"foundation.engine.provider.adapters.embed.factory": MagicMock(EmbeddingStrategyFactory=mock_factory_cls)},
        ):
            fn = _build_embed_fn_from_model_name("model-x")
            fn(["text"])

        mock_strategy.embed_batch.assert_called_once_with(["text"], 1024)

"""
Tests for chunk strategy factory and core chunking strategies.
Semantic chunking uses a mock embedding strategy to avoid GPU/network deps.
"""
from unittest.mock import MagicMock, patch

import pytest

from lite_data_hub.chunks.factory import ChunkStrategyFactory
from lite_data_hub.models import Document


# ---------------------------------------------------------------------------
# Factory registration tests
# ---------------------------------------------------------------------------

class TestChunkStrategyFactoryRegistration:
    def test_simple_registered(self):
        assert ChunkStrategyFactory.is_registered("simple")

    def test_layered_registered(self):
        assert ChunkStrategyFactory.is_registered("layered")

    def test_no_chunk_registered(self):
        assert ChunkStrategyFactory.is_registered("no_chunk")

    def test_semantic_registered(self):
        assert ChunkStrategyFactory.is_registered("semantic")

    def test_unknown_not_registered(self):
        assert not ChunkStrategyFactory.is_registered("unknown_xyz")

    def test_create_unknown_raises(self):
        with pytest.raises(ValueError, match="未找到切块策略"):
            ChunkStrategyFactory.create("unknown_xyz")


# ---------------------------------------------------------------------------
# no_chunk strategy
# ---------------------------------------------------------------------------

class TestNoChunkStrategy:
    def test_create(self):
        strategy = ChunkStrategyFactory.create("no_chunk")
        assert strategy is not None

    def test_returns_original_documents(self, simple_documents):
        strategy = ChunkStrategyFactory.create("no_chunk")
        result = strategy.chunk(simple_documents, {})
        assert result is simple_documents  # same object

    def test_empty_input_returns_empty(self):
        strategy = ChunkStrategyFactory.create("no_chunk")
        result = strategy.chunk([], {})
        assert result == []


# ---------------------------------------------------------------------------
# simple chunk strategy
# ---------------------------------------------------------------------------

class TestSimpleChunkStrategy:
    def test_create(self):
        strategy = ChunkStrategyFactory.create("simple")
        assert strategy is not None

    def test_basic_chunking(self):
        strategy = ChunkStrategyFactory.create("simple")
        docs = [Document(content="A" * 3000, metadata={})]
        result = strategy.chunk(docs, {"chunk_size": 500, "chunk_overlap": 50})
        assert len(result) > 1

    def test_small_document_no_split(self):
        strategy = ChunkStrategyFactory.create("simple")
        docs = [Document(content="Short text.", metadata={})]
        result = strategy.chunk(docs, {"chunk_size": 1000, "chunk_overlap": 100})
        assert len(result) == 1

    def test_metadata_preserved(self):
        strategy = ChunkStrategyFactory.create("simple")
        docs = [Document(content="A" * 2000, metadata={"source": "test.txt"})]
        result = strategy.chunk(docs, {"chunk_size": 500, "chunk_overlap": 50})
        for chunk in result:
            assert chunk.metadata.get("source") == "test.txt"

    def test_chunk_index_added(self):
        strategy = ChunkStrategyFactory.create("simple")
        docs = [Document(content="A" * 3000, metadata={})]
        result = strategy.chunk(docs, {"chunk_size": 500, "chunk_overlap": 50})
        indices = [c.metadata.get("chunk_index") for c in result]
        assert indices == list(range(len(result)))

    def test_invalid_chunk_size_raises(self):
        strategy = ChunkStrategyFactory.create("simple")
        docs = [Document(content="Some text.", metadata={})]
        with pytest.raises(ValueError):
            strategy.chunk(docs, {"chunk_size": -1, "chunk_overlap": 0})

    def test_overlap_gte_size_raises(self):
        strategy = ChunkStrategyFactory.create("simple")
        docs = [Document(content="Some text.", metadata={})]
        with pytest.raises(ValueError):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": 100})


# ---------------------------------------------------------------------------
# layered chunk strategy
# ---------------------------------------------------------------------------

class TestLayeredChunkStrategy:
    def test_create(self):
        strategy = ChunkStrategyFactory.create("layered")
        assert strategy is not None

    def test_chunking_returns_documents(self):
        strategy = ChunkStrategyFactory.create("layered")
        docs = [Document(content="Paragraph one.\n\nParagraph two.\n\nParagraph three.", metadata={})]
        result = strategy.chunk(docs, {})
        assert isinstance(result, list)
        assert len(result) >= 1
        for doc in result:
            assert isinstance(doc, Document)


# ---------------------------------------------------------------------------
# semantic chunk strategy (uses mock embed_fn to avoid GPU deps)
# ---------------------------------------------------------------------------

class TestSemanticChunkStrategy:
    def test_create(self):
        strategy = ChunkStrategyFactory.create("semantic")
        assert strategy is not None

    def test_with_mock_embed_fn(self):
        """Semantic chunking works when a mock embedding strategy is injected."""
        import numpy as np

        # Create a mock embedding strategy
        mock_embed_strategy = MagicMock()

        def fake_embed(text, dim):
            # Return a deterministic unit vector
            vec = np.zeros(dim)
            vec[0] = 1.0
            return vec.tolist()

        def fake_embed_batch(texts, dim):
            return [fake_embed(t, dim) for t in texts]

        mock_embed_strategy.embed.side_effect = fake_embed
        mock_embed_strategy.embed_batch.side_effect = fake_embed_batch
        mock_embed_strategy.dimensions = [768]

        strategy = ChunkStrategyFactory.create("semantic")
        docs = [
            Document(
                content="Sentence one is here. Sentence two follows. Sentence three is last.",
                metadata={},
            )
        ]

        # Pass embed_fn directly to avoid DB lookup
        result = strategy.chunk(
            docs,
            {
                "embed_fn": mock_embed_strategy,
                "dimension": 768,
                "breakpoint_threshold_type": "percentile",
                "breakpoint_threshold_amount": 50,
            },
        )
        assert isinstance(result, list)
        assert len(result) >= 1
        for doc in result:
            assert isinstance(doc, Document)

    def test_missing_embed_fn_raises(self):
        strategy = ChunkStrategyFactory.create("semantic")
        docs = [Document(content="Some text.", metadata={})]
        with pytest.raises(ValueError, match="embed_fn.*embedding_provider.*embedding_model"):
            strategy.chunk(docs, {})

import pytest


class TestChunkStrategyFactory:
    def setup_method(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        ChunkStrategyFactory._strategy_registry = None

    def test_is_registered_simple(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("simple") is True

    def test_is_registered_layered(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("layered") is True

    def test_is_registered_no_chunk(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("no_chunk") is True

    def test_is_registered_semantic(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("semantic") is True

    def test_is_registered_record(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("record") is True

    def test_is_registered_unknown_false(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("unknown_xyz") is False

    def test_create_simple_returns_instance(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        from foundation.engine.processing.chunker.strategies.simple_chunk import SimpleChunk
        strategy = ChunkStrategyFactory.create("simple", {"params": {}})
        assert isinstance(strategy, SimpleChunk)

    def test_create_no_chunk_returns_instance(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        from foundation.engine.processing.chunker.strategies.no_chunk import NoChunk
        strategy = ChunkStrategyFactory.create("no_chunk")
        assert isinstance(strategy, NoChunk)

    def test_create_record_returns_instance(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        from foundation.engine.processing.chunker.strategies.record_chunk import RecordChunk
        strategy = ChunkStrategyFactory.create("record")
        assert isinstance(strategy, RecordChunk)

    def test_create_unknown_raises(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        with pytest.raises(ValueError, match="未找到切块策略"):
            ChunkStrategyFactory.create("nonexistent_strategy")

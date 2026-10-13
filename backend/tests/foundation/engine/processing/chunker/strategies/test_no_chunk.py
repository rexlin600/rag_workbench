

def _make_doc(content, metadata=None):
    from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document
    return Document(content=content, metadata=metadata or {})


class TestNoChunk:
    def test_chunk_returns_same_documents(self):
        from foundation.engine.processing.chunker.strategies.no_chunk import NoChunk
        strategy = NoChunk("no_chunk", {})
        docs = [_make_doc("content1"), _make_doc("content2")]
        result = strategy.chunk(docs, {})
        assert result is docs

    def test_chunk_empty_list_returns_empty(self):
        from foundation.engine.processing.chunker.strategies.no_chunk import NoChunk
        strategy = NoChunk("no_chunk", {})
        result = strategy.chunk([], {})
        assert result == []

    def test_chunk_preserves_content(self):
        from foundation.engine.processing.chunker.strategies.no_chunk import NoChunk
        strategy = NoChunk("no_chunk", {})
        docs = [_make_doc("exact content")]
        result = strategy.chunk(docs, {})
        assert result[0].content == "exact content"

    def test_chunk_preserves_metadata(self):
        from foundation.engine.processing.chunker.strategies.no_chunk import NoChunk
        strategy = NoChunk("no_chunk", {})
        docs = [_make_doc("text", {"key": "value"})]
        result = strategy.chunk(docs, {})
        assert result[0].metadata["key"] == "value"

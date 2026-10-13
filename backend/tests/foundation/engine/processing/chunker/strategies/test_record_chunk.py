import pytest

from foundation.engine.processing.chunker.strategies.record_chunk import RecordChunk
from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document


def _make_doc(content, metadata=None):
    return Document(content=content, metadata=metadata or {})


class TestRecordChunk:
    def test_passthrough_keeps_record(self):
        strategy = RecordChunk("record", {})
        docs = [_make_doc("第3章正文", {"record": {"chapter_no": 3, "title": "出山"}})]
        result = strategy.chunk(docs, {})
        assert len(result) == 1
        assert result[0].content == "第3章正文"
        assert result[0].metadata["record"]["chapter_no"] == 3

    def test_missing_record_raises(self):
        strategy = RecordChunk("record", {})
        with pytest.raises(ValueError, match="没有结构化 record"):
            strategy.chunk([_make_doc("一段散文")], {})

    def test_empty_list(self):
        strategy = RecordChunk("record", {})
        assert strategy.chunk([], {}) == []

import json
import pytest
from pathlib import Path

from utils.datahub.file_util import (
    write_jsonl_file,
    write_jsonl_file_streaming,
    read_jsonl_file,
    read_jsonl_metadata,
    read_jsonl_items,
    read_jsonl_items_batch,
    count_jsonl_items,
)


class TestWriteAndReadJsonlFile:
    def test_write_then_read_roundtrip(self, tmp_path):
        file_path = tmp_path / "test.jsonl"
        metadata = {"source": "test", "version": 1}
        items = [{"id": 1, "text": "hello"}, {"id": 2, "text": "world"}]
        write_jsonl_file(file_path, metadata, items)
        result = read_jsonl_file(file_path)
        assert result["metadata"]["source"] == "test"
        assert len(result["items"]) == 2
        assert result["items"][0]["id"] == 1

    def test_write_creates_parent_dirs(self, tmp_path):
        file_path = tmp_path / "nested" / "sub" / "test.jsonl"
        write_jsonl_file(file_path, {}, [])
        assert file_path.exists()

    def test_first_line_is_metadata(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        write_jsonl_file(file_path, {"key": "val"}, [])
        with open(file_path, "r") as f:
            first_line = json.loads(f.readline())
        assert first_line["type"] == "metadata"
        assert first_line["data"]["key"] == "val"

    def test_item_lines_have_correct_type(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        items = [{"x": 1}, {"x": 2}]
        write_jsonl_file(file_path, {}, items, item_type="chunk")
        with open(file_path, "r") as f:
            lines = [json.loads(line) for line in f if line.strip()]
        item_lines = [l for l in lines if l["type"] == "chunk"]
        assert len(item_lines) == 2

    def test_path_objects_converted_to_strings(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        metadata = {"path": Path("/some/path")}
        write_jsonl_file(file_path, metadata, [])
        result = read_jsonl_file(file_path)
        assert isinstance(result["metadata"]["path"], str)

    def test_empty_items_list_writes_only_metadata(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        write_jsonl_file(file_path, {"k": "v"}, [])
        result = read_jsonl_file(file_path)
        assert result["items"] == []

    def test_unicode_content_preserved(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        items = [{"text": "中文内容 emoji 😊"}]
        write_jsonl_file(file_path, {}, items)
        result = read_jsonl_file(file_path)
        assert result["items"][0]["text"] == "中文内容 emoji 😊"


class TestWriteJsonlFileStreaming:
    def test_streaming_write_correct_count(self, tmp_path):
        file_path = tmp_path / "streaming.jsonl"

        def gen():
            for i in range(5):
                yield {"id": i}

        write_jsonl_file_streaming(file_path, {"source": "gen"}, gen())
        result = read_jsonl_file(file_path)
        assert len(result["items"]) == 5

    def test_streaming_metadata_written(self, tmp_path):
        file_path = tmp_path / "s.jsonl"
        write_jsonl_file_streaming(file_path, {"gen": True}, iter([]))
        result = read_jsonl_file(file_path)
        assert result["metadata"]["gen"] is True

    def test_streaming_item_type_applied(self, tmp_path):
        file_path = tmp_path / "s.jsonl"
        write_jsonl_file_streaming(file_path, {}, iter([{"a": 1}]), item_type="embedding")
        with open(file_path, "r") as f:
            lines = [json.loads(l) for l in f if l.strip()]
        assert lines[1]["type"] == "embedding"

    def test_streaming_path_objects_serialized(self, tmp_path):
        file_path = tmp_path / "s.jsonl"
        write_jsonl_file_streaming(file_path, {"p": Path("/a/b")}, iter([]))
        result = read_jsonl_file(file_path)
        assert isinstance(result["metadata"]["p"], str)


class TestReadJsonlMetadata:
    def test_returns_metadata_dict(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        write_jsonl_file(file_path, {"version": 2}, [])
        metadata = read_jsonl_metadata(file_path)
        assert metadata["version"] == 2

    def test_returns_none_for_nonexistent_file(self, tmp_path):
        result = read_jsonl_metadata(tmp_path / "no_file.jsonl")
        assert result is None

    def test_returns_none_for_empty_file(self, tmp_path):
        file_path = tmp_path / "empty.jsonl"
        file_path.write_text("")
        assert read_jsonl_metadata(file_path) is None

    def test_returns_none_when_first_line_not_metadata(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        file_path.write_text(json.dumps({"type": "document", "data": {}}) + "\n")
        assert read_jsonl_metadata(file_path) is None


class TestCountJsonlItems:
    def test_counts_items_correctly(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        write_jsonl_file(file_path, {}, [{"i": 1}, {"i": 2}, {"i": 3}])
        assert count_jsonl_items(file_path) == 3

    def test_count_zero_for_no_items(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        write_jsonl_file(file_path, {}, [])
        assert count_jsonl_items(file_path) == 0

    def test_count_returns_zero_for_missing_file(self, tmp_path):
        assert count_jsonl_items(tmp_path / "missing.jsonl") == 0

    def test_count_with_custom_item_type(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        write_jsonl_file(file_path, {}, [{"x": 1}, {"x": 2}], item_type="chunk")
        assert count_jsonl_items(file_path, item_type="chunk") == 2
        assert count_jsonl_items(file_path, item_type="document") == 0


class TestReadJsonlItemsBatch:
    def test_batch_reads_correct_items(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        items = [{"id": i} for i in range(10)]
        write_jsonl_file(file_path, {}, items)
        result = read_jsonl_items_batch(file_path, start_index=0, batch_size=3)
        assert len(result) == 3
        assert result[0]["id"] == 0
        assert result[2]["id"] == 2

    def test_batch_with_offset(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        items = [{"id": i} for i in range(10)]
        write_jsonl_file(file_path, {}, items)
        result = read_jsonl_items_batch(file_path, start_index=5, batch_size=3)
        assert len(result) == 3
        assert result[0]["id"] == 5

    def test_batch_size_two_correct_batching(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        items = [{"id": i} for i in range(5)]
        write_jsonl_file(file_path, {}, items)
        batch1 = read_jsonl_items_batch(file_path, start_index=0, batch_size=2)
        batch2 = read_jsonl_items_batch(file_path, start_index=2, batch_size=2)
        assert len(batch1) == 2
        assert len(batch2) == 2
        assert batch1[0]["id"] != batch2[0]["id"]

    def test_batch_beyond_end_returns_partial(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        items = [{"id": i} for i in range(3)]
        write_jsonl_file(file_path, {}, items)
        result = read_jsonl_items_batch(file_path, start_index=2, batch_size=10)
        assert len(result) == 1

    def test_empty_file_returns_empty_list(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        write_jsonl_file(file_path, {}, [])
        result = read_jsonl_items_batch(file_path, start_index=0, batch_size=5)
        assert result == []

    def test_missing_file_returns_empty_list(self, tmp_path):
        result = read_jsonl_items_batch(tmp_path / "no.jsonl", start_index=0, batch_size=5)
        assert result == []


class TestReadJsonlItems:
    def test_pagination_page_one(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        items = [{"id": i} for i in range(10)]
        write_jsonl_file(file_path, {}, items)
        result = read_jsonl_items(file_path, page=1, page_size=3)
        assert len(result) == 3

    def test_pagination_page_two(self, tmp_path):
        file_path = tmp_path / "f.jsonl"
        items = [{"id": i} for i in range(10)]
        write_jsonl_file(file_path, {}, items)
        page1 = read_jsonl_items(file_path, page=1, page_size=5)
        page2 = read_jsonl_items(file_path, page=2, page_size=5)
        ids_p1 = [r["id"] for r in page1]
        ids_p2 = [r["id"] for r in page2]
        assert set(ids_p1).isdisjoint(set(ids_p2))

    def test_missing_file_returns_empty(self, tmp_path):
        assert read_jsonl_items(tmp_path / "no.jsonl") == []

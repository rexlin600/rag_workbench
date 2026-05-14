"""Unit tests for src.utils.file_utils."""

import json
from pathlib import Path

import pytest

from src.utils.file_utils import (
    count_jsonl_items,
    read_jsonl_file,
    read_jsonl_items,
    read_jsonl_items_batch,
    read_jsonl_metadata,
    write_jsonl_file,
    write_jsonl_file_streaming,
)


# ---------------------------------------------------------------------------
# Helper: create a JSONL file with given lines
# ---------------------------------------------------------------------------
def _make_jsonl(tmp_path: Path, lines: list[dict]) -> Path:
    """Write a JSONL file with one JSON object per line."""
    fp = tmp_path / "test.jsonl"
    with open(fp, "w", encoding="utf-8") as f:
        for obj in lines:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    return fp


def _standard_lines(
    metadata: dict | None = None,
    items: list[dict] | None = None,
    item_type: str = "document",
) -> list[dict]:
    """Build standard JSONL line objects."""
    meta = metadata or {"source": "test"}
    docs = items or [
        {"id": 1, "text": "doc1"},
        {"id": 2, "text": "doc2"},
        {"id": 3, "text": "doc3"},
    ]
    lines = [{"type": "metadata", "data": meta}]
    for d in docs:
        lines.append({"type": item_type, "data": d})
    return lines


# ===================================================================
# write_jsonl_file
# ===================================================================
class TestWriteJsonlFile:
    def test_basic_write(self, tmp_path: Path):
        fp = tmp_path / "sub" / "out.jsonl"
        metadata = {"source": "test"}
        items = [{"id": 1}, {"id": 2}]

        write_jsonl_file(fp, metadata, items)

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert len(lines) == 3
        assert lines[0]["type"] == "metadata"
        assert lines[1]["type"] == "document"
        assert lines[2]["type"] == "document"
        assert lines[1]["data"] == {"id": 1}

    def test_custom_item_type(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"
        write_jsonl_file(fp, {}, [{"x": 1}], item_type="chunk")

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert lines[1]["type"] == "chunk"

    def test_path_objects_converted_to_strings(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"
        inner_path = Path("/some/inner/path")
        metadata = {"path_field": inner_path}
        items = [{"item_path": Path("/a/b")}]

        write_jsonl_file(fp, metadata, items)

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert lines[0]["data"]["path_field"] == "/some/inner/path"
        assert lines[1]["data"]["item_path"] == "/a/b"

    def test_nested_path_in_dict_and_list(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"
        metadata = {
            "nested": {"deep": Path("/deep")},
            "list_paths": [Path("/l1"), Path("/l2")],
        }
        write_jsonl_file(fp, metadata, [])

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert lines[0]["data"]["nested"]["deep"] == "/deep"
        assert lines[0]["data"]["list_paths"] == ["/l1", "/l2"]

    def test_tuple_values_converted(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"
        metadata = {"tup": (Path("/a"), Path("/b"))}
        write_jsonl_file(fp, metadata, [])

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        # JSON serializes tuples as arrays
        assert lines[0]["data"]["tup"] == ["/a", "/b"]

    def test_empty_items(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"
        write_jsonl_file(fp, {"k": "v"}, [])

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert len(lines) == 1  # only metadata
        assert lines[0]["type"] == "metadata"

    def test_creates_parent_directories(self, tmp_path: Path):
        fp = tmp_path / "a" / "b" / "c" / "out.jsonl"
        write_jsonl_file(fp, {}, [{"val": 1}])
        assert fp.exists()

    def test_unicode_content(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"
        write_jsonl_file(fp, {"label": "中文标签"}, [{"text": "日本語テスト"}])

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert lines[0]["data"]["label"] == "中文标签"
        assert lines[1]["data"]["text"] == "日本語テスト"

    def test_write_failure_raises_value_error(self, tmp_path: Path):
        """Writing to a path that cannot be created should raise ValueError."""
        # Use a path where parent is a file (not a directory), causing mkdir to fail
        blocker = tmp_path / "blocker"
        blocker.write_text("I am a file")
        fp = blocker / "nested" / "out.jsonl"

        with pytest.raises(ValueError, match="写入 JSONL 文件失败"):
            write_jsonl_file(fp, {}, [{"id": 1}])


# ===================================================================
# write_jsonl_file_streaming
# ===================================================================
class TestWriteJsonlFileStreaming:
    def test_basic_streaming(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"
        metadata = {"source": "stream"}
        items = [{"id": 1}, {"id": 2}]

        write_jsonl_file_streaming(fp, metadata, iter(items))

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert len(lines) == 3
        assert lines[0]["type"] == "metadata"
        assert lines[1]["data"] == {"id": 1}
        assert lines[2]["data"] == {"id": 2}

    def test_custom_item_type(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"
        write_jsonl_file_streaming(fp, {}, iter([{"x": 1}]), item_type="embedding")

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert lines[1]["type"] == "embedding"

    def test_generator_with_path_conversion(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"

        def gen():
            yield {"p": Path("/x/y")}

        write_jsonl_file_streaming(fp, {"meta": Path("/m")}, gen())

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert lines[0]["data"]["meta"] == "/m"
        assert lines[1]["data"]["p"] == "/x/y"

    def test_empty_generator(self, tmp_path: Path):
        fp = tmp_path / "out.jsonl"
        write_jsonl_file_streaming(fp, {"k": "v"}, iter([]))

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert len(lines) == 1

    def test_creates_parent_dirs(self, tmp_path: Path):
        fp = tmp_path / "deep" / "nested" / "out.jsonl"
        write_jsonl_file_streaming(fp, {}, iter([{"v": 1}]))
        assert fp.exists()

    def test_streaming_failure_raises_value_error(self, tmp_path: Path):
        blocker = tmp_path / "blocker"
        blocker.write_text("file")
        fp = blocker / "nested" / "out.jsonl"

        with pytest.raises(ValueError, match="流式写入 JSONL 文件失败"):
            write_jsonl_file_streaming(fp, {}, iter([{"id": 1}]))

    def test_streaming_converts_list_paths_in_items(self, tmp_path: Path):
        """Covers line 92: list branch in streaming convert_paths_to_strings."""
        fp = tmp_path / "out.jsonl"

        def gen():
            yield {"paths": [Path("/a"), Path("/b")]}

        write_jsonl_file_streaming(fp, {}, gen())

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert lines[1]["data"]["paths"] == ["/a", "/b"]

    def test_streaming_converts_tuple_paths_in_items(self, tmp_path: Path):
        """Covers line 94: tuple branch in streaming convert_paths_to_strings."""
        fp = tmp_path / "out.jsonl"

        def gen():
            yield {"tup": (Path("/x"), Path("/y"))}

        write_jsonl_file_streaming(fp, {}, gen())

        with open(fp, "r", encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        assert lines[1]["data"]["tup"] == ["/x", "/y"]


# ===================================================================
# read_jsonl_metadata
# ===================================================================
class TestReadJsonlMetadata:
    def test_reads_first_line_metadata(self, tmp_path: Path):
        fp = _make_jsonl(tmp_path, _standard_lines())
        result = read_jsonl_metadata(fp)
        assert result == {"source": "test"}

    def test_returns_none_for_empty_file(self, tmp_path: Path):
        fp = tmp_path / "empty.jsonl"
        fp.write_text("")
        assert read_jsonl_metadata(fp) is None

    def test_returns_none_when_first_line_is_not_metadata(self, tmp_path: Path):
        fp = _make_jsonl(tmp_path, [{"type": "document", "data": {"id": 1}}])
        assert read_jsonl_metadata(fp) is None

    def test_returns_none_for_nonexistent_file(self, tmp_path: Path):
        fp = tmp_path / "no_such_file.jsonl"
        assert read_jsonl_metadata(fp) is None

    def test_returns_none_for_invalid_json(self, tmp_path: Path):
        fp = tmp_path / "bad.jsonl"
        fp.write_text("not valid json\n")
        assert read_jsonl_metadata(fp) is None


# ===================================================================
# read_jsonl_file
# ===================================================================
class TestReadJsonlFile:
    def test_reads_complete_file(self, tmp_path: Path):
        fp = _make_jsonl(tmp_path, _standard_lines())
        result = read_jsonl_file(fp)
        assert result["metadata"] == {"source": "test"}
        assert len(result["items"]) == 3
        assert result["items"][0] == {"id": 1, "text": "doc1"}

    def test_handles_multiple_item_types(self, tmp_path: Path):
        lines = [
            {"type": "metadata", "data": {"s": "t"}},
            {"type": "document", "data": {"id": 1}},
            {"type": "chunk", "data": {"id": 2}},
            {"type": "embedding", "data": {"id": 3}},
        ]
        fp = _make_jsonl(tmp_path, lines)
        result = read_jsonl_file(fp)
        assert len(result["items"]) == 3
        assert result["items"][0] == {"id": 1}
        assert result["items"][1] == {"id": 2}
        assert result["items"][2] == {"id": 3}

    def test_skips_empty_lines(self, tmp_path: Path):
        fp = tmp_path / "mixed.jsonl"
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "metadata", "data": {"k": "v"}}) + "\n")
            f.write("\n")
            f.write(json.dumps({"type": "document", "data": {"id": 1}}) + "\n")
            f.write("   \n")
            f.write(json.dumps({"type": "document", "data": {"id": 2}}) + "\n")
        result = read_jsonl_file(fp)
        assert len(result["items"]) == 2

    def test_skips_malformed_json_lines(self, tmp_path: Path):
        fp = tmp_path / "bad.jsonl"
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "metadata", "data": {}}) + "\n")
            f.write("bad json line\n")
            f.write(json.dumps({"type": "document", "data": {"id": 1}}) + "\n")
        result = read_jsonl_file(fp)
        assert len(result["items"]) == 1

    def test_unknown_type_lines_ignored(self, tmp_path: Path):
        lines = [
            {"type": "metadata", "data": {}},
            {"type": "unknown_type", "data": {"id": 99}},
            {"type": "document", "data": {"id": 1}},
        ]
        fp = _make_jsonl(tmp_path, lines)
        result = read_jsonl_file(fp)
        assert len(result["items"]) == 1

    def test_no_metadata_returns_empty_dict(self, tmp_path: Path):
        lines = [
            {"type": "document", "data": {"id": 1}},
        ]
        fp = _make_jsonl(tmp_path, lines)
        result = read_jsonl_file(fp)
        assert result["metadata"] == {}
        assert len(result["items"]) == 1

    def test_empty_file(self, tmp_path: Path):
        fp = tmp_path / "empty.jsonl"
        fp.write_text("")
        result = read_jsonl_file(fp)
        assert result["metadata"] == {}
        assert result["items"] == []

    def test_file_not_found_raises_error(self, tmp_path: Path):
        fp = tmp_path / "nonexistent.jsonl"
        with pytest.raises(FileNotFoundError):
            read_jsonl_file(fp)


# ===================================================================
# count_jsonl_items
# ===================================================================
class TestCountJsonlItems:
    def test_counts_matching_items(self, tmp_path: Path):
        fp = _make_jsonl(tmp_path, _standard_lines())
        assert count_jsonl_items(fp) == 3

    def test_counts_with_type_filter(self, tmp_path: Path):
        lines = [
            {"type": "metadata", "data": {}},
            {"type": "document", "data": {"id": 1}},
            {"type": "chunk", "data": {"id": 2}},
            {"type": "document", "data": {"id": 3}},
        ]
        fp = _make_jsonl(tmp_path, lines)
        assert count_jsonl_items(fp, item_type="document") == 2
        assert count_jsonl_items(fp, item_type="chunk") == 1

    def test_skips_corrupt_lines(self, tmp_path: Path):
        fp = tmp_path / "mixed.jsonl"
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "metadata", "data": {}}) + "\n")
            f.write("corrupt\n")
            f.write(json.dumps({"type": "document", "data": {"id": 1}}) + "\n")
        assert count_jsonl_items(fp) == 1

    def test_nonexistent_file_returns_zero(self, tmp_path: Path):
        fp = tmp_path / "nope.jsonl"
        assert count_jsonl_items(fp) == 0

    def test_empty_file_returns_zero(self, tmp_path: Path):
        fp = tmp_path / "empty.jsonl"
        fp.write_text("")
        assert count_jsonl_items(fp) == 0

    def test_only_metadata_returns_zero(self, tmp_path: Path):
        fp = _make_jsonl(tmp_path, [{"type": "metadata", "data": {}}])
        assert count_jsonl_items(fp) == 0

    def test_skips_empty_lines_after_first(self, tmp_path: Path):
        fp = tmp_path / "gaps.jsonl"
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "metadata", "data": {}}) + "\n")
            f.write("\n")
            f.write(json.dumps({"type": "document", "data": {"id": 1}}) + "\n")
            f.write("   \n")
        assert count_jsonl_items(fp) == 1


# ===================================================================
# read_jsonl_items (pagination)
# ===================================================================
class TestReadJsonlItems:
    def _make_5_item_file(self, tmp_path: Path) -> Path:
        items = [{"id": i} for i in range(1, 6)]
        return _make_jsonl(tmp_path, _standard_lines(items=items))

    def test_first_page(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items(fp, page=1, page_size=2)
        assert len(result) == 2
        assert result[0] == {"id": 1}
        assert result[1] == {"id": 2}

    def test_second_page(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items(fp, page=2, page_size=2)
        assert len(result) == 2
        assert result[0] == {"id": 3}
        assert result[1] == {"id": 4}

    def test_last_page_partial(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items(fp, page=3, page_size=2)
        assert len(result) == 1
        assert result[0] == {"id": 5}

    def test_page_beyond_data(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items(fp, page=10, page_size=2)
        assert result == []

    def test_item_type_filter(self, tmp_path: Path):
        lines = [
            {"type": "metadata", "data": {}},
            {"type": "document", "data": {"id": 1}},
            {"type": "chunk", "data": {"id": 2}},
        ]
        fp = _make_jsonl(tmp_path, lines)
        result = read_jsonl_items(fp, page=1, page_size=10, item_type="chunk")
        assert len(result) == 1
        assert result[0] == {"id": 2}

    def test_nonexistent_file_returns_empty(self, tmp_path: Path):
        fp = tmp_path / "nope.jsonl"
        assert read_jsonl_items(fp) == []

    def test_skips_corrupt_lines_in_range(self, tmp_path: Path):
        fp = tmp_path / "bad.jsonl"
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "metadata", "data": {}}) + "\n")
            f.write("corrupt\n")
            f.write(json.dumps({"type": "document", "data": {"id": 1}}) + "\n")
        result = read_jsonl_items(fp, page=1, page_size=10)
        # corrupt line is counted as a data_item_index but yields no item
        assert len(result) == 1
        assert result[0] == {"id": 1}

    def test_default_params(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items(fp)
        assert len(result) == 5

    def test_empty_lines_skipped(self, tmp_path: Path):
        fp = tmp_path / "gaps.jsonl"
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "metadata", "data": {}}) + "\n")
            f.write("\n")
            f.write(json.dumps({"type": "document", "data": {"id": 1}}) + "\n")
            f.write("   \n")
            f.write(json.dumps({"type": "document", "data": {"id": 2}}) + "\n")
        result = read_jsonl_items(fp, page=1, page_size=10)
        assert len(result) == 2


# ===================================================================
# read_jsonl_items_batch
# ===================================================================
class TestReadJsonlItemsBatch:
    def _make_5_item_file(self, tmp_path: Path) -> Path:
        items = [{"id": i} for i in range(1, 6)]
        return _make_jsonl(tmp_path, _standard_lines(items=items))

    def test_first_batch(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items_batch(fp, start_index=0, batch_size=2)
        assert len(result) == 2
        assert result[0] == {"id": 1}
        assert result[1] == {"id": 2}

    def test_middle_batch(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items_batch(fp, start_index=2, batch_size=2)
        assert len(result) == 2
        assert result[0] == {"id": 3}
        assert result[1] == {"id": 4}

    def test_last_batch_partial(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items_batch(fp, start_index=4, batch_size=10)
        assert len(result) == 1
        assert result[0] == {"id": 5}

    def test_start_beyond_data(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items_batch(fp, start_index=100, batch_size=5)
        assert result == []

    def test_item_type_filter(self, tmp_path: Path):
        lines = [
            {"type": "metadata", "data": {}},
            {"type": "document", "data": {"id": 1}},
            {"type": "chunk", "data": {"id": 2}},
        ]
        fp = _make_jsonl(tmp_path, lines)
        result = read_jsonl_items_batch(fp, start_index=0, batch_size=10, item_type="chunk")
        assert len(result) == 1
        assert result[0] == {"id": 2}

    def test_nonexistent_file_returns_empty(self, tmp_path: Path):
        fp = tmp_path / "nope.jsonl"
        assert read_jsonl_items_batch(fp) == []

    def test_default_params(self, tmp_path: Path):
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items_batch(fp)
        assert len(result) == 5

    def test_early_exit_after_reading_enough(self, tmp_path: Path):
        """Verify that reading stops early when end_index is reached."""
        fp = self._make_5_item_file(tmp_path)
        result = read_jsonl_items_batch(fp, start_index=0, batch_size=2)
        # Should only return first 2 items and stop reading
        assert len(result) == 2

    def test_skips_empty_lines(self, tmp_path: Path):
        """Covers line 305: empty line after metadata."""
        fp = tmp_path / "gaps.jsonl"
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "metadata", "data": {}}) + "\n")
            f.write("\n")
            f.write(json.dumps({"type": "document", "data": {"id": 1}}) + "\n")
            f.write("   \n")
            f.write(json.dumps({"type": "document", "data": {"id": 2}}) + "\n")
        result = read_jsonl_items_batch(fp, start_index=0, batch_size=10)
        assert len(result) == 2

    def test_skips_corrupt_lines_in_range(self, tmp_path: Path):
        """Covers lines 313-314: JSONDecodeError inside batch read."""
        fp = tmp_path / "bad.jsonl"
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "metadata", "data": {}}) + "\n")
            f.write("corrupt\n")
            f.write(json.dumps({"type": "document", "data": {"id": 1}}) + "\n")
        result = read_jsonl_items_batch(fp, start_index=0, batch_size=10)
        assert len(result) == 1
        assert result[0] == {"id": 1}

from rag_workbench.engine.structured.record_util import (
    apply_field_map,
    coerce_field_value,
    extract_record_from_item,
    extract_record_from_metadata,
    is_record_chunk_source,
    lookup_record_value,
    parse_json_object,
    sanitize_record,
)


class TestExtractRecord:
    def test_prefers_explicit_record(self):
        record = extract_record_from_metadata({
            "source": "/tmp/a.json",
            "type": "json",
            "record": {"book_title": "凡人修仙传", "chapter_no": 3},
            "jq_schema": ".",
        })
        assert record == {"book_title": "凡人修仙传", "chapter_no": 3}

    def test_strips_system_keys_when_no_explicit_record(self):
        record = extract_record_from_metadata({
            "source": "/tmp/a.csv",
            "file_type": "csv",
            "chapter_title": "第一章",
            "row": 1,
        })
        assert record == {"chapter_title": "第一章"}

    def test_item_record_wins(self):
        record = extract_record_from_item({
            "content": "正文",
            "record": {"volume_no": 2},
            "metadata": {"record": {"volume_no": 9}},
        })
        assert record == {"volume_no": 2}


class TestApplyFieldMap:
    def test_maps_and_strips_record(self):
        item = apply_field_map(
            {"id": "1", "content": "text", "record": {"title": "凡人", "no": "12"}},
            {"book_title": "title", "chapter_no": "no"},
            {"book_title": "string", "chapter_no": "int"},
        )
        assert item["book_title"] == "凡人"
        assert item["chapter_no"] == 12
        assert "record" not in item

    def test_skips_empty_and_reserved(self):
        item = apply_field_map(
            {"id": "keep", "content": "old", "record": {"content": "new", "x": 1}},
            {"content": "content", "x": "x"},
        )
        assert item["content"] == "old"
        assert item["x"] == 1

    def test_dotted_path(self):
        assert lookup_record_value({"a": {"b": 3}}, "a.b") == 3

    def test_no_map_still_strips_record(self):
        item = apply_field_map({"id": "1", "record": {"a": 1}})
        assert "record" not in item
        assert item["id"] == "1"


class TestCoerceAndParse:
    def test_coerce_bool_and_json(self):
        assert coerce_field_value("true", "bool") is True
        assert coerce_field_value({"k": 1}, "string") == '{"k": 1}'
        assert coerce_field_value("x", "int") is None

    def test_parse_json_object(self):
        assert parse_json_object('{"a":"b"}', "field_map") == {"a": "b"}
        assert parse_json_object("", "field_map") == {}

    def test_sanitize_drops_none(self):
        assert sanitize_record({"a": None, "b": "ok"}) == {"b": "ok"}


class TestRecordChunkSource:
    def test_accepts_row_file_types(self):
        assert is_record_chunk_source(doc_category="json") is True
        assert is_record_chunk_source(doc_category=".CSV") is True
        assert is_record_chunk_source(doc_category="xlsx") is True

    def test_accepts_row_loaders(self):
        assert is_record_chunk_source(loading_code="jsonl_loader") is True
        assert is_record_chunk_source(loading_code="unstructured_excel_loader") is True

    def test_rejects_plain_text(self):
        assert is_record_chunk_source(doc_category="txt", loading_code="text_loader") is False
        assert is_record_chunk_source(doc_category="pdf") is False
        assert is_record_chunk_source() is False

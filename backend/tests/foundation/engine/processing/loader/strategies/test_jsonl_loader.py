import json

import pytest

from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig


def _make_config(params=None):
    return LoaderConfig(
        id="jsonl_loader",
        name="JSONLLoader",
        file_types=[".jsonl"],
        params=params or {},
        enable=True,
    )


class TestJSONLLoaderFileTypes:
    def test_file_types_include_jsonl(self):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader
        assert ".jsonl" in JSONLLoader.file_types()


class TestJSONLLoaderLoad:
    def test_load_multi_line_jsonl(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader

        f = tmp_path / "test.jsonl"
        lines = [
            json.dumps({"text": "line one"}),
            json.dumps({"text": "line two"}),
            json.dumps({"text": "line three"}),
        ]
        f.write_text("\n".join(lines), encoding="utf-8")

        loader = JSONLLoader("jsonl_loader", _make_config())
        docs = loader.load(str(f), jq_schema=".text", text_content=True)

        assert len(docs) >= 3

    def test_load_returns_metadata_with_file_type(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader

        f = tmp_path / "test.jsonl"
        f.write_text(json.dumps({"text": "x"}), encoding="utf-8")

        loader = JSONLLoader("jsonl_loader", _make_config())
        docs = loader.load(str(f), jq_schema=".text", text_content=True)

        assert docs[0].metadata["file_type"] == "jsonl"
        assert docs[0].metadata["json_lines"] is True

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader

        loader = JSONLLoader("jsonl_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.jsonl"))

    def test_load_raises_for_unsupported_extension(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader

        f = tmp_path / "data.json"
        f.write_text("{}", encoding="utf-8")

        loader = JSONLLoader("jsonl_loader", _make_config())
        with pytest.raises(ValueError):
            loader.load(str(f))

    def test_load_raises_when_jq_schema_not_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader

        f = tmp_path / "test.jsonl"
        f.write_text("{}", encoding="utf-8")

        loader = JSONLLoader("jsonl_loader", _make_config())
        with pytest.raises(ValueError, match="jq_schema"):
            loader.load(str(f), jq_schema=123)

    def test_load_raises_when_json_lines_not_bool(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader

        f = tmp_path / "test.jsonl"
        f.write_text("{}", encoding="utf-8")

        loader = JSONLLoader("jsonl_loader", _make_config())
        with pytest.raises(ValueError, match="json_lines"):
            loader.load(str(f), json_lines="yes")

    def test_load_raises_when_content_key_not_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader

        f = tmp_path / "test.jsonl"
        f.write_text("{}", encoding="utf-8")

        loader = JSONLLoader("jsonl_loader", _make_config())
        with pytest.raises(ValueError, match="content_key"):
            loader.load(str(f), content_key=42)

    def test_load_json_lines_false_overridden_to_true(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader

        f = tmp_path / "test.jsonl"
        f.write_text(json.dumps({"text": "hello"}), encoding="utf-8")

        loader = JSONLLoader("jsonl_loader", _make_config())
        docs = loader.load(str(f), jq_schema=".text", text_content=True, json_lines=False)
        assert docs[0].metadata["json_lines"] is True

    def test_load_with_content_key(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.jsonl_loader import JSONLLoader

        f = tmp_path / "test.jsonl"
        f.write_text(json.dumps({"body": "some content"}), encoding="utf-8")

        loader = JSONLLoader("jsonl_loader", _make_config())
        docs = loader.load(str(f), content_key="body")

        assert len(docs) >= 1
        assert docs[0].metadata["content_key"] == "body"

import json

import pytest

from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig


def _make_config(params=None):
    return LoaderConfig(
        id="json_loader",
        name="JSONLoader",
        file_types=[".json"],
        params=params or {},
        enable=True,
    )


class TestJSONLoaderFileTypes:
    def test_file_types_include_json(self):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader
        assert ".json" in JSONLoader.file_types()


class TestJSONLoaderLoad:
    def test_load_simple_json_object(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        f = tmp_path / "test.json"
        f.write_text(json.dumps({"text": "hello world"}), encoding="utf-8")

        loader = JSONLoader("json_loader", _make_config())
        docs = loader.load(str(f), jq_schema=".text", text_content=True)

        assert len(docs) >= 1
        assert "hello world" in docs[0].content

    def test_load_json_array_with_dot_schema(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        f = tmp_path / "test.json"
        data = [{"content": "item1"}, {"content": "item2"}]
        f.write_text(json.dumps(data), encoding="utf-8")

        loader = JSONLoader("json_loader", _make_config())
        docs = loader.load(str(f), jq_schema=".[]", content_key="content")

        assert len(docs) >= 2

    def test_load_returns_metadata_with_file_type(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        f = tmp_path / "test.json"
        f.write_text(json.dumps({"text": "x"}), encoding="utf-8")

        loader = JSONLoader("json_loader", _make_config())
        docs = loader.load(str(f), jq_schema=".text", text_content=True)

        assert docs[0].metadata["file_type"] == "json"
        assert docs[0].metadata["source"] == str(f)

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        loader = JSONLoader("json_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.json"))

    def test_load_raises_for_unsupported_extension(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        f = tmp_path / "data.csv"
        f.write_text("{}", encoding="utf-8")

        loader = JSONLoader("json_loader", _make_config())
        with pytest.raises(ValueError):
            loader.load(str(f))

    def test_load_raises_when_jq_schema_not_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        f = tmp_path / "test.json"
        f.write_text("{}", encoding="utf-8")

        loader = JSONLoader("json_loader", _make_config())
        with pytest.raises(ValueError, match="jq_schema"):
            loader.load(str(f), jq_schema=123)

    def test_load_raises_when_json_lines_not_bool(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        f = tmp_path / "test.json"
        f.write_text("{}", encoding="utf-8")

        loader = JSONLoader("json_loader", _make_config())
        with pytest.raises(ValueError, match="json_lines"):
            loader.load(str(f), json_lines="true")

    def test_load_raises_when_content_key_not_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        f = tmp_path / "test.json"
        f.write_text("{}", encoding="utf-8")

        loader = JSONLoader("json_loader", _make_config())
        with pytest.raises(ValueError, match="content_key"):
            loader.load(str(f), content_key=123)

    def test_load_raises_when_text_content_not_bool(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        f = tmp_path / "test.json"
        f.write_text("{}", encoding="utf-8")

        loader = JSONLoader("json_loader", _make_config())
        with pytest.raises(ValueError, match="text_content"):
            loader.load(str(f), text_content="true")

    def test_load_metadata_jq_schema_stored(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.json_loader import JSONLoader

        f = tmp_path / "test.json"
        f.write_text(json.dumps({"text": "hello"}), encoding="utf-8")

        loader = JSONLoader("json_loader", _make_config())
        docs = loader.load(str(f), jq_schema=".text", text_content=True)

        assert docs[0].metadata["jq_schema"] == ".text"

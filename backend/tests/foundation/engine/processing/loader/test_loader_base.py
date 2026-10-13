from typing import List

import pytest

from foundation.engine.processing.loader.base import BaseLoader
from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig
from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document


class _ConcreteLoader(BaseLoader):
    @classmethod
    def file_types(cls) -> List[str]:
        return [".txt"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        return [Document(content="loaded", metadata={"source": file_path})]


def _make_config(params=None):
    return LoaderConfig(
        id="test_loader",
        name="TestLoader",
        file_types=[".txt"],
        params=params or {},
        enable=True,
    )


class TestBaseLoaderProperties:
    def test_name_returns_config_name(self):
        loader = _ConcreteLoader("test_loader", _make_config())
        assert loader.name == "TestLoader"

    def test_params_returns_config_params(self):
        loader = _ConcreteLoader("test_loader", _make_config(params={"key": "val"}))
        assert loader.params["key"] == "val"

    def test_extension_to_file_type_map_default_empty(self):
        loader = _ConcreteLoader("test_loader", _make_config())
        assert loader.extension_to_file_type_map == {}

    def test_file_types_raises_not_implemented_on_base(self):
        with pytest.raises(NotImplementedError):
            BaseLoader.file_types()


class TestBaseLoaderLoad:
    def test_load_calls_load_impl(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("content", encoding="utf-8")

        loader = _ConcreteLoader("test_loader", _make_config())
        docs = loader.load(str(f))

        assert len(docs) == 1
        assert docs[0].content == "loaded"

    def test_load_raises_file_not_found(self, tmp_path):
        loader = _ConcreteLoader("test_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "missing.txt"))

    def test_load_raises_for_empty_file(self, tmp_path):
        f = tmp_path / "empty.txt"
        f.write_text("")

        loader = _ConcreteLoader("test_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(f))

    def test_load_raises_for_unsupported_type(self, tmp_path):
        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF content")

        loader = _ConcreteLoader("test_loader", _make_config())
        with pytest.raises(ValueError, match="不支持文件类型"):
            loader.load(str(f))

    def test_load_merges_params_with_kwargs(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("hi", encoding="utf-8")

        called_with = {}

        class _InspectLoader(BaseLoader):
            @classmethod
            def file_types(cls):
                return [".txt"]

            def _load_impl(self, file_path: str, **kwargs):
                called_with.update(kwargs)
                return [Document(content="x", metadata={})]

        config = LoaderConfig(
            id="test_loader",
            name="TestLoader",
            file_types=[".txt"],
            params={"from_config": "yes"},
            enable=True,
        )
        loader = _InspectLoader("test_loader", config)
        loader.load(str(f), extra_param="extra_val")

        assert called_with.get("from_config") == "yes"
        assert called_with.get("extra_param") == "extra_val"


class TestBaseLoaderUnescapeParams:
    def setup_method(self):
        self.loader = _ConcreteLoader("test_loader", _make_config())

    def test_string_value_unescaped(self):
        result = self.loader._unescape_params({"sep": "\\t"})
        assert result["sep"] == "\t"

    def test_non_string_value_unchanged(self):
        result = self.loader._unescape_params({"count": 5})
        assert result["count"] == 5

    def test_nested_dict_recursed(self):
        result = self.loader._unescape_params({"outer": {"sep": "\\n"}})
        assert result["outer"]["sep"] == "\n"

    def test_list_of_strings_unescaped(self):
        result = self.loader._unescape_params({"items": ["\\t", "normal"]})
        assert result["items"][0] == "\t"
        assert result["items"][1] == "normal"

    def test_list_of_dicts_recursed(self):
        result = self.loader._unescape_params({"items": [{"k": "\\n"}]})
        assert result["items"][0]["k"] == "\n"

    def test_list_with_non_string_items_unchanged(self):
        result = self.loader._unescape_params({"nums": [1, 2, 3]})
        assert result["nums"] == [1, 2, 3]

    def test_non_dict_input_returned_as_is(self):
        result = self.loader._unescape_params("not_a_dict")
        assert result == "not_a_dict"

    def test_unicode_decode_error_falls_back_to_original(self):
        result = self.loader._unescape_params({"k": "\x80invalid_escape"})
        assert result["k"] == "\x80invalid_escape"

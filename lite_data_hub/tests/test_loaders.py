"""
Tests for loader factory and basic loader functionality.
Does not require GPU or special external services.
"""
import pytest

from lite_data_hub.loaders.factory import LoaderFactory
from lite_data_hub.models import Document, LoaderConfig


# ---------------------------------------------------------------------------
# Factory registration tests
# ---------------------------------------------------------------------------

class TestLoaderFactoryRegistration:
    def test_registry_initialized_on_first_call(self):
        """Factory registry is lazily initialized and returns registered IDs."""
        loaders = LoaderFactory.list_loaders()
        assert isinstance(loaders, list)
        assert len(loaders) > 0

    def test_text_loader_registered(self):
        assert LoaderFactory.is_registered("text_loader")

    def test_csv_loader_registered(self):
        assert LoaderFactory.is_registered("csv_loader")

    def test_json_loader_registered(self):
        assert LoaderFactory.is_registered("json_loader")

    def test_jsonl_loader_registered(self):
        assert LoaderFactory.is_registered("jsonl_loader")

    def test_unknown_loader_not_registered(self):
        assert not LoaderFactory.is_registered("nonexistent_loader_xyz")

    def test_get_loader_class_returns_class(self):
        cls = LoaderFactory.get_loader_class("text_loader")
        assert cls is not None
        from lite_data_hub.loaders.base import BaseLoader
        assert issubclass(cls, BaseLoader)

    def test_get_loader_class_unknown_returns_none(self):
        cls = LoaderFactory.get_loader_class("not_a_loader")
        assert cls is None


class TestLoaderFactoryCreate:
    def _make_config(self, loader_id: str = "text_loader") -> LoaderConfig:
        return LoaderConfig(id=loader_id, name=loader_id, enable=True)

    def test_create_text_loader(self):
        config = self._make_config("text_loader")
        loader = LoaderFactory.create("text_loader", config)
        assert loader is not None

    def test_create_csv_loader(self):
        config = self._make_config("csv_loader")
        loader = LoaderFactory.create("csv_loader", config)
        assert loader is not None

    def test_create_json_loader(self):
        config = self._make_config("json_loader")
        loader = LoaderFactory.create("json_loader", config)
        assert loader is not None

    def test_create_from_dict(self):
        """LoaderFactory.create() accepts a plain dict as config."""
        loader = LoaderFactory.create("text_loader", {"id": "text_loader", "name": "text_loader", "enable": True})
        assert loader is not None

    def test_create_unknown_loader_raises(self):
        config = self._make_config("no_such_loader")
        with pytest.raises(ValueError, match="未找到加载器"):
            LoaderFactory.create("no_such_loader", config)

    def test_create_disabled_loader_raises(self):
        config = LoaderConfig(id="text_loader", name="text_loader", enable=False)
        with pytest.raises(ValueError, match="已被禁用"):
            LoaderFactory.create("text_loader", config)


class TestLoaderFactoryExtensionLookup:
    def test_get_loaders_for_txt(self):
        loaders = LoaderFactory.get_loaders_for_extension(".txt")
        assert "text_loader" in loaders

    def test_get_loaders_for_json(self):
        loaders = LoaderFactory.get_loaders_for_extension(".json")
        assert "json_loader" in loaders

    def test_get_loaders_for_csv(self):
        loaders = LoaderFactory.get_loaders_for_extension(".csv")
        assert "csv_loader" in loaders

    def test_get_loaders_for_unknown_returns_empty(self):
        loaders = LoaderFactory.get_loaders_for_extension(".xyz123")
        assert loaders == []

    def test_get_loaders_without_dot_prefix(self):
        """Extension without leading dot should still work."""
        loaders = LoaderFactory.get_loaders_for_extension("txt")
        assert "text_loader" in loaders


# ---------------------------------------------------------------------------
# Functional tests using real files
# ---------------------------------------------------------------------------

class TestTextLoaderLoad:
    def test_load_text_file(self, tmp_txt_file):
        config = LoaderConfig(id="text_loader", name="text_loader", enable=True)
        loader = LoaderFactory.create("text_loader", config)
        docs = loader.load(tmp_txt_file)
        assert len(docs) >= 1
        assert isinstance(docs[0], Document)
        assert "Hello world" in docs[0].content

    def test_load_returns_metadata(self, tmp_txt_file):
        config = LoaderConfig(id="text_loader", name="text_loader", enable=True)
        loader = LoaderFactory.create("text_loader", config)
        docs = loader.load(tmp_txt_file)
        assert "source" in docs[0].metadata

    def test_load_nonexistent_file_raises(self):
        config = LoaderConfig(id="text_loader", name="text_loader", enable=True)
        loader = LoaderFactory.create("text_loader", config)
        with pytest.raises(FileNotFoundError):
            loader.load("/nonexistent/path/to/file.txt")


class TestCSVLoaderLoad:
    def test_load_csv_file(self, tmp_csv_file):
        config = LoaderConfig(id="csv_loader", name="csv_loader", enable=True)
        loader = LoaderFactory.create("csv_loader", config)
        docs = loader.load(tmp_csv_file)
        assert len(docs) >= 1
        assert isinstance(docs[0], Document)

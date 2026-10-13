
import pytest


class TestLoaderFactory:
    def setup_method(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        LoaderFactory._loader_registry = None

    def test_list_loaders_returns_all(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        loaders = LoaderFactory.list_loaders()
        assert "text_loader" in loaders
        assert "csv_loader" in loaders
        assert "json_loader" in loaders
        assert "pymupdf_loader" in loaders

    def test_is_registered_text_loader(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        assert LoaderFactory.is_registered("text_loader") is True

    def test_is_registered_unknown_false(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        assert LoaderFactory.is_registered("nonexistent_loader") is False

    def test_create_raises_for_unknown_loader(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        with pytest.raises(ValueError, match="未找到加载器"):
            LoaderFactory.create("nonexistent_loader", {"enable": True})

    def test_create_raises_for_disabled_loader(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        with pytest.raises(ValueError, match="已被禁用"):
            LoaderFactory.create("text_loader", {"id": "text_loader", "name": "text_loader", "enable": False})

    def test_get_loader_class_text_loader(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        cls = LoaderFactory.get_loader_class("text_loader")
        assert cls is not None

    def test_get_loader_class_unknown_returns_none(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        cls = LoaderFactory.get_loader_class("nonexistent")
        assert cls is None

    def test_registered_loader_ids_count(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        loaders = LoaderFactory.list_loaders()
        assert len(loaders) >= 10

    def test_get_loaders_for_extension_txt(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        result = LoaderFactory.get_loaders_for_extension(".txt")
        assert "text_loader" in result

    def test_get_loaders_for_extension_without_dot(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        result = LoaderFactory.get_loaders_for_extension("csv")
        assert "csv_loader" in result

    def test_get_loaders_for_extension_empty_returns_empty(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        result = LoaderFactory.get_loaders_for_extension("")
        assert result == []

    def test_get_loaders_for_extension_unknown_returns_empty(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        result = LoaderFactory.get_loaders_for_extension(".xyz123unknown")
        assert result == []

    def test_create_returns_loader_instance(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        loader = LoaderFactory.create(
            "text_loader",
            {"id": "text_loader", "name": "TextLoader", "enable": True},
        )
        assert loader is not None
        assert loader.loader_id == "text_loader"

    def test_create_from_dict_uses_from_dict(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        loader = LoaderFactory.create(
            "json_loader",
            {"id": "json_loader", "name": "JSONLoader", "enable": True},
        )
        assert loader is not None

    def test_init_registry_called_only_once(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        LoaderFactory._loader_registry = None
        LoaderFactory._init_registry()
        registry_first = LoaderFactory._loader_registry
        LoaderFactory._init_registry()
        assert LoaderFactory._loader_registry is registry_first

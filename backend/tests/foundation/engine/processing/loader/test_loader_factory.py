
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


class TestLoaderFactoryCatalog:
    """阶段 2 · 目录表退役：代码目录元数据（原 kb_document_loaders 种子迁移）"""

    def setup_method(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        LoaderFactory._loader_registry = None

    def test_catalog_covers_all_seed_codes(self):
        """目录条目 = 原 kb_document_loaders 15 行种子一一对应"""
        from foundation.engine.processing.loader.factory import LoaderFactory
        codes = {entry["code"] for entry in LoaderFactory.catalog()}
        assert codes == {
            "text_loader", "csv_loader", "unstructured_excel_loader",
            "jsonl_loader", "toml_loader", "unstructured_xml_loader",
            "unstructured_markdown_loader", "unstructured_rtf_loader",
            "docx2txt_loader", "pymupdf_loader", "unstructured_pdf_loader",
            "unstructured_word_document_loader", "unstructured_pptx_loader",
            "pymupdf4llm_loader", "json_loader",
        }

    def test_catalog_entry_shape(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        entry = next(e for e in LoaderFactory.catalog() if e["code"] == "text_loader")
        assert entry["display_name"] == "TextLoader"
        assert entry["class_path"] == "langchain_community.document_loaders.TextLoader"
        assert {"name", "type", "default"} <= set(entry["parameters"][0])

    def test_catalog_matches_registry_codes(self):
        """目录与注册表口径一致（注册表额外含 langchain_markdown 别名）"""
        from foundation.engine.processing.loader.factory import LoaderFactory
        catalog_codes = {e["code"] for e in LoaderFactory.catalog()}
        registry_codes = set(LoaderFactory.list_loaders())
        assert catalog_codes <= registry_codes
        assert registry_codes - catalog_codes == {"langchain_markdown"}

    def test_display_name_known_and_alias(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        assert LoaderFactory.display_name("json_loader") == "JSONLoader"
        # 别名复用主码条目
        assert (
            LoaderFactory.display_name("langchain_markdown")
            == LoaderFactory.display_name("unstructured_markdown_loader")
        )

    def test_display_name_unknown_returns_none(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        assert LoaderFactory.display_name("nope_loader") is None

    def test_default_parameters_extracts_seed_defaults(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        assert LoaderFactory.default_parameters("text_loader") == {"encoding": "utf-8"}
        assert LoaderFactory.default_parameters("csv_loader") == {
            "encoding": "utf-8", "delimiter": ",",
        }
        assert LoaderFactory.default_parameters("pymupdf_loader") == {
            "extraction_mode": "text",
        }

    def test_default_parameters_no_defaults_and_unknown(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        assert LoaderFactory.default_parameters("toml_loader") == {}
        assert LoaderFactory.default_parameters("nope_loader") == {}

    def test_metadata_returns_writable_copy(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        meta = LoaderFactory.metadata("text_loader")
        assert meta is not None and meta["display_name"] == "TextLoader"
        meta["display_name"] = "mutated"
        assert LoaderFactory.metadata("text_loader")["display_name"] == "TextLoader"

    def test_metadata_unknown_returns_none(self):
        from foundation.engine.processing.loader.factory import LoaderFactory
        assert LoaderFactory.metadata("nope_loader") is None

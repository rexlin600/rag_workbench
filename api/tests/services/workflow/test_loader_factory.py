"""
Tests for LoaderFactory and related loader infrastructure.
"""


import pytest

from src.services.workflow.loaders.factory.factory import LoaderFactory


class TestLoaderFactory:
    def test_list_loaders(self):
        loaders = LoaderFactory.list_loaders()
        assert isinstance(loaders, list)
        assert len(loaders) > 0
        assert "text_loader" in loaders

    def test_is_registered(self):
        assert LoaderFactory.is_registered("text_loader") is True
        assert LoaderFactory.is_registered("nonexistent") is False

    def test_get_loader_class(self):
        cls = LoaderFactory.get_loader_class("text_loader")
        assert cls is not None

    def test_get_loader_class_not_found(self):
        cls = LoaderFactory.get_loader_class("nonexistent")
        assert cls is None

    def test_create_raises_for_unknown(self):
        with pytest.raises(ValueError, match="未找到加载器"):
            LoaderFactory.create("nonexistent", {"enable": True})

    def test_create_raises_when_disabled(self):
        with pytest.raises((ValueError, Exception)):
            LoaderFactory.create("text_loader", {"id": "t", "name": "t", "enable": False})

    def test_get_loaders_for_extension(self):
        loaders = LoaderFactory.get_loaders_for_extension(".txt")
        assert "text_loader" in loaders

    def test_get_loaders_for_extension_no_dot(self):
        loaders = LoaderFactory.get_loaders_for_extension("txt")
        assert "text_loader" in loaders

    def test_get_loaders_for_empty_extension(self):
        loaders = LoaderFactory.get_loaders_for_extension("")
        assert loaders == []

    def test_get_loaders_for_unknown_extension(self):
        loaders = LoaderFactory.get_loaders_for_extension(".xyz123")
        assert loaders == []

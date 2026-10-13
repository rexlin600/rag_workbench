import pytest

from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig


def _make_config(params=None):
    return LoaderConfig(
        id="toml_loader",
        name="TOMLLoader",
        file_types=[".toml"],
        params=params or {},
        enable=True,
    )


class TestTOMLLoaderFileTypes:
    def test_file_types_include_toml(self):
        from foundation.engine.processing.loader.strategies.langchain.toml_loader import TOMLLoader
        assert ".toml" in TOMLLoader.file_types()


class TestTOMLLoaderLoad:
    def test_load_toml_file_returns_document(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.toml_loader import TOMLLoader

        f = tmp_path / "config.toml"
        f.write_text('[settings]\nkey = "value"\n', encoding="utf-8")

        loader = TOMLLoader("toml_loader", _make_config())
        docs = loader.load(str(f))

        assert len(docs) >= 1
        assert "key" in docs[0].content

    def test_load_returns_metadata_with_file_type_toml(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.toml_loader import TOMLLoader

        f = tmp_path / "config.toml"
        f.write_text("name = \"app\"\n", encoding="utf-8")

        loader = TOMLLoader("toml_loader", _make_config())
        docs = loader.load(str(f))

        assert docs[0].metadata["file_type"] == "toml"
        assert docs[0].metadata["source"] == str(f)

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.toml_loader import TOMLLoader

        loader = TOMLLoader("toml_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.toml"))

    def test_load_raises_for_unsupported_extension(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.toml_loader import TOMLLoader

        f = tmp_path / "data.txt"
        f.write_text("text", encoding="utf-8")

        loader = TOMLLoader("toml_loader", _make_config())
        with pytest.raises(ValueError):
            loader.load(str(f))

    def test_load_raises_when_encoding_not_string(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.toml_loader import TOMLLoader

        f = tmp_path / "config.toml"
        f.write_text("key = \"val\"\n", encoding="utf-8")

        loader = TOMLLoader("toml_loader", _make_config())
        with pytest.raises(ValueError, match="encoding"):
            loader.load(str(f), encoding=123)

    def test_load_raises_when_autodetect_not_bool(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.toml_loader import TOMLLoader

        f = tmp_path / "config.toml"
        f.write_text("key = \"val\"\n", encoding="utf-8")

        loader = TOMLLoader("toml_loader", _make_config())
        with pytest.raises(ValueError, match="autodetect_encoding"):
            loader.load(str(f), autodetect_encoding="yes")

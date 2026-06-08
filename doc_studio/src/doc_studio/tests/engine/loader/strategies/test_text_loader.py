import pytest
from unittest.mock import patch, MagicMock

from schemas.pipeline.dto.load_config_dto import LoaderConfig


def _make_config(params=None):
    return LoaderConfig(
        id="text_loader",
        name="TextLoader",
        file_types=[".txt", ".md", ".yaml", ".yml", ".log", ".properties", ".env"],
        params=params or {},
        enable=True,
    )


class TestTextLoaderFileTypes:
    def test_file_types_include_txt(self):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader
        assert ".txt" in TextLoader.file_types()

    def test_file_types_include_md(self):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader
        assert ".md" in TextLoader.file_types()

    def test_file_types_include_yaml(self):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader
        assert ".yaml" in TextLoader.file_types()


class TestTextLoaderLoad:
    def test_load_basic_txt_returns_document(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "test.txt"
        f.write_text("Hello world\nLine 2", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        docs = loader.load(str(f))

        assert len(docs) >= 1
        assert "Hello world" in docs[0].content

    def test_load_returns_correct_metadata_source(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "test.txt"
        f.write_text("content", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        docs = loader.load(str(f))

        assert docs[0].metadata["source"] == str(f)

    def test_load_md_file_has_markdown_type(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "readme.md"
        f.write_text("# Title\n\ncontent", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        docs = loader.load(str(f))

        assert docs[0].metadata["file_type"] == "markdown"

    def test_load_yaml_file_has_yaml_type(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "config.yaml"
        f.write_text("key: value\n", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        docs = loader.load(str(f))

        assert docs[0].metadata["file_type"] == "yaml"

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        loader = TextLoader("text_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.txt"))

    def test_load_raises_for_unsupported_extension(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "data.pdf"
        f.write_text("data", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        with pytest.raises(ValueError):
            loader.load(str(f))

    def test_load_encoding_param_passed(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "test.txt"
        f.write_text("gbk content", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        docs = loader.load(str(f), encoding="utf-8")

        assert docs[0].metadata["encoding"] == "utf-8"

    def test_load_raises_when_encoding_not_string(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "test.txt"
        f.write_text("data", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        with pytest.raises(ValueError, match="encoding"):
            loader.load(str(f), encoding=123)

    def test_load_raises_when_autodetect_not_bool(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "test.txt"
        f.write_text("data", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        with pytest.raises(ValueError, match="autodetect_encoding"):
            loader.load(str(f), autodetect_encoding="yes")

    def test_load_encoding_error_without_autodetect_raises_runtime(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "test.txt"
        f.write_bytes(b"\xff\xfe" + "hello".encode("utf-16-le"))

        loader = TextLoader("text_loader", _make_config())
        with pytest.raises(RuntimeError):
            loader.load(str(f), encoding="ascii", autodetect_encoding=False)

    def test_infer_file_type_txt(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        loader = TextLoader("text_loader", _make_config())
        assert loader._infer_file_type("file.txt") == "txt"
        assert loader._infer_file_type("file.yml") == "yaml"
        assert loader._infer_file_type("file.log") == "log"
        assert loader._infer_file_type("file.unknown") == "txt"

    def test_load_properties_file_has_properties_type(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "app.properties"
        f.write_text("key=value\n", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        docs = loader.load(str(f))

        assert docs[0].metadata["file_type"] == "properties"

    def test_load_env_file_has_env_type(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "app.env"
        f.write_text("DEBUG=true\n", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        docs = loader.load(str(f))

        assert docs[0].metadata["file_type"] == "env"

    def test_load_log_file_has_log_type(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "app.log"
        f.write_text("2024-01-01 INFO started\n", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        docs = loader.load(str(f))

        assert docs[0].metadata["file_type"] == "log"

    def test_load_autodetect_encoding_metadata_present(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        f = tmp_path / "test.txt"
        f.write_text("content", encoding="utf-8")

        loader = TextLoader("text_loader", _make_config())
        docs = loader.load(str(f), autodetect_encoding=True)

        assert "autodetect_encoding" in docs[0].metadata

    def test_load_encoding_error_with_autodetect_succeeds(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader
        from unittest.mock import MagicMock

        f = tmp_path / "test.txt"
        f.write_bytes("hello".encode("gbk"))

        loader = TextLoader("text_loader", _make_config())

        with patch(
            "services.pipeline.engine.loader.strategies.langchain.text_loader.LangChainTextLoader"
        ) as MockLoader:
            utf8_instance = MagicMock()
            utf8_instance.load.side_effect = UnicodeDecodeError("utf-8", b"", 0, 1, "reason")

            gbk_instance = MagicMock()
            fake_doc = MagicMock()
            fake_doc.page_content = "hello"
            fake_doc.metadata = {}
            gbk_instance.load.return_value = [fake_doc]

            MockLoader.side_effect = [utf8_instance, gbk_instance]

            with patch("chardet.detect", return_value={"encoding": "gbk", "confidence": 0.9}):
                docs = loader.load(str(f), encoding="utf-8", autodetect_encoding=True)

        assert len(docs) >= 1

    def test_load_encoding_error_with_autodetect_all_fail_raises(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader
        from unittest.mock import MagicMock

        f = tmp_path / "test.txt"
        f.write_bytes(b"data")

        loader = TextLoader("text_loader", _make_config())

        with patch(
            "services.pipeline.engine.loader.strategies.langchain.text_loader.LangChainTextLoader"
        ) as MockLoader:
            bad_instance = MagicMock()
            bad_instance.load.side_effect = UnicodeDecodeError("utf-8", b"", 0, 1, "reason")
            MockLoader.return_value = bad_instance

            with patch("chardet.detect", return_value={"encoding": "ascii", "confidence": 0.5}):
                with pytest.raises(RuntimeError):
                    loader.load(str(f), encoding="utf-8", autodetect_encoding=True)

    def test_load_runtime_encoding_error_without_autodetect_raises(self, tmp_path):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader
        from unittest.mock import MagicMock

        f = tmp_path / "test.txt"
        f.write_bytes(b"data")

        loader = TextLoader("text_loader", _make_config())

        with patch(
            "services.pipeline.engine.loader.strategies.langchain.text_loader.LangChainTextLoader"
        ) as MockLoader:
            instance = MagicMock()
            cause = UnicodeDecodeError("utf-8", b"", 0, 1, "reason")
            err = RuntimeError("codec can't decode bytes")
            err.__cause__ = cause
            instance.load.side_effect = err
            MockLoader.return_value = instance

            with pytest.raises(RuntimeError):
                loader.load(str(f), encoding="utf-8", autodetect_encoding=False)

    def test_load_infer_file_type_properties(self):
        from services.pipeline.engine.loader.strategies.langchain.text_loader import TextLoader

        loader = TextLoader("text_loader", _make_config())
        assert loader._infer_file_type("app.properties") == "properties"
        assert loader._infer_file_type("config.env") == "env"

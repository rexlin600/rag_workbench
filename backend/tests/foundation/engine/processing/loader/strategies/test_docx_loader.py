from unittest.mock import MagicMock, patch

import pytest

from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig


def _make_config(params=None):
    return LoaderConfig(
        id="docx2txt_loader",
        name="Docx2txtLoader",
        file_types=[".docx"],
        params=params or {},
        enable=True,
    )


def _make_langchain_doc(content="document content"):
    doc = MagicMock()
    doc.page_content = content
    doc.metadata = {"source": "test.docx"}
    return doc


class TestDocx2txtLoaderFileTypes:
    def test_file_types_include_docx(self):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )
        assert ".docx" in Docx2txtLoader.file_types()


class TestDocx2txtLoaderLoad:
    def test_load_returns_documents(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )

        f = tmp_path / "test.docx"
        f.write_bytes(b"PK\x03\x04fake_docx_content")

        fake_docs = [_make_langchain_doc("Hello World\nParagraph 2")]

        loader = Docx2txtLoader("docx2txt_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.docx2txt_loader.LangChainDocx2txtLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert len(docs) == 1
        assert "Hello World" in docs[0].content

    def test_load_returns_metadata_with_file_type(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )

        f = tmp_path / "test.docx"
        f.write_bytes(b"PK\x03\x04fake")

        fake_docs = [_make_langchain_doc("content")]

        loader = Docx2txtLoader("docx2txt_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.docx2txt_loader.LangChainDocx2txtLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert docs[0].metadata["file_type"] == "docx"
        assert docs[0].metadata["source"] == str(f)

    def test_load_raises_for_doc_extension(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )

        f = tmp_path / "legacy.doc"
        f.write_bytes(b"old_doc_content")

        loader = Docx2txtLoader("docx2txt_loader", _make_config({"file_types": [".docx", ".doc"]}))
        with pytest.raises(ValueError, match=r"\.doc"):
            with patch(
                "foundation.engine.processing.loader.strategies.langchain.docx2txt_loader.LangChainDocx2txtLoader"
            ):
                loader._load_impl(str(f))

    def test_load_raises_for_bad_zip_file(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )

        f = tmp_path / "bad.docx"
        f.write_bytes(b"not a zip file")

        loader = Docx2txtLoader("docx2txt_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.docx2txt_loader.LangChainDocx2txtLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.side_effect = Exception("not a zip file")
            with pytest.raises(ValueError, match="ZIP"):
                loader._load_impl(str(f))

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )

        loader = Docx2txtLoader("docx2txt_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.docx"))

    def test_load_raises_for_unsupported_extension(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )

        f = tmp_path / "data.txt"
        f.write_text("text", encoding="utf-8")

        loader = Docx2txtLoader("docx2txt_loader", _make_config())
        with pytest.raises(ValueError):
            loader.load(str(f))

    def test_load_non_docx_extension_warns_but_continues(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )

        f = tmp_path / "test.docx"
        f.write_bytes(b"PK\x03\x04fake")

        fake_docs = [_make_langchain_doc("content")]

        loader = Docx2txtLoader("docx2txt_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.docx2txt_loader.LangChainDocx2txtLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader._load_impl(str(f))

        assert len(docs) == 1

    def test_load_generic_exception_reraises(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )

        f = tmp_path / "test.docx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = Docx2txtLoader("docx2txt_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.docx2txt_loader.LangChainDocx2txtLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.side_effect = RuntimeError("unexpected error")
            with pytest.raises(RuntimeError, match="unexpected error"):
                loader._load_impl(str(f))

    def test_load_empty_document_returns_empty_content(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.docx2txt_loader import (
            Docx2txtLoader,
        )

        f = tmp_path / "empty.docx"
        f.write_bytes(b"PK\x03\x04fake")

        fake_docs = [_make_langchain_doc("")]

        loader = Docx2txtLoader("docx2txt_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.docx2txt_loader.LangChainDocx2txtLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader._load_impl(str(f))

        assert isinstance(docs, list)
        assert docs[0].content == ""

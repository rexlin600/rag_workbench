from unittest.mock import MagicMock, patch

import pytest

from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig


def _make_config(params=None):
    return LoaderConfig(
        id="pymupdf_loader",
        name="PyMuPDFLoader",
        file_types=[".pdf"],
        params=params or {},
        enable=True,
    )


def _make_langchain_doc(page=0, content="page content"):
    doc = MagicMock()
    doc.page_content = content
    doc.metadata = {"source": "test.pdf", "page": page}
    return doc


class TestPyMuPDFLoaderFileTypes:
    def test_file_types_include_pdf(self):
        from foundation.engine.processing.loader.strategies.langchain.pymupdf_loader import (
            PyMuPDFLoader,
        )
        assert ".pdf" in PyMuPDFLoader.file_types()


class TestPyMuPDFLoaderLoad:
    def test_load_returns_documents(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.pymupdf_loader import (
            PyMuPDFLoader,
        )

        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF fake content")

        fake_docs = [_make_langchain_doc(0, "page 0"), _make_langchain_doc(1, "page 1")]

        loader = PyMuPDFLoader("pymupdf_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.pymupdf_loader.LangChainPyMuPDFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert len(docs) == 2

    def test_load_returns_metadata_with_file_type_pdf(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.pymupdf_loader import (
            PyMuPDFLoader,
        )

        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF fake content")

        fake_docs = [_make_langchain_doc(0, "content")]

        loader = PyMuPDFLoader("pymupdf_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.pymupdf_loader.LangChainPyMuPDFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert docs[0].metadata["file_type"] == "pdf"
        assert docs[0].metadata["source"] == str(f)

    def test_load_with_page_filter(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.pymupdf_loader import (
            PyMuPDFLoader,
        )

        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF fake content")

        fake_docs = [
            _make_langchain_doc(0, "page 0"),
            _make_langchain_doc(1, "page 1"),
            _make_langchain_doc(2, "page 2"),
        ]

        loader = PyMuPDFLoader("pymupdf_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.pymupdf_loader.LangChainPyMuPDFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), pages=[0, 2])

        assert len(docs) == 2
        pages = [d.metadata["page"] for d in docs]
        assert 0 in pages
        assert 2 in pages

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.pymupdf_loader import (
            PyMuPDFLoader,
        )

        loader = PyMuPDFLoader("pymupdf_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.pdf"))

    def test_load_raises_for_unsupported_extension(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.pymupdf_loader import (
            PyMuPDFLoader,
        )

        f = tmp_path / "data.txt"
        f.write_text("text", encoding="utf-8")

        loader = PyMuPDFLoader("pymupdf_loader", _make_config())
        with pytest.raises(ValueError):
            loader.load(str(f))

    def test_load_raises_when_extract_images_not_bool(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.pymupdf_loader import (
            PyMuPDFLoader,
        )

        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF fake content")

        loader = PyMuPDFLoader("pymupdf_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.pymupdf_loader.LangChainPyMuPDFLoader"
        ):
            with pytest.raises(ValueError, match="extract_images"):
                loader.load(str(f), extract_images="yes")

    def test_load_raises_for_invalid_extraction_mode(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.pymupdf_loader import (
            PyMuPDFLoader,
        )

        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF fake content")

        loader = PyMuPDFLoader("pymupdf_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.pymupdf_loader.LangChainPyMuPDFLoader"
        ):
            with pytest.raises(ValueError, match="extraction_mode"):
                loader.load(str(f), extraction_mode="invalid_mode")

    def test_load_html_extraction_mode_passes_option(self, tmp_path):
        from foundation.engine.processing.loader.strategies.langchain.pymupdf_loader import (
            PyMuPDFLoader,
        )

        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF fake content")

        fake_docs = [_make_langchain_doc(0, "<p>html</p>")]

        loader = PyMuPDFLoader("pymupdf_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.pymupdf_loader.LangChainPyMuPDFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), extraction_mode="html")

        assert docs[0].metadata["extraction_mode"] == "html"

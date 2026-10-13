from unittest.mock import patch

import pytest

from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig


def _make_config(params=None):
    return LoaderConfig(
        id="pymupdf4llm_loader",
        name="PyMuPDF4LLMLoader",
        file_types=[".pdf"],
        params=params or {},
        enable=True,
    )


class TestPyMuPDF4LLMLoaderFileTypes:
    def test_file_types_include_pdf(self):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )
        assert ".pdf" in PyMuPDF4LLMLoader.file_types()


class TestPyMuPDF4LLMLoaderLoad:
    def test_load_string_output_returns_single_document(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader.pymupdf4llm.to_markdown",
            return_value="# Title\n\nContent here",
        ):
            docs = loader.load(str(f))

        assert len(docs) == 1
        assert "Content here" in docs[0].content
        assert docs[0].metadata["file_type"] == "pdf"
        assert docs[0].metadata["source"] == str(f)

    def test_load_page_chunks_output_returns_multiple_documents(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")

        page_chunks = [
            {"text": "Page 0 content"},
            {"text": "Page 1 content"},
        ]

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader.pymupdf4llm.to_markdown",
            return_value=page_chunks,
        ):
            docs = loader.load(str(f), page_chunks=True)

        assert len(docs) == 2
        assert "Page 0" in docs[0].content
        assert "Page 1" in docs[1].content

    def test_load_page_chunks_with_pages_param_sets_page_index(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")

        page_chunks = [
            {"text": "Page 2 content"},
            {"text": "Page 5 content"},
        ]

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader.pymupdf4llm.to_markdown",
            return_value=page_chunks,
        ):
            docs = loader.load(str(f), page_chunks=True, pages=[2, 5])

        assert docs[0].metadata["page"] == 2
        assert docs[1].metadata["page"] == 5

    def test_load_page_chunks_without_pages_uses_index(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")

        page_chunks = [{"text": "p0"}, {"text": "p1"}]

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader.pymupdf4llm.to_markdown",
            return_value=page_chunks,
        ):
            docs = loader.load(str(f), page_chunks=True)

        assert docs[0].metadata["page"] == 0
        assert docs[1].metadata["page"] == 1

    def test_load_passes_hdr_info_param(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader.pymupdf4llm.to_markdown",
            return_value="content",
        ) as mock_to_md:
            loader.load(str(f), hdr_info=False)

        call_kwargs = mock_to_md.call_args[1]
        assert call_kwargs.get("hdr_info") is False

    def test_load_passes_write_images_param(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader.pymupdf4llm.to_markdown",
            return_value="content",
        ) as mock_to_md:
            loader.load(str(f), write_images=True, image_path="/tmp", image_format="png")

        call_kwargs = mock_to_md.call_args[1]
        assert call_kwargs.get("write_images") is True
        assert call_kwargs.get("image_path") == "/tmp"
        assert call_kwargs.get("image_format") == "png"

    def test_load_none_params_filtered_out(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader.pymupdf4llm.to_markdown",
            return_value="content",
        ) as mock_to_md:
            loader.load(str(f))

        call_kwargs = mock_to_md.call_args[1]
        assert "pages" not in call_kwargs
        assert "image_path" not in call_kwargs
        assert "image_format" not in call_kwargs

    def test_load_raises_exception_from_pymupdf4llm(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader.pymupdf4llm.to_markdown",
            side_effect=RuntimeError("PDF parse error"),
        ):
            with pytest.raises(RuntimeError, match="PDF parse error"):
                loader.load(str(f))

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.pdf"))

    def test_load_raises_for_unsupported_extension(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "data.txt"
        f.write_text("text", encoding="utf-8")

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with pytest.raises(ValueError):
            loader.load(str(f))

    def test_load_graphics_param_defaults_to_true(self, tmp_path):
        from foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader import (
            PyMuPDF4LLMLoader,
        )

        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")

        loader = PyMuPDF4LLMLoader("pymupdf4llm_loader", _make_config())
        with patch(
            "foundation.engine.processing.loader.strategies.others.pymupdf4llm_loader.pymupdf4llm.to_markdown",
            return_value="content",
        ) as mock_to_md:
            loader.load(str(f))

        call_kwargs = mock_to_md.call_args[1]
        assert call_kwargs.get("graphics") is True

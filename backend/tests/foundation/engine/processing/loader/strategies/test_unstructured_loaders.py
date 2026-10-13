from unittest.mock import MagicMock, patch

import pytest

from foundation.domains.pipeline.schemas.dto.load_config_dto import LoaderConfig


def _make_config(loader_id, name, file_types, params=None):
    return LoaderConfig(
        id=loader_id,
        name=name,
        file_types=file_types,
        params=params or {},
        enable=True,
    )


def _make_langchain_doc(content="element text"):
    doc = MagicMock()
    doc.page_content = content
    doc.metadata = {}
    return doc


# ---------------------------------------------------------------------------
# UnstructuredExcelLoader
# ---------------------------------------------------------------------------

class TestUnstructuredExcelLoader:
    def _loader(self, params=None):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_excel_loader import (
            UnstructuredExcelLoader,
        )
        cfg = _make_config("excel_loader", "UnstructuredExcelLoader", [".xlsx", ".xls"], params)
        return UnstructuredExcelLoader("excel_loader", cfg)

    def test_file_types_include_xlsx(self):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_excel_loader import (
            UnstructuredExcelLoader,
        )
        assert ".xlsx" in UnstructuredExcelLoader.file_types()

    def test_load_returns_documents(self, tmp_path):
        f = tmp_path / "data.xlsx"
        f.write_bytes(b"PK\x03\x04fake_excel")

        fake_docs = [_make_langchain_doc("Cell A1\tCell B1")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_excel_loader.LangChainUnstructuredExcelLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert len(docs) == 1
        assert docs[0].metadata["file_type"] == "excel"

    def test_load_elements_mode(self, tmp_path):
        f = tmp_path / "data.xlsx"
        f.write_bytes(b"PK\x03\x04fake")

        fake_docs = [_make_langchain_doc("row1"), _make_langchain_doc("row2")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_excel_loader.LangChainUnstructuredExcelLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), mode="elements")

        assert len(docs) == 2
        assert docs[0].metadata["mode"] == "elements"

    def test_load_raises_for_invalid_mode(self, tmp_path):
        f = tmp_path / "data.xlsx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="mode"):
            loader._load_impl(str(f), mode="invalid")

    def test_load_raises_for_invalid_sheet_names(self, tmp_path):
        f = tmp_path / "data.xlsx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="sheet_names"):
            loader._load_impl(str(f), sheet_names="Sheet1")

    def test_load_raises_for_invalid_data_only(self, tmp_path):
        f = tmp_path / "data.xlsx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="data_only"):
            loader._load_impl(str(f), data_only="yes")

    def test_load_raises_for_invalid_include_header(self, tmp_path):
        f = tmp_path / "data.xlsx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="include_header"):
            loader._load_impl(str(f), include_header="no")

    def test_load_raises_for_invalid_chunking_strategy(self, tmp_path):
        f = tmp_path / "data.xlsx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="chunking_strategy"):
            loader._load_impl(str(f), chunking_strategy="invalid")

    def test_load_raises_for_invalid_unstructured_kwargs(self, tmp_path):
        f = tmp_path / "data.xlsx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="unstructured_kwargs"):
            loader._load_impl(str(f), unstructured_kwargs="bad")

    def test_load_with_chunking_strategy(self, tmp_path):
        f = tmp_path / "data.xlsx"
        f.write_bytes(b"PK\x03\x04fake")

        fake_docs = [_make_langchain_doc("content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_excel_loader.LangChainUnstructuredExcelLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), chunking_strategy="by_title")

        assert docs[0].metadata["chunking_strategy"] == "by_title"

    def test_load_empty_document_returns_empty_list(self, tmp_path):
        f = tmp_path / "empty.xlsx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_excel_loader.LangChainUnstructuredExcelLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = []
            docs = loader.load(str(f))

        assert docs == []

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        loader = self._loader()
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.xlsx"))


# ---------------------------------------------------------------------------
# UnstructuredMarkdownLoader
# ---------------------------------------------------------------------------

class TestUnstructuredMarkdownLoader:
    def _loader(self, params=None):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_markdown_loader import (
            UnstructuredMarkdownLoader,
        )
        cfg = _make_config("md_loader", "UnstructuredMarkdownLoader", [".md"], params)
        return UnstructuredMarkdownLoader("md_loader", cfg)

    def test_file_types_include_md(self):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_markdown_loader import (
            UnstructuredMarkdownLoader,
        )
        assert ".md" in UnstructuredMarkdownLoader.file_types()

    def test_load_returns_documents(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("# Title\n\ncontent", encoding="utf-8")

        fake_docs = [_make_langchain_doc("Title\n\ncontent")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_markdown_loader.LangChainUnstructuredMarkdownLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert len(docs) == 1
        assert docs[0].metadata["file_type"] == "markdown"

    def test_load_elements_mode(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("# H1\npara", encoding="utf-8")

        fake_docs = [_make_langchain_doc("H1"), _make_langchain_doc("para")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_markdown_loader.LangChainUnstructuredMarkdownLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), mode="elements")

        assert len(docs) == 2

    def test_load_raises_for_invalid_mode(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("content", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="mode"):
            loader._load_impl(str(f), mode="bad")

    def test_load_raises_for_invalid_chunking_strategy(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("content", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="chunking_strategy"):
            loader._load_impl(str(f), chunking_strategy="unknown")

    def test_load_raises_for_invalid_max_characters(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("content", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="max_characters"):
            loader._load_impl(str(f), max_characters="abc")

    def test_load_raises_for_max_characters_less_than_1(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("content", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="max_characters"):
            loader._load_impl(str(f), max_characters=0)

    def test_load_max_characters_string_digit_converts(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("content", encoding="utf-8")

        fake_docs = [_make_langchain_doc("content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_markdown_loader.LangChainUnstructuredMarkdownLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader._load_impl(str(f), max_characters="200")

        assert len(docs) == 1

    def test_load_raises_for_invalid_include_metadata(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("content", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="include_metadata"):
            loader._load_impl(str(f), include_metadata=123)

    def test_load_include_metadata_string_true_converts(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("content", encoding="utf-8")

        fake_docs = [_make_langchain_doc("content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_markdown_loader.LangChainUnstructuredMarkdownLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader._load_impl(str(f), include_metadata="true")

        assert len(docs) == 1

    def test_load_include_metadata_string_false_converts(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("content", encoding="utf-8")

        fake_docs = [_make_langchain_doc("content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_markdown_loader.LangChainUnstructuredMarkdownLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader._load_impl(str(f), include_metadata="false")

        assert docs[0].metadata["include_metadata"] is False

    def test_load_raises_for_invalid_unstructured_kwargs(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("content", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="unstructured_kwargs"):
            loader._load_impl(str(f), unstructured_kwargs="bad")

    def test_load_empty_document_returns_empty_list(self, tmp_path):
        f = tmp_path / "empty.md"
        f.write_text("", encoding="utf-8")

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_markdown_loader.LangChainUnstructuredMarkdownLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = []
            docs = loader._load_impl(str(f))

        assert docs == []

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        loader = self._loader()
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.md"))


# ---------------------------------------------------------------------------
# UnstructuredPDFLoader
# ---------------------------------------------------------------------------

class TestUnstructuredPDFLoader:
    def _loader(self, params=None):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_pdf_loader import (
            UnstructuredPDFLoader,
        )
        cfg = _make_config("pdf_loader", "UnstructuredPDFLoader", [".pdf"], params)
        return UnstructuredPDFLoader("pdf_loader", cfg)

    def test_file_types_include_pdf(self):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_pdf_loader import (
            UnstructuredPDFLoader,
        )
        assert ".pdf" in UnstructuredPDFLoader.file_types()

    def test_load_returns_documents(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake")

        fake_docs = [_make_langchain_doc("PDF content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_pdf_loader.LangChainUnstructuredPDFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert len(docs) == 1
        assert docs[0].metadata["file_type"] == "pdf"

    def test_load_elements_mode(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4 fake")

        fake_docs = [_make_langchain_doc("p1"), _make_langchain_doc("p2")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_pdf_loader.LangChainUnstructuredPDFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), mode="elements")

        assert len(docs) == 2

    def test_load_raises_for_invalid_mode(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="mode"):
            loader._load_impl(str(f), mode="bad")

    def test_load_raises_for_invalid_strategy(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="strategy"):
            loader._load_impl(str(f), strategy="ocr_only")

    def test_load_raises_for_strategy_not_string(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="strategy"):
            loader._load_impl(str(f), strategy=1)

    def test_load_raises_for_invalid_infer_table_structure(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="infer_table_structure"):
            loader._load_impl(str(f), infer_table_structure="yes")

    def test_load_raises_for_languages_not_list(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="languages"):
            loader._load_impl(str(f), languages="eng")

    def test_load_raises_for_languages_with_non_string(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="languages"):
            loader._load_impl(str(f), languages=[1, 2])

    def test_load_raises_for_invalid_include_metadata(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="include_metadata"):
            loader._load_impl(str(f), include_metadata="yes")

    def test_load_raises_for_invalid_unstructured_kwargs(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="unstructured_kwargs"):
            loader._load_impl(str(f), unstructured_kwargs="bad")

    def test_load_with_hi_res_strategy(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        fake_docs = [_make_langchain_doc("hi res content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_pdf_loader.LangChainUnstructuredPDFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), strategy="hi_res")

        assert docs[0].metadata["strategy"] == "hi_res"

    def test_load_metadata_contains_source(self, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF fake")

        fake_docs = [_make_langchain_doc("content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_pdf_loader.LangChainUnstructuredPDFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert docs[0].metadata["source"] == str(f)

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        loader = self._loader()
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.pdf"))


# ---------------------------------------------------------------------------
# UnstructuredPowerPointLoader
# ---------------------------------------------------------------------------

class TestUnstructuredPowerPointLoader:
    def _loader(self, params=None):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_pptx_loader import (
            UnstructuredPowerPointLoader,
        )
        cfg = _make_config("pptx_loader", "UnstructuredPowerPointLoader", [".pptx", ".ppt"], params)
        return UnstructuredPowerPointLoader("pptx_loader", cfg)

    def test_file_types_include_pptx(self):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_pptx_loader import (
            UnstructuredPowerPointLoader,
        )
        assert ".pptx" in UnstructuredPowerPointLoader.file_types()

    def test_load_returns_documents(self, tmp_path):
        f = tmp_path / "slide.pptx"
        f.write_bytes(b"PK\x03\x04fake_pptx")

        fake_docs = [_make_langchain_doc("Slide 1 content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_pptx_loader.LangChainUnstructuredPowerPointLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert len(docs) == 1
        assert docs[0].metadata["file_type"] == "pptx"

    def test_load_elements_mode(self, tmp_path):
        f = tmp_path / "slide.pptx"
        f.write_bytes(b"PK\x03\x04fake")

        fake_docs = [_make_langchain_doc("title"), _make_langchain_doc("body")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_pptx_loader.LangChainUnstructuredPowerPointLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), mode="elements")

        assert len(docs) == 2

    def test_load_raises_for_invalid_mode(self, tmp_path):
        f = tmp_path / "slide.pptx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="mode"):
            loader._load_impl(str(f), mode="bad")

    def test_load_raises_for_invalid_include_metadata(self, tmp_path):
        f = tmp_path / "slide.pptx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="include_metadata"):
            loader._load_impl(str(f), include_metadata="yes")

    def test_load_raises_for_invalid_chunking_strategy(self, tmp_path):
        f = tmp_path / "slide.pptx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="chunking_strategy"):
            loader._load_impl(str(f), chunking_strategy="invalid")

    def test_load_raises_for_invalid_unstructured_kwargs(self, tmp_path):
        f = tmp_path / "slide.pptx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="unstructured_kwargs"):
            loader._load_impl(str(f), unstructured_kwargs="bad")

    def test_load_empty_document_returns_empty_list(self, tmp_path):
        f = tmp_path / "empty.pptx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_pptx_loader.LangChainUnstructuredPowerPointLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = []
            docs = loader.load(str(f))

        assert docs == []

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        loader = self._loader()
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.pptx"))


# ---------------------------------------------------------------------------
# UnstructuredRTFLoader
# ---------------------------------------------------------------------------

class TestUnstructuredRTFLoader:
    def _loader(self, params=None):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_rtf_loader import (
            UnstructuredRTFLoader,
        )
        cfg = _make_config("rtf_loader", "UnstructuredRTFLoader", [".rtf"], params)
        return UnstructuredRTFLoader("rtf_loader", cfg)

    def test_file_types_include_rtf(self):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_rtf_loader import (
            UnstructuredRTFLoader,
        )
        assert ".rtf" in UnstructuredRTFLoader.file_types()

    def test_load_returns_documents(self, tmp_path):
        f = tmp_path / "doc.rtf"
        f.write_bytes(b"{\\rtf1 fake rtf content}")

        fake_docs = [_make_langchain_doc("RTF content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_rtf_loader.LangChainUnstructuredRTFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert len(docs) == 1
        assert docs[0].metadata["file_type"] == "rtf"

    def test_load_raises_for_invalid_mode(self, tmp_path):
        f = tmp_path / "doc.rtf"
        f.write_bytes(b"{\\rtf1 fake}")

        loader = self._loader()
        with pytest.raises(ValueError, match="mode"):
            loader._load_impl(str(f), mode="bad")

    def test_load_raises_for_invalid_include_metadata(self, tmp_path):
        f = tmp_path / "doc.rtf"
        f.write_bytes(b"{\\rtf1 fake}")

        loader = self._loader()
        with pytest.raises(ValueError, match="include_metadata"):
            loader._load_impl(str(f), include_metadata="yes")

    def test_load_raises_for_invalid_chunking_strategy(self, tmp_path):
        f = tmp_path / "doc.rtf"
        f.write_bytes(b"{\\rtf1 fake}")

        loader = self._loader()
        with pytest.raises(ValueError, match="chunking_strategy"):
            loader._load_impl(str(f), chunking_strategy="invalid")

    def test_load_null_string_chunking_strategy_converts_to_none(self, tmp_path):
        f = tmp_path / "doc.rtf"
        f.write_bytes(b"{\\rtf1 fake}")

        fake_docs = [_make_langchain_doc("content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_rtf_loader.LangChainUnstructuredRTFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader._load_impl(str(f), chunking_strategy="null")

        assert docs[0].metadata["chunking_strategy"] is None

    def test_load_raises_for_invalid_unstructured_kwargs(self, tmp_path):
        f = tmp_path / "doc.rtf"
        f.write_bytes(b"{\\rtf1 fake}")

        loader = self._loader()
        with pytest.raises(ValueError, match="unstructured_kwargs"):
            loader._load_impl(str(f), unstructured_kwargs="bad")

    def test_load_empty_document_returns_empty_list(self, tmp_path):
        f = tmp_path / "empty.rtf"
        f.write_bytes(b"{\\rtf1}")

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_rtf_loader.LangChainUnstructuredRTFLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = []
            docs = loader.load(str(f))

        assert docs == []

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        loader = self._loader()
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.rtf"))


# ---------------------------------------------------------------------------
# UnstructuredWordDocumentLoader
# ---------------------------------------------------------------------------

class TestUnstructuredWordDocumentLoader:
    def _loader(self, params=None):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader import (
            UnstructuredWordDocumentLoader,
        )
        cfg = _make_config("word_loader", "UnstructuredWordDocumentLoader", [".docx", ".doc"], params)
        return UnstructuredWordDocumentLoader("word_loader", cfg)

    def test_file_types_include_docx_and_doc(self):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader import (
            UnstructuredWordDocumentLoader,
        )
        types = UnstructuredWordDocumentLoader.file_types()
        assert ".docx" in types
        assert ".doc" in types

    def test_load_docx_returns_documents(self, tmp_path):
        f = tmp_path / "doc.docx"
        f.write_bytes(b"PK\x03\x04fake_docx")

        fake_docs = [_make_langchain_doc("Word content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader.LangChainUnstructuredWordDocumentLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert len(docs) == 1
        assert docs[0].metadata["file_type"] == "docx"

    def test_load_doc_raises_without_libreoffice(self, tmp_path):
        f = tmp_path / "legacy.doc"
        f.write_bytes(b"old doc content")

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader.shutil.which",
            return_value=None,
        ):
            with pytest.raises(RuntimeError, match="LibreOffice"):
                loader._load_impl(str(f))

    def test_load_raises_for_invalid_mode(self, tmp_path):
        f = tmp_path / "doc.docx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="mode"):
            loader._load_impl(str(f), mode="bad")

    def test_load_raises_for_invalid_strategy(self, tmp_path):
        f = tmp_path / "doc.docx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="strategy"):
            loader._load_impl(str(f), strategy="invalid_strategy")

    def test_load_raises_for_strategy_not_string(self, tmp_path):
        f = tmp_path / "doc.docx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="strategy"):
            loader._load_impl(str(f), strategy=1)

    def test_load_raises_for_invalid_chunking_strategy(self, tmp_path):
        f = tmp_path / "doc.docx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="chunking_strategy"):
            loader._load_impl(str(f), chunking_strategy="basic")

    def test_load_raises_for_invalid_unstructured_kwargs(self, tmp_path):
        f = tmp_path / "doc.docx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with pytest.raises(ValueError, match="unstructured_kwargs"):
            loader._load_impl(str(f), unstructured_kwargs="bad")

    def test_load_file_not_found_soffice_raises_runtime(self, tmp_path):
        f = tmp_path / "doc.docx"
        f.write_bytes(b"PK\x03\x04fake")

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader.LangChainUnstructuredWordDocumentLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.side_effect = FileNotFoundError("soffice: command not found")
            with pytest.raises(RuntimeError, match="Word"):
                loader._load_impl(str(f))

    def test_load_general_exception_soffice_doc_raises_runtime(self, tmp_path):
        f = tmp_path / "legacy.doc"
        f.write_bytes(b"old doc content")

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader.shutil.which",
            return_value="/usr/bin/soffice",
        ):
            with patch(
                "foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader.LangChainUnstructuredWordDocumentLoader"
            ) as MockLoader:
                instance = MockLoader.return_value
                instance.load.side_effect = Exception("libreoffice error")
                with pytest.raises(RuntimeError, match="LibreOffice"):
                    loader._load_impl(str(f))

    def test_load_doc_file_type_in_metadata(self, tmp_path):
        f = tmp_path / "legacy.doc"
        f.write_bytes(b"old doc content")

        fake_docs = [_make_langchain_doc("doc content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader.shutil.which",
            return_value="/usr/bin/soffice",
        ):
            with patch(
                "foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader.LangChainUnstructuredWordDocumentLoader"
            ) as MockLoader:
                instance = MockLoader.return_value
                instance.load.return_value = fake_docs
                docs = loader._load_impl(str(f))

        assert docs[0].metadata["file_type"] == "doc"

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        loader = self._loader()
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.docx"))

    def test_check_libreoffice_installed_returns_bool(self):
        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader.shutil.which",
            return_value="/usr/bin/soffice",
        ):
            assert loader._check_libreoffice_installed() is True

        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_word_loader.shutil.which",
            return_value=None,
        ):
            assert loader._check_libreoffice_installed() is False


# ---------------------------------------------------------------------------
# UnstructuredXMLLoader
# ---------------------------------------------------------------------------

class TestUnstructuredXMLLoader:
    def _loader(self, params=None):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_xml_loader import (
            UnstructuredXMLLoader,
        )
        cfg = _make_config("xml_loader", "UnstructuredXMLLoader", [".xml"], params)
        return UnstructuredXMLLoader("xml_loader", cfg)

    def test_file_types_include_xml(self):
        from foundation.engine.processing.loader.strategies.langchain.unstructured_xml_loader import (
            UnstructuredXMLLoader,
        )
        assert ".xml" in UnstructuredXMLLoader.file_types()

    def test_load_returns_documents(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root><item>value</item></root>", encoding="utf-8")

        fake_docs = [_make_langchain_doc("value")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_xml_loader.LangChainUnstructuredXMLLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert len(docs) == 1
        assert docs[0].metadata["file_type"] == "xml"

    def test_load_elements_mode(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root><a>1</a><b>2</b></root>", encoding="utf-8")

        fake_docs = [_make_langchain_doc("1"), _make_langchain_doc("2")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_xml_loader.LangChainUnstructuredXMLLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), mode="elements")

        assert len(docs) == 2

    def test_load_raises_for_invalid_mode(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root/>", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="mode"):
            loader._load_impl(str(f), mode="bad")

    def test_load_raises_for_xml_keep_tags_not_bool(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root/>", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="xml_keep_tags"):
            loader._load_impl(str(f), xml_keep_tags="yes")

    def test_load_raises_for_encoding_not_string(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root/>", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="encoding"):
            loader._load_impl(str(f), encoding=123)

    def test_load_raises_for_include_metadata_not_bool(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root/>", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="include_metadata"):
            loader._load_impl(str(f), include_metadata="yes")

    def test_load_raises_for_invalid_unstructured_kwargs(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root/>", encoding="utf-8")

        loader = self._loader()
        with pytest.raises(ValueError, match="unstructured_kwargs"):
            loader._load_impl(str(f), unstructured_kwargs="bad")

    def test_load_with_xml_keep_tags_true(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root><item>val</item></root>", encoding="utf-8")

        fake_docs = [_make_langchain_doc("<root><item>val</item></root>")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_xml_loader.LangChainUnstructuredXMLLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f), xml_keep_tags=True)

        assert docs[0].metadata["xml_keep_tags"] is True

    def test_load_metadata_contains_encoding(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root/>", encoding="utf-8")

        fake_docs = [_make_langchain_doc("content")]

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_xml_loader.LangChainUnstructuredXMLLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = fake_docs
            docs = loader.load(str(f))

        assert docs[0].metadata["encoding"] == "utf-8"

    def test_load_empty_document_returns_empty_list(self, tmp_path):
        f = tmp_path / "empty.xml"
        f.write_text("<root/>", encoding="utf-8")

        loader = self._loader()
        with patch(
            "foundation.engine.processing.loader.strategies.langchain.unstructured_xml_loader.LangChainUnstructuredXMLLoader"
        ) as MockLoader:
            instance = MockLoader.return_value
            instance.load.return_value = []
            docs = loader.load(str(f))

        assert docs == []

    def test_load_raises_for_nonexistent_file(self, tmp_path):
        loader = self._loader()
        with pytest.raises(FileNotFoundError):
            loader.load(str(tmp_path / "no_file.xml"))

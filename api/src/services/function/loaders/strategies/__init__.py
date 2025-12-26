"""
加载器策略实现模块
"""

from src.services.function.loaders.strategies.csv_loader import CSVLoader
from src.services.function.loaders.strategies.text_loader import TextLoader
from src.services.function.loaders.strategies.unstructured_markdown_loader import (
    UnstructuredMarkdownLoader,
)
from src.services.function.loaders.strategies.unstructured_excel_loader import (
    UnstructuredExcelLoader,
)
from src.services.function.loaders.strategies.json_loader import JSONLoader
from src.services.function.loaders.strategies.jsonl_loader import JSONLLoader
from src.services.function.loaders.strategies.unstructured_xml_loader import (
    UnstructuredXMLLoader,
)
from src.services.function.loaders.strategies.toml_loader import TOMLLoader
from src.services.function.loaders.strategies.pymupdf_loader import PyMuPDFLoader
from src.services.function.loaders.strategies.unstructured_pdf_loader import (
    UnstructuredPDFLoader,
)
from src.services.function.loaders.strategies.unstructured_rtf_loader import (
    UnstructuredRTFLoader,
)
from src.services.function.loaders.strategies.docx2txt_loader import Docx2txtLoader
from src.services.function.loaders.strategies.unstructured_word_loader import (
    UnstructuredWordDocumentLoader,
)
from src.services.function.loaders.strategies.unstructured_pptx_loader import (
    UnstructuredPowerPointLoader,
)

__all__ = [
    "CSVLoader",
    "TextLoader",
    "UnstructuredMarkdownLoader",
    "UnstructuredExcelLoader",
    "JSONLoader",
    "JSONLLoader",
    "UnstructuredXMLLoader",
    "TOMLLoader",
    "PyMuPDFLoader",
    "UnstructuredPDFLoader",
    "UnstructuredRTFLoader",
    "Docx2txtLoader",
    "UnstructuredWordDocumentLoader",
    "UnstructuredPowerPointLoader",
]

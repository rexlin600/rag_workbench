"""
文档加载模块 - 策略模式实现
"""

from app.core.loading.factory import BaseLoader, LoaderFactory
from app.core.loading.unstructured_markdown_loader import UnstructuredMarkdownLoader
from app.core.loading.text_loader import TextLoader
from app.core.loading.csv_loader import CSVLoader

__all__ = [
    "BaseLoader",
    "LoaderFactory",
    "UnstructuredMarkdownLoader",
    "TextLoader",
    "CSVLoader",
]

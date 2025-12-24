"""
资源管理 API 模块
"""

from . import loaded_document_api, chunked_document_api, embedded_document_api

__all__ = [
    "loaded_document_api",
    "chunked_document_api",
    "embedded_document_api",
]

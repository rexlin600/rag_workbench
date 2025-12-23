"""
资源管理服务模块
"""

from src.services.resource.loaded_document_service import LoadedDocumentService

# TODO: 导入其他资源管理服务
# from src.services.resource.chunked_document_service import ChunkedDocumentService
# from src.services.resource.embedded_document_service import EmbeddedDocumentService
# from src.services.resource.vector_collection_service import VectorCollectionService

__all__ = [
    "LoadedDocumentService",
    # "ChunkedDocumentService",
    # "EmbeddedDocumentService",
    # "VectorCollectionService",
]

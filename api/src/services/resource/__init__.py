"""
资源管理服务模块
"""

from src.services.resource.chunked_document_service import ChunkedDocumentService
from src.services.resource.collection_metadata_service import (
    CollectionMetadataService,
    SyncCollectionMetadataService,
)
from src.services.resource.embedded_document_service import EmbeddedDocumentService
from src.services.resource.loaded_document_service import LoadedDocumentService
from src.services.resource.collection_manage_service import CollectionManageService

__all__ = [
    "LoadedDocumentService",
    "ChunkedDocumentService",
    "EmbeddedDocumentService",
    "CollectionMetadataService",
    "SyncCollectionMetadataService",
    "CollectionManageService",
]

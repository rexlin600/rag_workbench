"""lite_data_hub — standalone data pipeline package.

Covers: document loading, chunking strategies, embedding, and vector storage.
Migrated from lite_original/api/src/services/pipeline/.
"""

from lite_data_hub.loaders.factory import LoaderFactory
from lite_data_hub.loaders.base import BaseLoader
from lite_data_hub.chunks.factory import ChunkStrategyFactory
from lite_data_hub.chunks.base import BaseChunkStrategy
from lite_data_hub.embedding.factory import EmbeddingStrategyFactory
from lite_data_hub.embedding.base import BaseEmbeddingStrategy
from lite_data_hub.vectorstore.store.factory import VectorStoreStrategyFactory
from lite_data_hub.vectorstore.store.base import BaseVectorStoreStrategy, VectorSearchResponse
from lite_data_hub.vectorstore.collection.factory import CollectionStrategyFactory
from lite_data_hub.vectorstore.collection.base import BaseCollectionStrategy
from lite_data_hub.search.similarity_search import SimilaritySearchService, VectorDBConfig, EmbeddingConfig
from lite_data_hub.search.request import SimilaritySearchRequest
from lite_data_hub.models import Document, LoaderConfig
from lite_data_hub.types import ParsedDocument, ChunkResult, EmbeddingResult, SearchHit

__all__ = [
    # Loaders
    "LoaderFactory",
    "BaseLoader",
    # Chunks
    "ChunkStrategyFactory",
    "BaseChunkStrategy",
    # Embedding
    "EmbeddingStrategyFactory",
    "BaseEmbeddingStrategy",
    # Vector store
    "VectorStoreStrategyFactory",
    "BaseVectorStoreStrategy",
    "VectorSearchResponse",
    # Collection management
    "CollectionStrategyFactory",
    "BaseCollectionStrategy",
    # Search
    "SimilaritySearchService",
    "VectorDBConfig",
    "EmbeddingConfig",
    "SimilaritySearchRequest",
    # Data models
    "Document",
    "LoaderConfig",
    "ParsedDocument",
    "ChunkResult",
    "EmbeddingResult",
    "SearchHit",
]

"""Studio pipeline smoke: 关键服务可导入、可实例化。"""

from unittest.mock import AsyncMock, MagicMock

from foundation.domains.pipeline.services.chunk_pipeline_service import ChunkDocumentService
from foundation.domains.pipeline.services.collection_pipeline_service import CollectionService
from foundation.domains.pipeline.services.embed_pipeline_service import EmbeddingDocumentService
from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService
from foundation.domains.pipeline.services.vector_store_pipeline_service import VectorStoreService


def test_pipeline_services_instantiate(tmp_path):
    session = AsyncMock()
    session.add = MagicMock()
    assert LoadDocumentService(load_dir=tmp_path / "load")
    assert ChunkDocumentService(chunk_dir=tmp_path / "chunk")
    assert EmbeddingDocumentService(embed_dir=tmp_path / "embed")
    assert VectorStoreService(embed_dir=tmp_path / "embed", log_dir=tmp_path / "log")
    assert CollectionService(session)

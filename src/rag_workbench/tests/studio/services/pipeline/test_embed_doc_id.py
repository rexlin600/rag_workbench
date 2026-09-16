"""embed 产物携带 doc_id（GraphRAG G0 溯源）。"""
from rag_workbench.studio.services.pipeline.embed_pipeline_service import (
    EmbeddingDocumentService,
)


def test_build_embedded_items_includes_doc_id():
    svc = EmbeddingDocumentService.__new__(EmbeddingDocumentService)
    items = EmbeddingDocumentService._build_embedded_items(
        svc,
        preprocessed_docs=[{"content": "hello", "chunk_id": "c1"}],
        embeddings=[[0.1, 0.2]],
        chunks_info_map={"c1": {"token_count": 1}},
        metadata_id="meta1",
        dimension=2,
        tokenizer_path=None,
        doc_id="doc_abc",
    )
    assert len(items) == 1
    assert items[0]["doc_id"] == "doc_abc"
    assert items[0]["ref_chunk_id"] == "c1"

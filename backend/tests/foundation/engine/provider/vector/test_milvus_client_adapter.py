from unittest.mock import MagicMock

from foundation.engine.provider.vector.milvus_client_adapter import (
    MilvusClientCollection,
    register_milvus_client,
)


def test_search_exposes_milvus_client_entity_fields_as_attributes():
    client = MagicMock()
    client.search.return_value = [[{
        "id": 42,
        "distance": 0.93,
        "entity": {"content": "历飞雨修行功法", "embedding_id": "chunk-1"},
    }]]
    register_milvus_client("adapter-result-test", client)

    hit = MilvusClientCollection("knowledge_news", using="adapter-result-test").search(
        data=[[0.1, 0.2]],
        anns_field="vector",
        param={"metric_type": "COSINE"},
        limit=1,
    )[0][0]

    assert hit.id == 42
    assert hit.entity.id == 42
    assert hit.entity.content == "历飞雨修行功法"
    assert hit.entity.embedding_id == "chunk-1"

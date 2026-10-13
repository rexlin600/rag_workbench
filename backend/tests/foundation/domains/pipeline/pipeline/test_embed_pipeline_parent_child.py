"""
测试文档嵌入服务的父子切块（Small-to-Big）支持

验证场景：
- mean 模式：父块不送 embed API，父向量 = 子块向量均值 L2 归一化
- 子块 parent_id 重写为父块 embedding_id
- embed 模式：父块照常送 API
- 无子块的父块回退 API 嵌入
- _l2_normalized_mean 归一化正确
- 流式版本 started 事件 total 以实际送 API 文本数为准
"""

import math
from unittest.mock import MagicMock, patch

import pytest


def _make_embedding_model():
    m = MagicMock()
    m.dimensions = [4]
    m.is_enabled = True
    m.is_local = False
    m.tokenizer_path = None
    m.max_input_length = None
    m.model_display_name = "Test Embedding"
    return m


def _make_parent_child_source(parent_vector_mode="mean"):
    return {
        "metadata": {
            "id": "chunk_meta_id",
            "doc_id": "doc789",
            "doc_name": "law.txt",
            "doc_category": "txt",
            "doc_size": 100,
            "chunk": {
                "chunk_code": "parent_child",
                "chunk_name": "父子切块",
                "chunk_params": {"parent_vector_mode": parent_vector_mode},
                "chunk_duration": 0.1,
                "total": 3,
            },
        },
        "chunks": [
            {"id": "p1", "content": "父块全文：第一条内容完整版", "token_count": 20, "chunk_level": "parent", "parent_id": None},
            {"id": "c1", "content": "子块一", "token_count": 5, "chunk_level": "child", "parent_id": "p1"},
            {"id": "c2", "content": "子块二", "token_count": 5, "chunk_level": "child", "parent_id": "p1"},
        ],
    }


def _run_embed(source, embed_side_effect):
    from foundation.domains.pipeline.services.embed_pipeline_service import (
        EmbeddingDocumentService,
    )

    mock_strategy = MagicMock()
    mock_strategy.embed_batch.side_effect = embed_side_effect

    mock_factory = MagicMock()
    mock_factory.create.return_value = mock_strategy

    with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=_make_embedding_model()), \
         patch.object(EmbeddingDocumentService, "_load_chunked_document", return_value=source), \
         patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory", mock_factory), \
         patch("foundation.domains.pipeline.services.embed_pipeline_service.write_jsonl_file_streaming", create=True), \
         patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
        service = EmbeddingDocumentService(embed_dir="/tmp/test_embed_pc")
        result = service.embed_document(
            source_type="chunked",
            source_id="chunk_meta_id",
            provider="test",
            model_name="test-model",
            db=MagicMock(),
        )
    return result, mock_strategy


class TestL2NormalizedMean:
    def test_mean_and_normalization(self):
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            _l2_normalized_mean,
        )
        result = _l2_normalized_mean([[1.0, 0.0], [0.0, 1.0]])
        norm = math.sqrt(sum(v * v for v in result))
        assert norm == pytest.approx(1.0)
        assert result[0] == pytest.approx(result[1])

    def test_single_vector(self):
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            _l2_normalized_mean,
        )
        result = _l2_normalized_mean([[3.0, 4.0]])
        assert result == pytest.approx([0.6, 0.8])


class TestMeanMode:
    def test_parent_not_sent_to_api(self):
        source = _make_parent_child_source("mean")
        child_vectors = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]
        result, mock_strategy = _run_embed(source, [child_vectors])

        # 仅两个子块送 API
        called_texts = mock_strategy.embed_batch.call_args[0][0]
        assert called_texts == ["子块一", "子块二"]

        embeddings = result["embeddings"]
        assert len(embeddings) == 3

        parent_item = embeddings[0]
        assert parent_item["chunk_level"] == "parent"
        assert parent_item["parent_id"] is None
        # 父向量 = 子块均值归一化
        expected = [0.5, 0.5, 0.0, 0.0]
        norm = math.sqrt(sum(v * v for v in expected))
        expected = [v / norm for v in expected]
        assert parent_item["vector"] == pytest.approx(expected)

    def test_child_parent_id_rewritten_to_embedding_id(self):
        source = _make_parent_child_source("mean")
        child_vectors = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]
        result, _ = _run_embed(source, [child_vectors])

        embeddings = result["embeddings"]
        parent_embedding_id = embeddings[0]["id"]
        for child_item in embeddings[1:]:
            assert child_item["chunk_level"] == "child"
            assert child_item["parent_id"] == parent_embedding_id
            assert child_item["parent_id"].endswith("_1")

    def test_parent_content_preserved_fulltext(self):
        source = _make_parent_child_source("mean")
        child_vectors = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]
        result, _ = _run_embed(source, [child_vectors])
        assert result["embeddings"][0]["content"] == "父块全文：第一条内容完整版"


class TestEmbedMode:
    def test_parent_sent_to_api(self):
        source = _make_parent_child_source("embed")
        all_vectors = [[0.5] * 4, [1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]
        result, mock_strategy = _run_embed(source, [all_vectors])

        called_texts = mock_strategy.embed_batch.call_args[0][0]
        assert called_texts == ["父块全文：第一条内容完整版", "子块一", "子块二"]
        assert result["embeddings"][0]["vector"] == pytest.approx([0.5] * 4)


class TestEdgeCases:
    def test_parent_without_children_falls_back_to_api(self):
        source = _make_parent_child_source("mean")
        # 移除所有子块：父块应回退 API 嵌入
        source["chunks"] = [source["chunks"][0]]
        source["metadata"]["chunk"]["total"] = 1
        result, mock_strategy = _run_embed(source, [[[0.7] * 4]])

        called_texts = mock_strategy.embed_batch.call_args[0][0]
        assert called_texts == ["父块全文：第一条内容完整版"]
        assert result["embeddings"][0]["vector"] == pytest.approx([0.7] * 4)

    def test_plain_chunked_source_unaffected(self):
        """普通切块 JSONL（无 chunk_level）走原有全量 API 路径"""
        source = _make_parent_child_source("mean")
        for chunk in source["chunks"]:
            chunk.pop("chunk_level", None)
            chunk.pop("parent_id", None)
        vectors = [[0.1] * 4, [0.2] * 4, [0.3] * 4]
        result, mock_strategy = _run_embed(source, [vectors])

        called_texts = mock_strategy.embed_batch.call_args[0][0]
        assert len(called_texts) == 3
        for item in result["embeddings"]:
            assert item["chunk_level"] is None
            assert item["parent_id"] is None


class TestStreamTotals:
    def test_started_total_excludes_mean_parents(self):
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        source = _make_parent_child_source("mean")
        mock_strategy = MagicMock()
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 1
        mock_strategy.embed_batch_stream.return_value = iter([
            (0, 2, [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]),
        ])
        mock_factory = MagicMock()
        mock_factory.create.return_value = mock_strategy

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=_make_embedding_model()), \
             patch.object(EmbeddingDocumentService, "_load_chunked_document", return_value=source), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory", mock_factory), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            service = EmbeddingDocumentService(embed_dir="/tmp/test_embed_pc_stream")
            events = list(service.embed_document_stream(
                source_type="chunked",
                source_id="chunk_meta_id",
                provider="test",
                model_name="test-model",
                db=MagicMock(),
            ))

        started = next(e for e in events if e["type"] == "started")
        assert started["total"] == 2          # 仅子块送 API
        assert started["total_items"] == 3    # 全部条目数
        assert started["parent_aggregated"] == 1

        batch_events = [e for e in events if e["type"] == "batch"]
        assert all(e["total"] == 2 for e in batch_events)

        done = next(e for e in events if e["type"] == "done")
        assert len(done["data"]["embeddings"]) == 3

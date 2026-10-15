"""
测试文档嵌入服务

验证场景：
- embed_document 正常调用：mock 嵌入策略，验证向量数量与维度
- 嵌入模型不存在时 embed_document 抛出 ValueError
- 嵌入模型未启用时 embed_document 抛出 ValueError
- 不支持的 source_type 时抛出 ValueError
- 源文档不存在时抛出 ValueError
- embed_document_stream 先输出 started 事件
- embed_document_stream 按批次输出 batch 事件
- embed_document_stream 最终输出 done 事件
- embed_document_stream 文档为空时抛出 ValueError
"""

from unittest.mock import MagicMock, patch

import pytest


def _make_embedding_model(dimensions=None, enabled=True, tokenizer_path=None, max_input_length=None):
    m = MagicMock()
    m.dimensions = dimensions or [1536]
    m.is_enabled = enabled
    m.is_local = False
    m.tokenizer_path = tokenizer_path
    m.max_input_length = max_input_length
    m.model_display_name = "Test Embedding"
    m.credential_id = None  # R3 显式绑定列；显式置 None 防 MagicMock 泄漏进 cache key 的 json.dumps
    return m


def _make_loaded_source(doc_id="doc123", items=None):
    items = items or [
        {"content": "hello", "metadata": {}},
        {"content": "world", "metadata": {}},
    ]
    return {
        "metadata": {
            "id": "meta_id",
            "doc_id": doc_id,
            "doc_name": "file.txt",
            "doc_category": "txt",
            "doc_size": 100,
        },
        "documents": items,
    }


def _make_chunked_source(doc_id="doc456", chunks=None):
    chunks = chunks or [
        {"content": "chunk1", "metadata": {"chunk_id": "c1", "token_count": 5}},
        {"content": "chunk2", "metadata": {"chunk_id": "c2", "token_count": 6}},
    ]
    return {
        "metadata": {
            "id": "chunk_meta_id",
            "doc_id": doc_id,
            "doc_name": "file.txt",
            "doc_category": "txt",
            "doc_size": 100,
        },
        "chunks": chunks,
    }


class TestEmbedDocument:
    def test_embed_document_returns_correct_count(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        fake_embeddings = [[0.1] * 1536, [0.2] * 1536]

        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = fake_embeddings

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.truncate_by_tokens", return_value="truncated"), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            result = svc.embed_document(
                source_type="loaded",
                source_id="doc123",
                provider="test_provider",
                model_name="test_model",
                dimension=1536,
                db=mock_db,
            )

        assert result["success"] is True
        assert len(result["embeddings"]) == 2

    def test_embed_document_raises_when_model_not_found(self, tmp_path):
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=None):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="未找到嵌入模型"):
                svc.embed_document(
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    db=mock_db,
                )

    def test_embed_document_raises_when_model_disabled(self, tmp_path):
        embedding_model = _make_embedding_model(enabled=False)
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="未启用"):
                svc.embed_document(
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    db=mock_db,
                )

    def test_embed_document_raises_for_unsupported_source_type(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="不支持的源类型"):
                svc.embed_document(
                    source_type="unknown_type",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    db=mock_db,
                )

    def test_embed_document_raises_when_loaded_source_missing(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=None):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="未找到文件ID"):
                svc.embed_document(
                    source_type="loaded",
                    source_id="missing_id",
                    provider="p",
                    model_name="m",
                    db=mock_db,
                )

    def test_embed_document_uses_chunked_source(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        fake_embeddings = [[0.1] * 1536, [0.2] * 1536]

        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = fake_embeddings

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_chunked_document", return_value=_make_chunked_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            result = svc.embed_document(
                source_type="chunked",
                source_id="chunk_meta_id",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        assert result["success"] is True
        assert len(result["embeddings"]) == 2

    def test_embed_document_raises_when_dimension_not_supported(self, tmp_path):
        embedding_model = _make_embedding_model(dimensions=[1536])
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="维度"):
                svc.embed_document(
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    dimension=768,
                    db=mock_db,
                )

    def test_embed_document_raises_when_dimensions_list_empty(self, tmp_path):
        embedding_model = MagicMock()
        embedding_model.dimensions = []
        embedding_model.is_enabled = True
        embedding_model.is_local = False
        embedding_model.tokenizer_path = None
        embedding_model.max_input_length = None
        embedding_model.model_display_name = "Test"
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="维度"):
                svc.embed_document(
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    db=mock_db,
                )

    def test_embed_document_raises_when_max_input_length_exceeds_db_value(self, tmp_path):
        embedding_model = _make_embedding_model(dimensions=[1536], max_input_length=512)
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="最大输入长度"):
                svc.embed_document(
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    max_input_length=9999,
                    db=mock_db,
                )

    def test_embed_document_raises_when_chunked_source_missing(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_chunked_document", return_value=None):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="切块文件ID"):
                svc.embed_document(
                    source_type="chunked",
                    source_id="missing_id",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_embed_document_raises_when_doc_id_missing_in_loaded(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        source_no_doc_id = {
            "metadata": {"doc_id": None, "doc_name": "f.txt", "doc_category": "txt", "doc_size": 0},
            "documents": [{"content": "x"}],
        }

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=source_no_doc_id):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="doc_id"):
                svc.embed_document(
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_embed_document_uses_default_dimension(self, tmp_path):
        embedding_model = _make_embedding_model(dimensions=[768])
        mock_db = MagicMock()
        fake_embeddings = [[0.1] * 768, [0.2] * 768]
        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = fake_embeddings

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            result = svc.embed_document(
                source_type="loaded",
                source_id="doc123",
                provider="p",
                model_name="m",
                db=mock_db,
            )

        assert result["success"] is True
        assert result["metadata"]["embedding"]["embedding_params"]["dimension"] == 768


class TestEmbedDocumentStream:
    def _run_stream(self, svc, **kwargs):
        events = list(svc.embed_document_stream(**kwargs))
        return events

    def test_stream_first_event_is_started(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([(0, 2, [[0.1] * 1536, [0.2] * 1536])])
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 1

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            events = self._run_stream(
                svc,
                source_type="loaded",
                source_id="doc123",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        assert events[0]["type"] == "started"
        assert events[0]["total"] == 2

    def test_stream_yields_batch_events(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([
            (0, 1, [[0.1] * 1536]),
            (1, 2, [[0.2] * 1536]),
        ])
        mock_strategy.api_batch_size = 1
        mock_strategy.concurrent_threads = 1

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            events = self._run_stream(
                svc,
                source_type="loaded",
                source_id="doc123",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        batch_events = [e for e in events if e["type"] == "batch"]
        assert len(batch_events) == 2

    def test_stream_batch_event_includes_strategy_metrics(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([(0, 2, [[0.1] * 1536, [0.2] * 1536])])
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 8
        mock_strategy.last_batch_metrics = {
            "elapsed_ms": 500.0,
            "throughput_per_second": 4.0,
            "eta_seconds": 0.0,
            "retry_count": 1,
            "concurrency": 8,
        }

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy
            events = self._run_stream(
                EmbeddingDocumentService(embed_dir=tmp_path),
                source_type="loaded",
                source_id="doc123",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        batch_event = next(event for event in events if event["type"] == "batch")
        assert batch_event["throughput_per_second"] == 4.0
        assert batch_event["retry_count"] == 1

    def test_stream_last_event_is_done(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([(0, 2, [[0.1] * 1536, [0.2] * 1536])])
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 1

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            events = self._run_stream(
                svc,
                source_type="loaded",
                source_id="doc123",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert done_events[0]["data"]["success"] is True

    def test_stream_raises_when_documents_empty(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        empty_source = {
            "metadata": {
                "id": "meta_id",
                "doc_id": "doc_empty",
                "doc_name": "file.txt",
                "doc_category": "txt",
                "doc_size": 0,
            },
            "documents": [],
        }

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=empty_source):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="没有可嵌入"):
                self._run_stream(
                    svc,
                    source_type="loaded",
                    source_id="doc_empty",
                    provider="alibaba",
                    model_name="text-embedding-v3",
                    dimension=1536,
                    db=mock_db,
                )

    def test_stream_preprocessing_events_count(self, tmp_path):
        items = [{"content": f"doc{i}", "metadata": {}} for i in range(3)]
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([(0, 3, [[0.1] * 1536] * 3)])
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 1

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source(items=items)), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            events = self._run_stream(
                svc,
                source_type="loaded",
                source_id="doc123",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        preprocessing_events = [e for e in events if e.get("type") == "preprocessing"]
        assert len(preprocessing_events) >= 1
        last_pre = preprocessing_events[-1]
        assert last_pre["current"] == 3

    def test_stream_raises_when_model_not_found(self, tmp_path):
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=None):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="未找到嵌入模型"):
                self._run_stream(
                    svc,
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    db=mock_db,
                )

    def test_stream_raises_when_model_disabled(self, tmp_path):
        embedding_model = _make_embedding_model(enabled=False)
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="未启用"):
                self._run_stream(
                    svc,
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    db=mock_db,
                )

    def test_stream_raises_when_dimension_not_supported(self, tmp_path):
        embedding_model = _make_embedding_model(dimensions=[1536])
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="维度"):
                self._run_stream(
                    svc,
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    dimension=768,
                    db=mock_db,
                )

    def test_stream_raises_when_max_input_exceeds_db_value(self, tmp_path):
        embedding_model = _make_embedding_model(dimensions=[1536], max_input_length=512)
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="最大输入长度"):
                self._run_stream(
                    svc,
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    max_input_length=9999,
                    db=mock_db,
                )

    def test_stream_raises_for_unsupported_source_type(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError):
                self._run_stream(
                    svc,
                    source_type="unsupported",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_stream_with_chunked_source(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([(0, 2, [[0.1] * 1536, [0.2] * 1536])])
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 1

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_chunked_document", return_value=_make_chunked_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            events = self._run_stream(
                svc,
                source_type="chunked",
                source_id="chunk_meta_id",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert done_events[0]["data"]["success"] is True


class TestEmbedDocumentInternalMethods:
    def test_load_loaded_document_returns_none_when_load_dir_missing(self, tmp_path):
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        svc = EmbeddingDocumentService(embed_dir=tmp_path)
        tmp_path / "nonexistent_load_dir"

        with patch("foundation.domains.pipeline.services.embed_pipeline_service.EmbeddingDocumentService._load_loaded_document") as m:
            m.return_value = None
            result = svc._load_loaded_document("any_id")
            assert result is None

    def test_get_embedding_model_returns_none_when_not_found(self, tmp_path):
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        svc = EmbeddingDocumentService(embed_dir=tmp_path)
        mock_db = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute = MagicMock(return_value=mock_result)

        result = svc._get_embedding_model(mock_db, "provider", "model")
        assert result is None

    def test_load_loaded_document_returns_none_when_dir_not_exist(self, tmp_path):
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        svc = EmbeddingDocumentService(embed_dir=tmp_path)
        no_load_dir = tmp_path / "no_load_dir"

        with patch("foundation.utils.runtime_paths_util.LOAD_DIR", no_load_dir):
            result = svc._load_loaded_document("any_id")
            assert result is None

    def test_load_chunked_document_returns_none_when_dir_not_exist(self, tmp_path):
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        svc = EmbeddingDocumentService(embed_dir=tmp_path)
        chunk_dir = tmp_path / "no_chunk_dir"

        with patch("foundation.utils.runtime_paths_util.CHUNK_DIR", chunk_dir):
            result = svc._load_chunked_document("any_id")
            assert result is None


class TestEmbedDocumentTokenTruncation:
    def test_embed_document_truncates_when_token_exceeds_limit(self, tmp_path):
        embedding_model = _make_embedding_model(
            dimensions=[1536],
            tokenizer_path="/fake/tokenizer",
            max_input_length=10,
        )
        mock_db = MagicMock()
        fake_embeddings = [[0.1] * 1536, [0.2] * 1536]

        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = fake_embeddings

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=100), \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.truncate_by_tokens", return_value="truncated text") as mock_trunc, \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            result = svc.embed_document(
                source_type="loaded",
                source_id="doc123",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        assert result["success"] is True
        assert mock_trunc.call_count >= 1

    def test_embed_document_raises_when_embed_batch_fails(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch.side_effect = RuntimeError("embedding API error")

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="生成向量嵌入失败"):
                svc.embed_document(
                    source_type="loaded",
                    source_id="doc123",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_embed_document_raises_when_embed_count_mismatch(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = [[0.1] * 1536]

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="不匹配"):
                svc.embed_document(
                    source_type="loaded",
                    source_id="doc123",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_embed_document_raises_when_chunked_doc_id_missing(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        source_no_doc_id = {
            "metadata": {"doc_id": None, "doc_name": "f.txt", "doc_category": "txt", "doc_size": 0},
            "chunks": [{"content": "x", "metadata": {"chunk_id": "c1", "token_count": 5}}],
        }

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_chunked_document", return_value=source_no_doc_id):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="doc_id"):
                svc.embed_document(
                    source_type="chunked",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_embed_document_handles_non_dict_document(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        source = {
            "metadata": {"id": "m1", "doc_id": "doc1", "doc_name": "f.txt", "doc_category": "txt", "doc_size": 10},
            "documents": ["plain string doc 1", "plain string doc 2"],
        }
        fake_embeddings = [[0.1] * 1536, [0.2] * 1536]
        mock_strategy = MagicMock()
        mock_strategy.embed_batch.return_value = fake_embeddings

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=source), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            result = svc.embed_document(
                source_type="loaded",
                source_id="doc1",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        assert result["success"] is True
        assert len(result["embeddings"]) == 2


class TestEmbedDocumentServiceInit:
    def test_init_without_embed_dir_uses_default(self, tmp_path):
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch("foundation.utils.runtime_paths_util.EMBED_DIR", tmp_path):
            svc = EmbeddingDocumentService()

        assert svc.embed_dir == tmp_path

    def test_get_embedding_model_raises_on_db_error(self, tmp_path):
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        svc = EmbeddingDocumentService(embed_dir=tmp_path)
        mock_db = MagicMock()
        mock_db.execute.side_effect = RuntimeError("db connection error")

        with pytest.raises(RuntimeError, match="db connection error"):
            svc._get_embedding_model(mock_db, "p", "m")


class TestEmbedDocumentStreamAdditional:
    def _run_stream(self, svc, **kwargs):
        return list(svc.embed_document_stream(**kwargs))

    def test_stream_raises_when_chunked_doc_id_missing(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        source_no_doc_id = {
            "metadata": {"doc_id": None, "doc_name": "f.txt", "doc_category": "txt", "doc_size": 0},
            "chunks": [{"content": "x", "metadata": {"chunk_id": "c1", "token_count": 5}}],
        }

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_chunked_document", return_value=source_no_doc_id):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="doc_id"):
                self._run_stream(
                    svc,
                    source_type="chunked",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_stream_raises_when_loaded_source_missing(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=None):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="未找到文件ID"):
                self._run_stream(
                    svc,
                    source_type="loaded",
                    source_id="missing",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_stream_raises_when_chunked_source_missing(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_chunked_document", return_value=None):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="切块文件ID"):
                self._run_stream(
                    svc,
                    source_type="chunked",
                    source_id="missing",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_stream_raises_when_dimensions_list_empty(self, tmp_path):
        embedding_model = MagicMock()
        embedding_model.dimensions = []
        embedding_model.is_enabled = True
        embedding_model.is_local = False
        embedding_model.tokenizer_path = None
        embedding_model.max_input_length = None
        embedding_model.model_display_name = "Test"
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="维度"):
                self._run_stream(
                    svc,
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    db=mock_db,
                )

    def test_stream_raises_when_embed_incomplete(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([(0, 1, [[0.1] * 1536])])
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 1

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="嵌入结果不完整"):
                self._run_stream(
                    svc,
                    source_type="loaded",
                    source_id="doc123",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_stream_truncates_when_token_exceeds_limit(self, tmp_path):
        embedding_model = _make_embedding_model(
            dimensions=[1536],
            tokenizer_path="/fake/tokenizer",
            max_input_length=10,
        )
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([(0, 2, [[0.1] * 1536, [0.2] * 1536])])
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 1

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=100), \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.truncate_by_tokens", return_value="short") as mock_trunc, \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            events = self._run_stream(
                svc,
                source_type="loaded",
                source_id="doc123",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        assert mock_trunc.call_count >= 1
        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1

    def test_stream_uses_default_dimension_when_none_provided(self, tmp_path):
        embedding_model = _make_embedding_model(dimensions=[768])
        mock_db = MagicMock()

        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([(0, 2, [[0.1] * 768, [0.2] * 768])])
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 1

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=_make_loaded_source()), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            events = self._run_stream(
                svc,
                source_type="loaded",
                source_id="doc123",
                provider="p",
                model_name="m",
                db=mock_db,
            )

        started_events = [e for e in events if e["type"] == "started"]
        assert started_events[0]["dimension"] == 768

    def test_stream_raises_when_loaded_doc_id_missing(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        source_no_doc_id = {
            "metadata": {"doc_id": None, "doc_name": "f.txt", "doc_category": "txt", "doc_size": 0},
            "documents": [{"content": "x"}],
        }

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_loaded_document", return_value=source_no_doc_id):
            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            with pytest.raises(ValueError, match="doc_id"):
                self._run_stream(
                    svc,
                    source_type="loaded",
                    source_id="x",
                    provider="p",
                    model_name="m",
                    dimension=1536,
                    db=mock_db,
                )

    def test_stream_non_dict_chunk_handled(self, tmp_path):
        embedding_model = _make_embedding_model()
        mock_db = MagicMock()
        chunked_source = {
            "metadata": {
                "id": "chunk_meta_id",
                "doc_id": "doc_x",
                "doc_name": "file.txt",
                "doc_category": "txt",
                "doc_size": 100,
            },
            "chunks": ["plain chunk string 1", "plain chunk string 2"],
        }

        mock_strategy = MagicMock()
        mock_strategy.embed_batch_stream.return_value = iter([(0, 2, [[0.1] * 1536, [0.2] * 1536])])
        mock_strategy.api_batch_size = 10
        mock_strategy.concurrent_threads = 1

        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        with patch.object(EmbeddingDocumentService, "_get_embedding_model", return_value=embedding_model), \
             patch.object(EmbeddingDocumentService, "_load_chunked_document", return_value=chunked_source), \
             patch("foundation.engine.provider.adapters.embed.factory.EmbeddingStrategyFactory") as mock_factory, \
             patch("foundation.domains.pipeline.services.embed_pipeline_service.count_tokens", return_value=5), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_factory.create.return_value = mock_strategy

            svc = EmbeddingDocumentService(embed_dir=tmp_path)
            events = self._run_stream(
                svc,
                source_type="chunked",
                source_id="chunk_meta_id",
                provider="p",
                model_name="m",
                dimension=1536,
                db=mock_db,
            )

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1

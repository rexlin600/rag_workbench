"""
测试向量存储服务

验证场景：
- store_vectors 正常调用：mock 向量库策略，验证批次写入调用次数
- _read_embedded_document_in_batches 使用 tmp_path 创建真实 JSONL 文件，验证分批逻辑
- _parse_vector_db_parameters 解析列表格式参数
- _read_metadata_from_file 读取第一行 metadata
- store_vectors 向量库未找到时抛出 ValueError
- store_vectors 向量库未启用时抛出 ValueError
- store_vectors 文件不存在时抛出 ValueError
- store_vectors_stream 输出 batch 事件和 done 事件
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


def _make_vector_db(enabled=True, name="Milvus"):
    db = MagicMock()
    db.enable = enabled
    db.provider = "Milvus"
    db.vector_db_name = name
    db.parameters = [{"name": "host", "value": "localhost"}, {"name": "port", "value": "19530"}]
    return db


def _write_embed_jsonl(path: Path, item_count: int) -> Path:
    file = path / "embed_test.jsonl"
    metadata = {
        "id": "embed_meta_id",
        "doc_id": "doc123",
        "doc_name": "test.txt",
        "embedding": {
            "provider_code": "test",
            "embedding_model": "m",
            "embedding_model_name": "Test Model",
            "embedding_params": {"dimension": 1536},
            "total": item_count,
        },
    }
    with open(file, "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "metadata", **metadata}) + "\n")
        for i in range(item_count):
            item = {
                "id": f"eid_{i}",
                "content": f"content_{i}",
                "vector": [0.1] * 1536,
                "dimension": 1536,
            }
            f.write(json.dumps({"type": "document", **item}) + "\n")
    return file


class TestParseVectorDbParameters:
    def test_parse_list_parameters(self):
        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        params = [
            {"name": "host", "value": "localhost"},
            {"name": "port", "value": "19530"},
        ]
        result = svc._parse_vector_db_parameters(params)
        assert result == {"host": "localhost", "port": "19530"}

    def test_parse_dict_parameters_returns_as_is(self):
        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        params = {"host": "remote", "port": 19530}
        result = svc._parse_vector_db_parameters(params)
        assert result == {"host": "remote", "port": 19530}

    def test_parse_empty_list_returns_empty_dict(self):
        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        result = svc._parse_vector_db_parameters([])
        assert result == {}


class TestReadMetadataFromFile:
    def test_reads_metadata_from_first_line(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=2)

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        svc.logger = MagicMock()
        metadata = svc._read_metadata_from_file(file)

        assert metadata is not None
        assert metadata["id"] == "embed_meta_id"
        assert metadata["embedding"]["total"] == 2

    def test_returns_none_for_empty_file(self, tmp_path):
        file = tmp_path / "empty.jsonl"
        file.write_text("")

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        svc.logger = MagicMock()
        result = svc._read_metadata_from_file(file)
        assert result is None


class TestReadEmbeddedDocumentInBatches:
    def test_yields_correct_batch_count(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=10)

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        svc.logger = MagicMock()

        batches = list(svc._read_embedded_document_in_batches(file, batch_size=3))
        assert len(batches) == 4
        assert len(batches[0]) == 3
        assert len(batches[-1]) == 1

    def test_yields_all_items(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=5)

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        svc.logger = MagicMock()

        batches = list(svc._read_embedded_document_in_batches(file, batch_size=10))
        assert len(batches) == 1
        assert len(batches[0]) == 5

    def test_each_item_contains_content_and_vector(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=2)

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        svc.logger = MagicMock()

        batches = list(svc._read_embedded_document_in_batches(file, batch_size=10))
        item = batches[0][0]
        assert "content" in item
        assert "vector" in item


class TestStoreVectors:
    def test_store_vectors_calls_batch_insert(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=6)
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        mock_strategy = MagicMock()
        mock_strategy.batch_insert_vectors.return_value = 2
        mock_strategy.flush.return_value = None

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db), \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.VectorStoreStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.SyncCollectionMetadataService") as mock_meta_svc, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.write_jsonl_file"):
            mock_factory.get_strategy.return_value = mock_strategy
            meta_instance = MagicMock()
            meta_instance.is_hybrid_enabled.return_value = False
            meta_instance.upsert_collection_metadata.return_value = None
            mock_meta_svc.return_value = meta_instance

            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            result = svc.store_vectors(
                file_path=str(file),
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                dimension=1536,
                batch_size=2,
                db=mock_db,
            )

        assert result["success"] is True
        assert mock_strategy.batch_insert_vectors.call_count == 3
        assert result["stored_count"] == 6

    def test_store_vectors_applies_field_map_and_strips_record(self, tmp_path):
        file = tmp_path / "embed_record.jsonl"
        metadata = {
            "id": "embed_meta_id",
            "doc_id": "doc123",
            "doc_name": "chapters.jsonl",
            "embedding": {
                "provider_code": "test",
                "embedding_model": "m",
                "embedding_model_name": "Test Model",
                "embedding_params": {"dimension": 8},
                "total": 1,
            },
        }
        item = {
            "id": "eid_0",
            "content": "第3章",
            "vector": [0.1] * 8,
            "dimension": 8,
            "record": {"title": "出山", "no": "3"},
        }
        with open(file, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "metadata", **metadata}) + "\n")
            handle.write(json.dumps({"type": "document", **item}) + "\n")

        mock_strategy = MagicMock()
        mock_strategy.batch_insert_vectors.return_value = 1
        mock_strategy.flush.return_value = None
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=_make_vector_db()), \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.VectorStoreStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.SyncCollectionMetadataService") as mock_meta_svc, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.write_jsonl_file"):
            mock_factory.get_strategy.return_value = mock_strategy
            meta_instance = MagicMock()
            meta_instance.is_hybrid_enabled.return_value = False
            meta_instance.upsert_collection_metadata.return_value = None
            mock_meta_svc.return_value = meta_instance

            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            svc.store_vectors(
                file_path=str(file),
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                dimension=8,
                batch_size=10,
                db=mock_db,
                field_map={"book_title": "title", "chapter_no": "no"},
                schema_types={"book_title": "string", "chapter_no": "int"},
            )

        written = mock_strategy.batch_insert_vectors.call_args[0][1]
        assert written[0]["book_title"] == "出山"
        assert written[0]["chapter_no"] == 3
        assert "record" not in written[0]

    def test_store_vectors_raises_when_db_not_found(self, tmp_path):
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=None):
            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            with pytest.raises(ValueError, match="未找到向量数据库"):
                svc.store_vectors(
                    file_path="any.jsonl",
                    provider="Milvus",
                    vector_db_name="Milvus",
                    collection_name="col",
                    dimension=1536,
                    db=mock_db,
                )

    def test_store_vectors_raises_when_db_disabled(self, tmp_path):
        mock_db = MagicMock()
        vector_db = _make_vector_db(enabled=False)

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db):
            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            with pytest.raises(ValueError, match="未启用"):
                svc.store_vectors(
                    file_path="any.jsonl",
                    provider="Milvus",
                    vector_db_name="Milvus",
                    collection_name="col",
                    dimension=1536,
                    db=mock_db,
                )

    def test_store_vectors_raises_when_file_not_exists(self, tmp_path):
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db):
            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            with pytest.raises(ValueError, match="文件不存在"):
                svc.store_vectors(
                    file_path=str(tmp_path / "nonexistent.jsonl"),
                    provider="Milvus",
                    vector_db_name="Milvus",
                    collection_name="col",
                    dimension=1536,
                    db=mock_db,
                )


class TestStoreVectorsStream:
    def test_stream_yields_batch_and_done_events(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=4)
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        mock_strategy = MagicMock()
        mock_strategy.batch_insert_vectors.return_value = 2
        mock_strategy.flush.return_value = None

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db), \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.VectorStoreStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.SyncCollectionMetadataService") as mock_meta_svc, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.write_jsonl_file"):
            mock_factory.get_strategy.return_value = mock_strategy
            meta_instance = MagicMock()
            meta_instance.is_hybrid_enabled.return_value = False
            meta_instance.upsert_collection_metadata.return_value = None
            mock_meta_svc.return_value = meta_instance

            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            events = list(svc.store_vectors_stream(
                file_path=str(file),
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                dimension=1536,
                batch_size=2,
                db=mock_db,
            ))

        batch_events = [e for e in events if e["type"] == "batch"]
        done_events = [e for e in events if e["type"] == "done"]
        assert len(batch_events) == 2
        assert len(done_events) == 1
        assert done_events[0]["stored_count"] == 4

    def test_stream_done_event_contains_total_count(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=3)
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        mock_strategy = MagicMock()
        mock_strategy.batch_insert_vectors.return_value = 3
        mock_strategy.flush.return_value = None

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db), \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.VectorStoreStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.SyncCollectionMetadataService") as mock_meta_svc, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.write_jsonl_file"):
            mock_factory.get_strategy.return_value = mock_strategy
            meta_instance = MagicMock()
            meta_instance.is_hybrid_enabled.return_value = False
            meta_instance.upsert_collection_metadata.return_value = None
            mock_meta_svc.return_value = meta_instance

            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            events = list(svc.store_vectors_stream(
                file_path=str(file),
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                dimension=1536,
                batch_size=10,
                db=mock_db,
            ))

        done = next(e for e in events if e["type"] == "done")
        assert done["total_count"] == 3


class TestStoreVectorsEdgeCases:
    def test_store_vectors_raises_when_file_has_wrong_suffix(self, tmp_path):
        mock_db = MagicMock()
        vector_db = _make_vector_db()
        wrong_file = tmp_path / "embed.txt"
        wrong_file.write_text("some content")

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db):
            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            with pytest.raises(ValueError, match="格式不正确"):
                svc.store_vectors(
                    file_path=str(wrong_file),
                    provider="Milvus",
                    vector_db_name="Milvus",
                    collection_name="col",
                    dimension=1536,
                    db=mock_db,
                )

    def test_store_vectors_raises_when_metadata_is_none(self, tmp_path):
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        bad_file = tmp_path / "bad_meta.jsonl"
        bad_file.write_text(json.dumps({"type": "other", "data": {}}) + "\n")

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db):
            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            with pytest.raises(ValueError, match="无法读取"):
                svc.store_vectors(
                    file_path=str(bad_file),
                    provider="Milvus",
                    vector_db_name="Milvus",
                    collection_name="col",
                    dimension=1536,
                    db=mock_db,
                )

    def test_store_vectors_handles_batch_failure_gracefully(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=4)
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        mock_strategy = MagicMock()
        mock_strategy.batch_insert_vectors.side_effect = RuntimeError("insert failed")
        mock_strategy.flush.return_value = None

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db), \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.VectorStoreStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.SyncCollectionMetadataService") as mock_meta_svc, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.write_jsonl_file"):
            mock_factory.get_strategy.return_value = mock_strategy
            meta_instance = MagicMock()
            meta_instance.is_hybrid_enabled.return_value = False
            mock_meta_svc.return_value = meta_instance

            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            result = svc.store_vectors(
                file_path=str(file),
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                dimension=1536,
                batch_size=2,
                db=mock_db,
            )

        assert result["failed_count"] > 0
        assert result["stored_count"] == 0

    def test_store_vectors_uses_embedded_dimension_when_mismatch(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=2)
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        mock_strategy = MagicMock()
        mock_strategy.batch_insert_vectors.return_value = 2
        mock_strategy.flush.return_value = None

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db), \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.VectorStoreStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.SyncCollectionMetadataService") as mock_meta_svc, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.write_jsonl_file"):
            mock_factory.get_strategy.return_value = mock_strategy
            meta_instance = MagicMock()
            meta_instance.is_hybrid_enabled.return_value = False
            meta_instance.upsert_collection_metadata.return_value = None
            mock_meta_svc.return_value = meta_instance

            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            result = svc.store_vectors(
                file_path=str(file),
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                dimension=512,
                batch_size=10,
                db=mock_db,
            )

        assert result["dimension"] == 1536

    def test_store_vectors_without_db_session(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=2)
        vector_db = _make_vector_db()

        mock_strategy = MagicMock()
        mock_strategy.batch_insert_vectors.return_value = 2
        mock_strategy.flush.return_value = None

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db), \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.VectorStoreStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.write_jsonl_file"):
            mock_factory.get_strategy.return_value = mock_strategy

            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            result = svc.store_vectors(
                file_path=str(file),
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                dimension=1536,
                batch_size=10,
                db=None,
            )

        assert result["success"] is True


class TestVectorStoreInit:
    def test_init_without_args_uses_defaults(self, tmp_path):
        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch("rag_workbench.utils.runtime_paths_util.EMBED_DIR", tmp_path), \
             patch("rag_workbench.utils.runtime_paths_util.STORE_LOG_DIR", tmp_path):
            svc = VectorStoreService()

        assert svc.embed_dir == tmp_path
        assert svc.log_dir == tmp_path


class TestStoreVectorsStreamEdgeCases:
    def test_stream_raises_when_db_not_found(self, tmp_path):
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=None):
            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            with pytest.raises(ValueError, match="未找到向量数据库"):
                list(svc.store_vectors_stream(
                    file_path="any.jsonl",
                    provider="Milvus",
                    vector_db_name="Milvus",
                    collection_name="col",
                    dimension=1536,
                    db=mock_db,
                ))

    def test_stream_raises_when_db_disabled(self, tmp_path):
        mock_db = MagicMock()
        vector_db = _make_vector_db(enabled=False)

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db):
            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            with pytest.raises(ValueError, match="未启用"):
                list(svc.store_vectors_stream(
                    file_path="any.jsonl",
                    provider="Milvus",
                    vector_db_name="Milvus",
                    collection_name="col",
                    dimension=1536,
                    db=mock_db,
                ))

    def test_stream_raises_when_file_not_exists(self, tmp_path):
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db):
            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            with pytest.raises(ValueError, match="文件不存在"):
                list(svc.store_vectors_stream(
                    file_path=str(tmp_path / "nonexistent.jsonl"),
                    provider="Milvus",
                    vector_db_name="Milvus",
                    collection_name="col",
                    dimension=1536,
                    db=mock_db,
                ))

    def test_stream_handles_batch_failure_gracefully(self, tmp_path):
        file = _write_embed_jsonl(tmp_path, item_count=4)
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        mock_strategy = MagicMock()
        mock_strategy.batch_insert_vectors.side_effect = RuntimeError("insert failed")

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db), \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.VectorStoreStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.vector_store_pipeline_service.SyncCollectionMetadataService") as mock_meta_svc:
            mock_factory.get_strategy.return_value = mock_strategy
            meta_instance = MagicMock()
            meta_instance.is_hybrid_enabled.return_value = False
            mock_meta_svc.return_value = meta_instance

            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            events = list(svc.store_vectors_stream(
                file_path=str(file),
                provider="Milvus",
                vector_db_name="Milvus",
                collection_name="test_col",
                dimension=1536,
                batch_size=2,
                db=mock_db,
            ))

        done = next(e for e in events if e["type"] == "done")
        assert done["failed_count"] > 0
        assert done["stored_count"] == 0

    def test_stream_raises_when_metadata_is_none(self, tmp_path):
        mock_db = MagicMock()
        vector_db = _make_vector_db()

        bad_file = tmp_path / "bad_meta.jsonl"
        bad_file.write_text(json.dumps({"type": "other", "data": {}}) + "\n")

        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        with patch.object(VectorStoreService, "_get_vector_database", return_value=vector_db):
            svc = VectorStoreService(embed_dir=tmp_path, log_dir=tmp_path)
            with pytest.raises(ValueError, match="无法读取"):
                list(svc.store_vectors_stream(
                    file_path=str(bad_file),
                    provider="Milvus",
                    vector_db_name="Milvus",
                    collection_name="col",
                    dimension=1536,
                    db=mock_db,
                ))


class TestParseVectorDbParametersEdgeCases:
    def test_parse_list_with_none_value_skips_entry(self):
        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        params = [
            {"name": "host", "value": "localhost"},
            {"value": "orphan"},
        ]
        result = svc._parse_vector_db_parameters(params)
        assert "host" in result

    def test_parse_none_input_returns_empty_dict(self):
        from rag_workbench.studio.services.pipeline.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService.__new__(VectorStoreService)
        result = svc._parse_vector_db_parameters(None)
        assert result == {}

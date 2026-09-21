"""
测试文档切块服务

验证场景：
- chunk_document 正常调用：mock chunk 策略，验证输出 chunks 结构
- _load_document_by_id 未找到文件时 chunk_document 抛出 ValueError
- 已加载文档缺少 loader_id 时抛出 ValueError
- 已加载文档缺少 doc_id 时抛出 ValueError
- chunks 列表包含 chunk_id / content / word_count / token_count 字段
"""

from unittest.mock import MagicMock, patch

import pytest


def _make_chunk_record(code="fixed_size"):
    record = MagicMock()
    record.display_name = "Fixed Size"
    record.parameters = []
    record.chunk_strategy_code = code
    return record


def _make_chunk_instance(chunks):
    inst = MagicMock()
    inst.chunk.return_value = chunks


    return inst


def _make_doc_chunk(content: str):
    doc = MagicMock()
    doc.content = content
    return doc


def _loaded_doc_fixture(doc_id="abcd1234", loader_id="plain_text"):
    return {
        "metadata": {
            "id": "meta_id",
            "doc_id": doc_id,
            "doc_name": "test.txt",
            "doc_category": "txt",
            "doc_size": 1024,
            "loading": {"loading_code": loader_id},
        },
        "documents": [
            {"content": "first chunk content", "metadata": {}},
            {"content": "second chunk content", "metadata": {}},
        ],
    }


class TestChunkDocument:
    def test_chunk_document_returns_success(self, tmp_path):
        chunks = [_make_doc_chunk("part1"), _make_doc_chunk("part2")]
        chunk_record = _make_chunk_record()
        chunk_instance = _make_chunk_instance(chunks)
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkConfigurationService") as mock_chunk_cfg, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.count_tokens", return_value=10), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_chunk_cfg.get_chunk_strategy_by_code_sync.return_value = chunk_record
            mock_factory.create.return_value = chunk_instance

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="fixed_size",
                db=mock_db,
            )

        assert result["success"] is True
        assert "chunks" in result
        # 流式写入后返回空列表，实际数据通过 JSONL 文件分页读取
        assert result["chunks"] == []

    def test_chunk_document_raises_when_file_not_found(self, tmp_path):
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=None):
            svc = ChunkDocumentService(chunk_dir=tmp_path)
            with pytest.raises(ValueError, match="未找到文件ID"):
                svc.chunk_document(
                    file_id="notexist",
                    chunk_strategy_code="fixed_size",
                    db=mock_db,
                )

    def test_chunk_document_raises_when_loader_id_missing(self, tmp_path):
        broken_doc = {
            "metadata": {
                "id": "m",
                "doc_id": "d",
                "doc_name": "f.txt",
                "doc_category": "txt",
                "doc_size": 0,
                "loading": {},
            },
            "documents": [{"content": "x", "metadata": {}}],
        }
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=broken_doc):
            svc = ChunkDocumentService(chunk_dir=tmp_path)
            with pytest.raises(ValueError, match="加载器ID"):
                svc.chunk_document(
                    file_id="d",
                    chunk_strategy_code="fixed_size",
                    db=mock_db,
                )

    def test_chunk_document_raises_when_doc_id_missing(self, tmp_path):
        broken_doc = {
            "metadata": {
                "id": "m",
                "doc_id": None,
                "doc_name": "f.txt",
                "doc_category": "txt",
                "doc_size": 0,
                "loading": {"loading_code": "plain_text"},
            },
            "documents": [{"content": "x", "metadata": {}}],
        }
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        chunk_record = _make_chunk_record()
        chunk_instance = _make_chunk_instance([])

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=broken_doc), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkConfigurationService") as mock_chunk_cfg, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.extract_default_values", return_value={}):
            mock_chunk_cfg.get_chunk_strategy_by_code_sync.return_value = chunk_record
            mock_factory.create.return_value = chunk_instance

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            with pytest.raises(ValueError, match="doc_id"):
                svc.chunk_document(
                    file_id="xx",
                    chunk_strategy_code="fixed_size",
                    db=mock_db,
                )

    def test_chunk_document_result_chunks_have_required_fields(self, tmp_path):
        chunks = [_make_doc_chunk("chunk content")]
        chunk_record = _make_chunk_record()
        chunk_instance = _make_chunk_instance(chunks)
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )
        from rag_workbench.utils.datahub.file_util import read_jsonl_items

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkConfigurationService") as mock_chunk_cfg, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.count_tokens", return_value=5):
            mock_chunk_cfg.get_chunk_strategy_by_code_sync.return_value = chunk_record
            mock_factory.create.return_value = chunk_instance

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="fixed_size",
                db=mock_db,
            )

        # 流式写入后从 JSONL 文件读取验证 flat 格式
        from pathlib import Path
        written_items = read_jsonl_items(Path(result["file_path"]), page=1, page_size=10)
        assert len(written_items) == 1
        item = written_items[0]
        assert "id" in item
        assert "content" in item
        assert "word_count" in item
        assert "token_count" in item

    def test_chunk_document_metadata_contains_strategy_code(self, tmp_path):
        chunks = [_make_doc_chunk("c")]
        chunk_record = _make_chunk_record("sentence_split")
        chunk_instance = _make_chunk_instance(chunks)
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkConfigurationService") as mock_chunk_cfg, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.count_tokens", return_value=3), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_chunk_cfg.get_chunk_strategy_by_code_sync.return_value = chunk_record
            mock_factory.create.return_value = chunk_instance

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="sentence_split",
                db=mock_db,
            )

        assert result["metadata"]["chunk"]["chunk_code"] == "sentence_split"

    def test_chunk_document_result_has_file_path(self, tmp_path):
        chunks = [_make_doc_chunk("c1"), _make_doc_chunk("c2")]
        chunk_record = _make_chunk_record()
        chunk_instance = _make_chunk_instance(chunks)
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkConfigurationService") as mock_chunk_cfg, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.count_tokens", return_value=10), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_chunk_cfg.get_chunk_strategy_by_code_sync.return_value = chunk_record
            mock_factory.create.return_value = chunk_instance

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="fixed_size",
                db=mock_db,
            )

        assert "file_path" in result
        assert "filename" in result

    def test_chunk_document_with_zero_chunks_logs_ok(self, tmp_path):
        chunk_record = _make_chunk_record()
        chunk_instance = _make_chunk_instance([])
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkConfigurationService") as mock_chunk_cfg, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.ChunkStrategyFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.studio.services.pipeline.chunk_pipeline_service.count_tokens", return_value=0), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file_streaming"):
            mock_chunk_cfg.get_chunk_strategy_by_code_sync.return_value = chunk_record
            mock_factory.create.return_value = chunk_instance

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="fixed_size",
                db=mock_db,
            )

        assert result["success"] is True
        assert result["chunks"] == []

    def test_record_strategy_rejected_for_plain_text(self, tmp_path):
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()):
            svc = ChunkDocumentService(chunk_dir=tmp_path)
            with pytest.raises(ValueError, match="按记录切分需要每条文档带结构化 record"):
                svc.chunk_document(
                    file_id="abcd1234",
                    chunk_strategy_code="record",
                    db=mock_db,
                )


class TestChunkDocumentLoadById:
    def test_load_document_by_id_returns_none_when_dir_missing(self, tmp_path):
        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        svc = ChunkDocumentService(chunk_dir=tmp_path)
        no_load_dir = tmp_path / "no_load_dir"

        with patch("rag_workbench.utils.runtime_paths_util.LOAD_DIR", no_load_dir):
            result = svc._load_document_by_id("any_id")
            assert result is None

    def test_load_document_by_id_returns_none_when_no_match(self, tmp_path):
        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        load_dir = tmp_path / "loaded"
        load_dir.mkdir()

        svc = ChunkDocumentService(chunk_dir=tmp_path)

        with patch("rag_workbench.utils.runtime_paths_util.LOAD_DIR", load_dir):
            result = svc._load_document_by_id("no_such_id")
            assert result is None

    def test_load_document_by_id_returns_data_when_match(self, tmp_path):
        import json

        from rag_workbench.studio.services.pipeline.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        load_dir = tmp_path / "loaded"
        load_dir.mkdir()

        doc_id = "test_doc_123"
        metadata = {
            "doc_id": doc_id,
            "doc_name": "test.txt",
            "doc_category": "txt",
            "doc_size": 100,
            "id": "meta_id",
            "loading": {"loading_code": "text_loader"},
        }
        items = [{"content": "hello", "metadata": {}}]

        jsonl_file = load_dir / "test_doc.jsonl"
        with jsonl_file.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "metadata", "data": metadata}) + "\n")
            for item in items:
                fh.write(json.dumps({"type": "document", "data": item}) + "\n")

        svc = ChunkDocumentService(chunk_dir=tmp_path)

        with patch("rag_workbench.utils.runtime_paths_util.LOAD_DIR", load_dir):
            with patch("rag_workbench.utils.datahub.file_util.read_jsonl_metadata", return_value=metadata), \
                 patch("rag_workbench.utils.datahub.file_util.read_jsonl_file", return_value={"metadata": metadata, "items": items}):
                result = svc._load_document_by_id(doc_id)

        assert result is not None
        assert result["metadata"]["doc_id"] == doc_id

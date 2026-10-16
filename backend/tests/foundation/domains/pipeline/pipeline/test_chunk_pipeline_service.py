"""
测试文档切块服务

阶段 2 · 目录表退役：默认参数 / 展示名改从 ChunkStrategyFactory 代码目录
解析（display_name / default_parameters），不再回读 kb_chunking_strategies
（顺修原表缺 layered / no_chunk 行导致的查表 None 崩溃）。

验证场景：
- chunk_document 正常调用：mock chunk 策略，验证输出 chunks 结构
- chunk_document 未注册策略码：显式 ValueError（旧链路 AttributeError 崩）
- layered / no_chunk：真实代码目录兜底可用（原目录表缺行崩溃的回归测试）
- _load_document_by_id 未找到文件时 chunk_document 抛出 ValueError
- 已加载文档缺少 loader_id / doc_id 时抛出 ValueError
- chunks 列表包含 chunk_id / content / word_count / token_count 字段
"""

from unittest.mock import MagicMock, patch

import pytest

_SERVICE_MODULE = "foundation.domains.pipeline.services.chunk_pipeline_service"


def _mock_strategy_factory(display_name="Fixed Size", default_params=None):
    factory = MagicMock()
    factory.display_name.return_value = display_name
    factory.default_parameters.return_value = default_params or {}
    return factory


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


class TestResolveStrategyCatalog:
    def test_unknown_strategy_raises_clear_value_error(self, tmp_path):
        """未注册码：显式报错（旧链路查表 None 后 AttributeError 崩溃的回归测试）"""
        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        factory = _mock_strategy_factory(display_name=None)
        svc = ChunkDocumentService(chunk_dir=tmp_path)
        with patch(f"{_SERVICE_MODULE}.ChunkStrategyFactory", factory):
            with pytest.raises(ValueError, match="未在"):
                svc._resolve_strategy_catalog("ghost_strategy")

    def test_real_catalog_covers_all_registered_strategies(self, tmp_path):
        """真实代码目录：6 码（含原目录表缺行的 layered / no_chunk）全部可解析"""
        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory

        svc = ChunkDocumentService(chunk_dir=tmp_path)
        for code in [e["code"] for e in ChunkStrategyFactory.catalog()]:
            display_name, defaults = svc._resolve_strategy_catalog(code)
            assert display_name
            assert isinstance(defaults, dict)


class TestChunkDocument:
    def test_chunk_document_returns_success(self, tmp_path):
        chunks = [_make_doc_chunk("part1"), _make_doc_chunk("part2")]
        chunk_instance = _make_chunk_instance(chunks)
        mock_db = MagicMock()
        factory = _mock_strategy_factory()

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch(f"{_SERVICE_MODULE}.ChunkStrategyFactory", factory), \
             patch(f"{_SERVICE_MODULE}.count_tokens", return_value=10):
            factory.create.return_value = chunk_instance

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
        # 默认参数来源：代码目录 default_parameters
        factory.default_parameters.assert_called_with("fixed_size")
        factory.create.assert_called_once_with(
            "fixed_size", {"name": "Fixed Size", "params": {}}
        )

    def test_chunk_document_unknown_strategy_raises(self, tmp_path):
        """未注册码：显式报错且不再回读目录表"""
        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        factory = _mock_strategy_factory(display_name=None)
        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch(f"{_SERVICE_MODULE}.ChunkStrategyFactory", factory):
            svc = ChunkDocumentService(chunk_dir=tmp_path)
            with pytest.raises(ValueError, match="未在 ChunkStrategyFactory 注册"):
                svc.chunk_document(
                    file_id="abcd1234",
                    chunk_strategy_code="ghost",
                    db=MagicMock(),
                )

    def test_chunk_document_layered_no_table_row(self, tmp_path):
        """layered：原目录表缺行查表 None 崩溃；代码目录兜底后正常切块"""
        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch(f"{_SERVICE_MODULE}.count_tokens", return_value=7):
            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="layered",
                db=MagicMock(),
            )

        assert result["success"] is True
        assert result["metadata"]["chunk"]["chunk_code"] == "layered"

    def test_chunk_document_no_chunk_no_table_row(self, tmp_path):
        """no_chunk：原目录表缺行查表 None 崩溃；代码目录兜底后正常切块"""
        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch(f"{_SERVICE_MODULE}.count_tokens", return_value=7):
            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="no_chunk",
                db=MagicMock(),
            )

        assert result["success"] is True

    def test_chunk_document_raises_when_file_not_found(self, tmp_path):
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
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

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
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

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        factory = _mock_strategy_factory()

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=broken_doc), \
             patch(f"{_SERVICE_MODULE}.ChunkStrategyFactory", factory):
            factory.create.return_value = _make_chunk_instance([])

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            with pytest.raises(ValueError, match="doc_id"):
                svc.chunk_document(
                    file_id="xx",
                    chunk_strategy_code="fixed_size",
                    db=mock_db,
                )

    def test_chunk_document_result_chunks_have_required_fields(self, tmp_path):
        chunks = [_make_doc_chunk("chunk content")]
        factory = _mock_strategy_factory()

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )
        from foundation.utils.datahub.file_util import read_jsonl_items

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch(f"{_SERVICE_MODULE}.ChunkStrategyFactory", factory), \
             patch(f"{_SERVICE_MODULE}.count_tokens", return_value=5):
            factory.create.return_value = _make_chunk_instance(chunks)

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="fixed_size",
                db=MagicMock(),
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
        factory = _mock_strategy_factory()

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch(f"{_SERVICE_MODULE}.ChunkStrategyFactory", factory), \
             patch(f"{_SERVICE_MODULE}.count_tokens", return_value=3), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            factory.create.return_value = _make_chunk_instance(chunks)

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="sentence_split",
                db=MagicMock(),
            )

        assert result["metadata"]["chunk"]["chunk_code"] == "sentence_split"

    def test_chunk_document_result_has_file_path(self, tmp_path):
        chunks = [_make_doc_chunk("c1"), _make_doc_chunk("c2")]
        factory = _mock_strategy_factory()

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch(f"{_SERVICE_MODULE}.ChunkStrategyFactory", factory), \
             patch(f"{_SERVICE_MODULE}.count_tokens", return_value=10), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            factory.create.return_value = _make_chunk_instance(chunks)

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="fixed_size",
                db=MagicMock(),
            )

        assert "file_path" in result
        assert "filename" in result

    def test_chunk_document_with_zero_chunks_logs_ok(self, tmp_path):
        factory = _mock_strategy_factory()

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        with patch.object(ChunkDocumentService, "_load_document_by_id", return_value=_loaded_doc_fixture()), \
             patch(f"{_SERVICE_MODULE}.ChunkStrategyFactory", factory), \
             patch(f"{_SERVICE_MODULE}.count_tokens", return_value=0), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file_streaming"):
            factory.create.return_value = _make_chunk_instance([])

            svc = ChunkDocumentService(chunk_dir=tmp_path)
            result = svc.chunk_document(
                file_id="abcd1234",
                chunk_strategy_code="fixed_size",
                db=MagicMock(),
            )

        assert result["success"] is True
        assert result["chunks"] == []

    def test_record_strategy_rejected_for_plain_text(self, tmp_path):
        mock_db = MagicMock()

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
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
        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        svc = ChunkDocumentService(chunk_dir=tmp_path)
        no_load_dir = tmp_path / "no_load_dir"

        with patch("foundation.utils.runtime_paths_util.LOAD_DIR", no_load_dir):
            result = svc._load_document_by_id("any_id")
            assert result is None

    def test_load_document_by_id_returns_none_when_no_match(self, tmp_path):
        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        load_dir = tmp_path / "loaded"
        load_dir.mkdir()

        svc = ChunkDocumentService(chunk_dir=tmp_path)

        with patch("foundation.utils.runtime_paths_util.LOAD_DIR", load_dir):
            result = svc._load_document_by_id("no_such_id")
            assert result is None

    def test_load_document_by_id_returns_data_when_match(self, tmp_path):
        import json

        from foundation.domains.pipeline.services.chunk_pipeline_service import (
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

        with patch("foundation.utils.runtime_paths_util.LOAD_DIR", load_dir):
            with patch("foundation.utils.datahub.file_util.read_jsonl_metadata", return_value=metadata), \
                 patch("foundation.utils.datahub.file_util.read_jsonl_file", return_value={"metadata": metadata, "items": items}):
                result = svc._load_document_by_id(doc_id)

        assert result is not None
        assert result["metadata"]["doc_id"] == doc_id

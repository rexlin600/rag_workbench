"""
测试文档加载服务

验证场景：
- load_document 正常调用：mock loader 工厂，验证返回结构
- _extract_defaults 从参数列表提取默认值
- load_document_stream 生成 progress / document_batch / done 事件
- load_document_stream 在发生异常时生成 error 事件
- 缺少数据库会话时 stream 立即输出 error 事件
"""

import json
from unittest.mock import MagicMock, patch

import pytest


def _make_loader_record(loader_code="plain_text"):
    record = MagicMock()
    record.loader_code = loader_code
    record.display_name = "Plain Text Loader"
    record.class_path = "some.Loader"
    record.is_enable = True
    record.parameters = [
        {"name": "encoding", "default": "utf-8"},
        {"name": "split_by", "default": "page"},
    ]
    return record


def _make_loader_instance(docs):
    inst = MagicMock()
    inst.name = "Plain Text Loader"
    inst.load.return_value = docs
    return inst


def _make_document(content: str, metadata=None):
    doc = MagicMock()
    doc.content = content
    doc.metadata = metadata or {}
    return doc


class TestExtractDefaults:
    def test_extract_defaults_returns_name_value_map(self):
        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        svc = LoadDocumentService.__new__(LoadDocumentService)
        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values") as mock_ex:
            mock_ex.return_value = {"encoding": "utf-8"}
            result = svc._extract_defaults([{"name": "encoding", "default": "utf-8"}])
        assert result == {"encoding": "utf-8"}

    def test_extract_defaults_none_returns_empty(self):
        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        svc = LoadDocumentService.__new__(LoadDocumentService)
        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values") as mock_ex:
            mock_ex.return_value = {}
            result = svc._extract_defaults(None)
        assert result == {}


class TestLoadDocument:
    def test_load_document_returns_success_structure(self, tmp_path):
        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        docs = [_make_document("hello world"), _make_document("second page")]
        loader_record = _make_loader_record()
        loader_instance = _make_loader_instance(docs)
        mock_db = MagicMock()

        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoadConfigurationService") as mock_cfg, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoaderFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file"):
            mock_cfg.get_document_loader_by_code_sync.return_value = loader_record
            mock_factory.get_loader_class.return_value = None
            mock_factory.create.return_value = loader_instance

            svc = LoadDocumentService(load_dir=tmp_path)
            result = svc.load_document(
                file_path=str(tmp_path / "test.txt"),
                loader_id="plain_text",
                db=mock_db,
            )

        assert result["success"] is True
        assert "filename" in result
        assert "metadata" in result
        assert len(result["documents"]) == 2
        assert result["documents"][0]["content"] == "hello world"
        assert "record" not in result["documents"][0]

    def test_load_document_keeps_structured_record(self, tmp_path):
        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        docs = [_make_document("第3章", {"record": {"chapter_no": 3, "title": "出山"}})]
        loader_record = _make_loader_record("json_loader")
        loader_instance = _make_loader_instance(docs)
        mock_db = MagicMock()

        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoadConfigurationService") as mock_cfg, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoaderFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file"):
            mock_cfg.get_document_loader_by_code_sync.return_value = loader_record
            mock_factory.get_loader_class.return_value = None
            mock_factory.create.return_value = loader_instance

            svc = LoadDocumentService(load_dir=tmp_path)
            result = svc.load_document(
                file_path=str(tmp_path / "chapters.jsonl"),
                loader_id="json_loader",
                db=mock_db,
            )

        assert result["documents"][0]["record"] == {"chapter_no": 3, "title": "出山"}

    def test_load_document_writes_file(self, tmp_path):
        docs = [_make_document("content")]
        loader_record = _make_loader_record()
        loader_instance = _make_loader_instance(docs)
        mock_db = MagicMock()

        written_calls = []

        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoadConfigurationService") as mock_cfg, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoaderFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file", side_effect=lambda **kw: written_calls.append(kw)):
            mock_cfg.get_document_loader_by_code_sync.return_value = loader_record
            mock_factory.get_loader_class.return_value = None
            mock_factory.create.return_value = loader_instance

            svc = LoadDocumentService(load_dir=tmp_path)
            svc.load_document(file_path=str(tmp_path / "doc.pdf"), loader_id="plain_text", db=mock_db)

        assert len(written_calls) == 1

    def test_load_document_metadata_contains_loader_id(self, tmp_path):
        docs = [_make_document("text")]
        loader_record = _make_loader_record("my_loader")
        loader_instance = _make_loader_instance(docs)
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoadConfigurationService") as mock_cfg, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoaderFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file"):
            mock_cfg.get_document_loader_by_code_sync.return_value = loader_record
            mock_factory.get_loader_class.return_value = None
            mock_factory.create.return_value = loader_instance

            svc = LoadDocumentService(load_dir=tmp_path)
            result = svc.load_document(file_path=str(tmp_path / "f.txt"), loader_id="my_loader", db=mock_db)

        assert result["metadata"]["loading"]["loading_code"] == "my_loader"

    def test_load_document_merges_default_and_custom_params(self, tmp_path):
        docs = [_make_document("x")]
        loader_record = _make_loader_record()
        loader_instance = _make_loader_instance(docs)
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoadConfigurationService") as mock_cfg, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoaderFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values", return_value={"encoding": "utf-8"}), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file"):
            mock_cfg.get_document_loader_by_code_sync.return_value = loader_record
            mock_factory.get_loader_class.return_value = None
            mock_factory.create.return_value = loader_instance

            svc = LoadDocumentService(load_dir=tmp_path)
            result = svc.load_document(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                loader_params={"split_by": "sentence"},
                db=mock_db,
            )

        params = result["metadata"]["loading"]["loading_params"]
        assert params["encoding"] == "utf-8"
        assert params["split_by"] == "sentence"


class TestLoadDocumentStream:
    @pytest.mark.asyncio
    async def test_stream_yields_error_when_db_is_none(self, tmp_path):
        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        svc = LoadDocumentService(load_dir=tmp_path)
        events = []
        async for event in svc.load_document_stream(
            file_path="any.txt",
            loader_id="plain_text",
            db=None,
        ):
            events.append(json.loads(event))

        assert events[0]["type"] == "error"
        assert "数据库会话" in events[0]["message"]

    @pytest.mark.asyncio
    async def test_stream_yields_progress_and_done_events(self, tmp_path):
        docs = [_make_document("page1"), _make_document("page2")]
        loader_record = _make_loader_record()
        loader_instance = _make_loader_instance(docs)
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoadConfigurationService") as mock_cfg, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoaderFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file"):
            mock_cfg.get_document_loader_by_code_sync.return_value = loader_record
            mock_factory.get_loader_class.return_value = None
            mock_factory.create.return_value = loader_instance

            svc = LoadDocumentService(load_dir=tmp_path)
            events = []
            async for event in svc.load_document_stream(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                db=mock_db,
                batch_size=10,
            ):
                events.append(json.loads(event))

        types = [e["type"] for e in events]
        assert "progress" in types
        assert "done" in types

    @pytest.mark.asyncio
    async def test_stream_yields_document_batch_events(self, tmp_path):
        docs = [_make_document(f"doc{i}") for i in range(5)]
        loader_record = _make_loader_record()
        loader_instance = _make_loader_instance(docs)
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoadConfigurationService") as mock_cfg, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoaderFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file"):
            mock_cfg.get_document_loader_by_code_sync.return_value = loader_record
            mock_factory.get_loader_class.return_value = None
            mock_factory.create.return_value = loader_instance

            svc = LoadDocumentService(load_dir=tmp_path)
            events = []
            async for event in svc.load_document_stream(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                db=mock_db,
                batch_size=3,
            ):
                events.append(json.loads(event))

        batch_events = [e for e in events if e["type"] == "document_batch"]
        assert len(batch_events) == 2
        assert sum(e["batch_size"] for e in batch_events) == 5

    @pytest.mark.asyncio
    async def test_stream_yields_error_on_exception(self, tmp_path):
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoadConfigurationService") as mock_cfg:
            mock_cfg.get_document_loader_by_code_sync.side_effect = RuntimeError("db error")

            svc = LoadDocumentService(load_dir=tmp_path)
            events = []
            async for event in svc.load_document_stream(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                db=mock_db,
            ):
                events.append(json.loads(event))

        error_events = [e for e in events if e["type"] == "error"]
        assert len(error_events) == 1
        assert "db error" in error_events[0]["message"]

    @pytest.mark.asyncio
    async def test_stream_done_event_contains_metadata(self, tmp_path):
        docs = [_make_document("content")]
        loader_record = _make_loader_record()
        loader_instance = _make_loader_instance(docs)
        mock_db = MagicMock()

        from rag_workbench.studio.services.pipeline.load_pipeline_service import LoadDocumentService

        with patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoadConfigurationService") as mock_cfg, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.LoaderFactory") as mock_factory, \
             patch("rag_workbench.studio.services.pipeline.load_pipeline_service.extract_default_values", return_value={}), \
             patch("rag_workbench.utils.datahub.file_util.write_jsonl_file"):
            mock_cfg.get_document_loader_by_code_sync.return_value = loader_record
            mock_factory.get_loader_class.return_value = None
            mock_factory.create.return_value = loader_instance

            svc = LoadDocumentService(load_dir=tmp_path)
            events = []
            async for event in svc.load_document_stream(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                db=mock_db,
            ):
                events.append(json.loads(event))

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert "metadata" in done_events[0]
        assert done_events[0]["total_documents"] == 1

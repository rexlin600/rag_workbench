"""
测试文档加载服务

阶段 2 · 目录表退役：默认参数 / 展示名 / class_path 改从 LoaderFactory
代码目录解析（metadata / default_parameters），不再回读 kb_document_loaders。

验证场景：
- load_document 正常调用：mock loader 工厂，验证返回结构
- load_document 未注册加载器码：显式 ValueError（旧链路查表 None 后 AttributeError 崩）
- load_document_stream 生成 progress / document_batch / done 事件
- load_document_stream 在发生异常时生成 error 事件
- 缺少数据库会话时 stream 立即输出 error 事件
"""

import json
from unittest.mock import MagicMock, patch

import pytest

_SERVICE_MODULE = "foundation.domains.pipeline.services.load_pipeline_service"


_DEFAULT_META = {
    "display_name": "Plain Text Loader",
    "description": "desc",
    "class_path": "some.Loader",
    "parameters": [{"name": "encoding", "default": "utf-8"}],
}


def _mock_loader_factory(
    metadata=None,
    default_params=None,
    loader_instance=None,
):
    """构造 LoaderFactory 替身（目录元数据 + 实例创建）；metadata=None 表示未知码"""
    factory = MagicMock()
    factory.metadata.return_value = metadata if metadata is not None else _DEFAULT_META
    factory.default_parameters.return_value = (
        default_params if default_params is not None else {"encoding": "utf-8"}
    )
    factory.get_loader_class.return_value = None
    factory.create.return_value = loader_instance
    return factory


def _unknown_loader_factory():
    """metadata 返回 None（未注册码）的替身"""
    factory = MagicMock()
    factory.metadata.return_value = None
    factory.default_parameters.return_value = {}
    factory.get_loader_class.return_value = None
    return factory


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


class TestResolveLoaderCatalog:
    def test_unknown_loader_raises_clear_value_error(self, tmp_path):
        """未注册码：显式报错（旧链路 AttributeError 崩溃的回归测试）"""
        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        factory = _unknown_loader_factory()
        svc = LoadDocumentService(load_dir=tmp_path)
        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory):
            with pytest.raises(ValueError, match="未在"):
                svc._resolve_loader_catalog("ghost_loader")

    def test_known_loader_returns_metadata_and_defaults(self, tmp_path):
        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        factory = _mock_loader_factory(
            metadata={"display_name": "TextLoader", "class_path": "x.Y", "parameters": []},
            default_params={"encoding": "utf-8"},
        )
        svc = LoadDocumentService(load_dir=tmp_path)
        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory):
            metadata, defaults = svc._resolve_loader_catalog("text_loader")
        assert metadata["display_name"] == "TextLoader"
        assert defaults == {"encoding": "utf-8"}

    def test_real_catalog_resolves_registered_codes(self, tmp_path):
        """真实代码目录：种子 15 码全部可解析（不依赖目录表）"""
        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService
        from foundation.engine.processing.loader.factory import LoaderFactory

        svc = LoadDocumentService(load_dir=tmp_path)
        for code in [e["code"] for e in LoaderFactory.catalog()]:
            metadata, _ = svc._resolve_loader_catalog(code)
            assert metadata["display_name"]

    def test_real_catalog_unknown_code_raises(self, tmp_path):
        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        svc = LoadDocumentService(load_dir=tmp_path)
        with pytest.raises(ValueError, match="LoaderFactory"):
            svc._resolve_loader_catalog("no_such_loader")


class TestLoadDocument:
    def test_load_document_returns_success_structure(self, tmp_path):
        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        docs = [_make_document("hello world"), _make_document("second page")]
        loader_instance = _make_loader_instance(docs)
        mock_db = MagicMock()
        factory = _mock_loader_factory(loader_instance=loader_instance)

        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file"):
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
        # 展示名来自代码目录
        factory.metadata.assert_called_once_with("plain_text")
        factory.default_parameters.assert_called_with("plain_text")

    def test_load_document_unknown_loader_raises(self, tmp_path):
        """未注册码：load_document 直接显式报错（非 AttributeError）"""
        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        factory = _unknown_loader_factory()
        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory):
            svc = LoadDocumentService(load_dir=tmp_path)
            with pytest.raises(ValueError, match="未在 LoaderFactory 注册"):
                svc.load_document(
                    file_path=str(tmp_path / "test.txt"),
                    loader_id="ghost",
                    db=MagicMock(),
                )

    def test_load_document_keeps_structured_record(self, tmp_path):
        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        docs = [_make_document("第3章", {"record": {"chapter_no": 3, "title": "出山"}})]
        loader_instance = _make_loader_instance(docs)
        factory = _mock_loader_factory(loader_instance=loader_instance)

        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file"):
            svc = LoadDocumentService(load_dir=tmp_path)
            result = svc.load_document(
                file_path=str(tmp_path / "chapters.jsonl"),
                loader_id="json_loader",
                db=MagicMock(),
            )

        assert result["documents"][0]["record"] == {"chapter_no": 3, "title": "出山"}

    def test_load_document_writes_file(self, tmp_path):
        docs = [_make_document("content")]
        loader_instance = _make_loader_instance(docs)
        factory = _mock_loader_factory(loader_instance=loader_instance)

        written_calls = []

        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file", side_effect=lambda **kw: written_calls.append(kw)):
            svc = LoadDocumentService(load_dir=tmp_path)
            svc.load_document(file_path=str(tmp_path / "doc.pdf"), loader_id="plain_text", db=MagicMock())

        assert len(written_calls) == 1

    def test_load_document_metadata_contains_loader_id(self, tmp_path):
        docs = [_make_document("text")]
        loader_instance = _make_loader_instance(docs)
        factory = _mock_loader_factory(loader_instance=loader_instance)

        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file"):
            svc = LoadDocumentService(load_dir=tmp_path)
            result = svc.load_document(file_path=str(tmp_path / "f.txt"), loader_id="my_loader", db=MagicMock())

        assert result["metadata"]["loading"]["loading_code"] == "my_loader"

    def test_load_document_merges_default_and_custom_params(self, tmp_path):
        docs = [_make_document("x")]
        loader_instance = _make_loader_instance(docs)
        factory = _mock_loader_factory(
            default_params={"encoding": "utf-8"},
            loader_instance=loader_instance,
        )

        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file"):
            svc = LoadDocumentService(load_dir=tmp_path)
            result = svc.load_document(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                loader_params={"split_by": "sentence"},
                db=MagicMock(),
            )

        params = result["metadata"]["loading"]["loading_params"]
        assert params["encoding"] == "utf-8"
        assert params["split_by"] == "sentence"


class TestLoadDocumentStream:
    @pytest.mark.asyncio
    async def test_stream_yields_error_when_db_is_none(self, tmp_path):
        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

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
    async def test_stream_yields_error_for_unknown_loader(self, tmp_path):
        """未注册码：stream 输出清晰 error 事件（旧链路 AttributeError 文案）"""
        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        factory = _unknown_loader_factory()
        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory):
            svc = LoadDocumentService(load_dir=tmp_path)
            events = []
            async for event in svc.load_document_stream(
                file_path=str(tmp_path / "f.txt"),
                loader_id="ghost",
                db=MagicMock(),
            ):
                events.append(json.loads(event))

        error_events = [e for e in events if e["type"] == "error"]
        assert len(error_events) == 1
        assert "未在 LoaderFactory 注册" in error_events[0]["message"]

    @pytest.mark.asyncio
    async def test_stream_yields_progress_and_done_events(self, tmp_path):
        docs = [_make_document("page1"), _make_document("page2")]
        loader_instance = _make_loader_instance(docs)
        factory = _mock_loader_factory(loader_instance=loader_instance)

        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file"):
            svc = LoadDocumentService(load_dir=tmp_path)
            events = []
            async for event in svc.load_document_stream(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                db=MagicMock(),
                batch_size=10,
            ):
                events.append(json.loads(event))

        types = [e["type"] for e in events]
        assert "progress" in types
        assert "done" in types

    @pytest.mark.asyncio
    async def test_stream_yields_document_batch_events(self, tmp_path):
        docs = [_make_document(f"doc{i}") for i in range(5)]
        loader_instance = _make_loader_instance(docs)
        factory = _mock_loader_factory(loader_instance=loader_instance)

        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file"):
            svc = LoadDocumentService(load_dir=tmp_path)
            events = []
            async for event in svc.load_document_stream(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                db=MagicMock(),
                batch_size=3,
            ):
                events.append(json.loads(event))

        batch_events = [e for e in events if e["type"] == "document_batch"]
        assert len(batch_events) == 2
        assert sum(e["batch_size"] for e in batch_events) == 5

    @pytest.mark.asyncio
    async def test_stream_yields_error_on_exception(self, tmp_path):
        factory = _mock_loader_factory()
        factory.metadata.side_effect = RuntimeError("db error")

        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory):
            svc = LoadDocumentService(load_dir=tmp_path)
            events = []
            async for event in svc.load_document_stream(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                db=MagicMock(),
            ):
                events.append(json.loads(event))

        error_events = [e for e in events if e["type"] == "error"]
        assert len(error_events) == 1
        assert "db error" in error_events[0]["message"]

    @pytest.mark.asyncio
    async def test_stream_done_event_contains_metadata(self, tmp_path):
        docs = [_make_document("content")]
        loader_instance = _make_loader_instance(docs)
        factory = _mock_loader_factory(loader_instance=loader_instance)

        from foundation.domains.pipeline.services.load_pipeline_service import LoadDocumentService

        with patch(f"{_SERVICE_MODULE}.LoaderFactory", factory), \
             patch("foundation.utils.datahub.file_util.write_jsonl_file"):
            svc = LoadDocumentService(load_dir=tmp_path)
            events = []
            async for event in svc.load_document_stream(
                file_path=str(tmp_path / "f.txt"),
                loader_id="plain_text",
                db=MagicMock(),
            ):
                events.append(json.loads(event))

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert "metadata" in done_events[0]
        assert done_events[0]["total_documents"] == 1

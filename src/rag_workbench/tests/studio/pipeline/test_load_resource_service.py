"""
测试加载文档资源服务

验证场景：
- get_loaded_documents_paginated page=1 返回正确条数（数据源：产物登记表）
- get_loaded_documents_paginated 分页偏移正确（page=2）
- get_loaded_documents_paginated 搜索关键字过滤文档名
- get_loaded_documents_paginated 登记表为空时返回空列表
- get_loaded_document_by_id 找到目标文件返回详情（登记表命中与扫描兜底）
- get_loaded_document_by_id 未找到时返回 None
- delete_loaded_document 删除成功（登记表与扫描兜底两条路径）
- delete_loaded_document 未找到时返回 success=False
- _load_metadata_only 只读取第一行 metadata
"""

from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from rag_workbench.studio.models.pipeline_artifact import PipelineArtifact
from rag_workbench.utils.datahub.file_util import (
    read_jsonl_metadata,
    write_jsonl_file,
)


@pytest.fixture(autouse=True)
def registry_session(monkeypatch, tmp_path):
    """sqlite 登记表会话；get_sync_db 被替换，测试不触碰真实 Postgres"""
    engine = create_engine(f"sqlite:///{tmp_path / 'registry.db'}")
    SQLModel.metadata.create_all(engine, tables=[PipelineArtifact.__table__])
    factory = sessionmaker(bind=engine)
    session = factory()
    monkeypatch.setattr("rag_workbench.core.database.get_sync_db", lambda: session)
    yield session
    session.close()
    engine.dispose()


def _register_file(session, stage: str, file: Path) -> None:
    from rag_workbench.studio.services.pipeline.artifact_registry_service import (
        ArtifactRegistryService,
    )
    ArtifactRegistryService(session).register(stage, read_jsonl_metadata(file), file)


def _write_load_jsonl(directory: Path, filename: str, doc_id: str, item_count: int) -> Path:
    file = directory / filename
    metadata = {
        "id": f"meta_{doc_id}",
        "doc_id": doc_id,
        "doc_name": filename,
        "doc_category": "txt",
        "doc_size": 100,
        "timestamp": "2024-01-01T00:00:00",
        "loading": {
            "loading_code": "plain_text",
            "loading_name": "Plain Text",
            "loading_params": {},
            "loading_duration": 0.1,
            "total": item_count,
        },
    }
    items = [
        {"id": f"{doc_id}_{i}", "content": f"content_{i}", "word_count": 10}
        for i in range(item_count)
    ]
    write_jsonl_file(file_path=file, metadata=metadata, items=items, item_type="document")
    return file


class TestGetLoadedDocumentsPaginated:
    @pytest.mark.asyncio
    async def test_returns_all_files_on_page_1(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        svc = LoadedDocumentService(session=AsyncMock())
        for i in range(3):
            _register_file(registry_session, "load", _write_load_jsonl(tmp_path, f"doc_{i}.jsonl", f"docid{i}", 2))

        result = await svc.get_loaded_documents_paginated(page=1, page_size=10)
        assert result["success"] is True
        assert result["data"].pagination.total == 3
        assert len(result["data"].items) == 3

    @pytest.mark.asyncio
    async def test_pagination_page_2_returns_correct_slice(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        svc = LoadedDocumentService(session=AsyncMock())
        for i in range(5):
            _register_file(registry_session, "load", _write_load_jsonl(tmp_path, f"file_{i}.jsonl", f"d{i}", 1))

        result = await svc.get_loaded_documents_paginated(page=2, page_size=3)
        assert len(result["data"].items) == 2
        assert result["data"].pagination.page == 2
        assert result["data"].pagination.total == 5

    @pytest.mark.asyncio
    async def test_search_filters_by_doc_name(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        svc = LoadedDocumentService(session=AsyncMock())
        for args in [("report_2024.jsonl", "r1", 1), ("invoice_jan.jsonl", "i1", 1), ("report_2025.jsonl", "r2", 1)]:
            _register_file(registry_session, "load", _write_load_jsonl(tmp_path, *args))

        result = await svc.get_loaded_documents_paginated(search="report")
        assert len(result["data"].items) == 2

    @pytest.mark.asyncio
    async def test_returns_empty_when_registry_empty(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        svc = LoadedDocumentService(session=AsyncMock())
        svc._load_dir = tmp_path / "no_such_dir"

        result = await svc.get_loaded_documents_paginated()
        assert result["data"].pagination.total == 0
        assert result["data"].items == []


class TestGetLoadedDocumentById:
    @pytest.mark.asyncio
    async def test_find_document_by_doc_id(self, tmp_path):
        _write_load_jsonl(tmp_path, "target.jsonl", "target_doc_id", 3)
        _write_load_jsonl(tmp_path, "other.jsonl", "other_doc_id", 2)

        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        mock_session = AsyncMock()
        svc = LoadedDocumentService(session=mock_session)
        svc._load_dir = tmp_path

        result = await svc.get_loaded_document_by_id("target_doc_id")
        assert result is not None
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_returns_none_for_missing_doc_id(self, tmp_path):
        _write_load_jsonl(tmp_path, "a.jsonl", "existing_id", 1)

        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        mock_session = AsyncMock()
        svc = LoadedDocumentService(session=mock_session)
        svc._load_dir = tmp_path

        result = await svc.get_loaded_document_by_id("nonexistent_id")
        assert result is None

    @pytest.mark.asyncio
    async def test_pagination_in_detail_response(self, tmp_path):
        _write_load_jsonl(tmp_path, "large.jsonl", "large_doc", 5)

        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        mock_session = AsyncMock()
        svc = LoadedDocumentService(session=mock_session)
        svc._load_dir = tmp_path

        result = await svc.get_loaded_document_by_id("large_doc", page=1, page_size=3)
        assert result["pagination"]["total"] == 5
        assert len(result["data"].documents) == 3


class TestDeleteLoadedDocument:
    @pytest.mark.asyncio
    async def test_delete_success_via_registry(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        svc = LoadedDocumentService(session=AsyncMock())
        _register_file(registry_session, "load", _write_load_jsonl(tmp_path, "to_delete.jsonl", "delete_me", 1))

        result = await svc.delete_loaded_document("delete_me")
        assert result["success"] is True
        assert not (tmp_path / "to_delete.jsonl").exists()

    @pytest.mark.asyncio
    async def test_delete_scan_fallback_when_not_registered(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        svc = LoadedDocumentService(session=AsyncMock())
        svc._load_dir = tmp_path
        _write_load_jsonl(tmp_path, "legacy.jsonl", "legacy_id", 1)

        # 未登记的存量文件走目录扫描兜底
        result = await svc.delete_loaded_document("legacy_id")
        assert result["success"] is True
        assert not (tmp_path / "legacy.jsonl").exists()

    @pytest.mark.asyncio
    async def test_delete_blocked_by_downstream(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.artifact_registry_service import (
            ArtifactRegistryService,
        )
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        svc = LoadedDocumentService(session=AsyncMock())
        load_file = _write_load_jsonl(tmp_path, "parent.jsonl", "parent_id", 1)
        _register_file(registry_session, "load", load_file)
        chunk_meta = {
            "id": "chunk_of_parent",
            "doc_id": "parent_id",
            "doc_name": "parent.jsonl",
            "timestamp": "2024-01-01T00:00:01",
            "chunk": {"chunk_code": "simple", "chunk_name": "递归切块", "chunk_params": {}, "chunk_duration": 0.1, "total": 2},
        }
        chunk_file = tmp_path / "child.jsonl"
        write_jsonl_file(file_path=chunk_file, metadata=chunk_meta, items=[], item_type="document")
        ArtifactRegistryService(registry_session).register("chunk", chunk_meta, chunk_file)

        result = await svc.delete_loaded_document("parent_id", cascade=False)
        assert result["success"] is False
        assert "下游产物" in result["message"]
        assert load_file.exists()

        # cascade=True 级联删除下游
        result = await svc.delete_loaded_document("parent_id", cascade=True)
        assert result["success"] is True
        assert result["cascade_deleted"] == 1
        assert not chunk_file.exists()

    @pytest.mark.asyncio
    async def test_delete_returns_failure_when_not_found(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        svc = LoadedDocumentService(session=AsyncMock())
        svc._load_dir = tmp_path

        result = await svc.delete_loaded_document("no_such_id")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_deleted_file_no_longer_visible_in_list(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        svc = LoadedDocumentService(session=AsyncMock())
        _register_file(registry_session, "load", _write_load_jsonl(tmp_path, "visible.jsonl", "visible_id", 1))

        await svc.delete_loaded_document("visible_id")
        result = await svc.get_loaded_documents_paginated()
        assert result["data"].pagination.total == 0


class TestLoadMetadataOnly:
    def test_reads_metadata_from_jsonl(self, tmp_path):
        file = _write_load_jsonl(tmp_path, "meta_test.jsonl", "meta_doc_id", 2)

        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        mock_session = AsyncMock()
        svc = LoadedDocumentService(session=mock_session)
        svc._load_dir = tmp_path

        metadata = svc._load_metadata_only(file)
        assert metadata is not None
        assert metadata["doc_id"] == "meta_doc_id"

    def test_returns_none_for_nonexistent_file(self, tmp_path):
        from rag_workbench.studio.services.pipeline.load_resource_service import (
            LoadedDocumentService,
        )

        mock_session = AsyncMock()
        svc = LoadedDocumentService(session=mock_session)
        svc._load_dir = tmp_path

        result = svc._load_metadata_only(tmp_path / "nonexistent.jsonl")
        assert result is None

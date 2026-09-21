"""
测试切块文档资源服务

验证场景：
- get_chunked_documents_paginated 返回正确分页结构
- get_chunked_documents_paginated 搜索关键字过滤
- get_chunked_documents_paginated 目录不存在时返回空列表
- get_chunked_document_by_id 通过 id 字段找到详情
- get_chunked_document_by_id 未找到时返回 None
- delete_chunked_document 删除成功
- delete_chunked_document 未找到时返回 success=False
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



def _write_chunk_jsonl(directory: Path, filename: str, chunk_id: str, item_count: int) -> Path:
    file = directory / filename
    metadata = {
        "id": chunk_id,
        "doc_id": f"doc_{chunk_id}",
        "doc_name": filename,
        "doc_category": "txt",
        "doc_size": 200,
        "timestamp": "2024-01-01T00:00:00",
        "chunk": {
            "chunk_code": "fixed_size",
            "chunk_name": "Fixed Size",
            "chunk_params": {},
            "chunk_duration": 0.05,
            "total": item_count,
        },
    }
    items = [
        {"id": f"{chunk_id}_{i}", "content": f"chunk_content_{i}", "word_count": 50, "token_count": 20}
        for i in range(item_count)
    ]
    write_jsonl_file(file_path=file, metadata=metadata, items=items, item_type="document")
    return file


class TestGetChunkedDocumentsPaginated:
    @pytest.mark.asyncio
    async def test_returns_correct_total(self, tmp_path, registry_session):
        for i in range(4):
            _register_file(registry_session, "chunk", _write_chunk_jsonl(tmp_path, f"chunk_{i}.jsonl", f"cid{i}", 3))

        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())

        result = await svc.get_chunked_documents_paginated(page=1, page_size=10)
        assert result["success"] is True
        assert result["data"].pagination.total == 4

    @pytest.mark.asyncio
    async def test_pagination_limits_items(self, tmp_path, registry_session):
        for i in range(5):
            _register_file(registry_session, "chunk", _write_chunk_jsonl(tmp_path, f"c_{i}.jsonl", f"id{i}", 1))

        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())

        result = await svc.get_chunked_documents_paginated(page=1, page_size=2)
        assert len(result["data"].items) == 2

    @pytest.mark.asyncio
    async def test_search_filters_by_doc_name(self, tmp_path, registry_session):
        for args in [("article_fixed.jsonl", "a1", 1), ("news_sent.jsonl", "n1", 1), ("article_sent.jsonl", "a2", 1)]:
            _register_file(registry_session, "chunk", _write_chunk_jsonl(tmp_path, *args))

        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())

        result = await svc.get_chunked_documents_paginated(search="article")
        assert len(result["data"].items) == 2

    @pytest.mark.asyncio
    async def test_returns_empty_when_registry_empty(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())

        result = await svc.get_chunked_documents_paginated()
        assert result["data"].pagination.total == 0


class TestGetChunkedDocumentById:
    @pytest.mark.asyncio
    async def test_find_by_id_returns_detail(self, tmp_path):
        _write_chunk_jsonl(tmp_path, "target.jsonl", "chunk_meta_id_001", 2)

        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.get_chunked_document_by_id("chunk_meta_id_001")
        assert result is not None
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_returns_none_for_missing_id(self, tmp_path):
        _write_chunk_jsonl(tmp_path, "existing.jsonl", "real_id", 1)

        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.get_chunked_document_by_id("fake_id")
        assert result is None

    @pytest.mark.asyncio
    async def test_detail_contains_chunks(self, tmp_path):
        _write_chunk_jsonl(tmp_path, "with_chunks.jsonl", "cid_detail", 3)

        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.get_chunked_document_by_id("cid_detail", page=1, page_size=10)
        assert len(result["data"].chunks) == 3


class TestDeleteChunkedDocument:
    @pytest.mark.asyncio
    async def test_delete_success_via_registry(self, tmp_path, registry_session):
        _register_file(registry_session, "chunk", _write_chunk_jsonl(tmp_path, "delete_me.jsonl", "del_id", 1))

        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())

        result = await svc.delete_chunked_document("del_id")
        assert result["success"] is True
        assert not (tmp_path / "delete_me.jsonl").exists()

    @pytest.mark.asyncio
    async def test_delete_blocked_by_downstream(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        chunk_file = _write_chunk_jsonl(tmp_path, "parent.jsonl", "parent_chunk", 1)
        _register_file(registry_session, "chunk", chunk_file)
        embed_meta = {
            "id": "embed_of_parent",
            "doc_id": "doc_parent_chunk",
            "doc_name": "parent.jsonl",
            "timestamp": "2024-01-01T00:00:01",
            "embedding": {
                "provider_code": "p", "provider_name": "P",
                "embedding_model": "m", "embedding_model_name": "M",
                "embedding_params": {}, "embedding_duration": 0.1, "total": 1,
            },
        }
        embed_file = tmp_path / "child.jsonl"
        write_jsonl_file(file_path=embed_file, metadata=embed_meta, items=[], item_type="document")
        _register_file(registry_session, "embed", embed_file)

        svc = ChunkedDocumentService(session=AsyncMock())
        result = await svc.delete_chunked_document("parent_chunk", cascade=False)
        assert result["success"] is False
        assert "下游产物" in result["message"]

        result = await svc.delete_chunked_document("parent_chunk", cascade=True)
        assert result["success"] is True
        assert result["cascade_deleted"] == 1
        assert not embed_file.exists()

    @pytest.mark.asyncio
    async def test_delete_scan_fallback_when_not_registered(self, tmp_path, registry_session):
        _write_chunk_jsonl(tmp_path, "legacy.jsonl", "legacy_chunk", 1)

        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.delete_chunked_document("legacy_chunk")
        assert result["success"] is True
        assert not (tmp_path / "legacy.jsonl").exists()

    @pytest.mark.asyncio
    async def test_delete_returns_failure_when_not_found(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.chunk_resource_service import (
            ChunkedDocumentService,
        )

        svc = ChunkedDocumentService(session=AsyncMock())

        result = await svc.delete_chunked_document("phantom_id")
        assert result["success"] is False

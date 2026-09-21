"""
测试嵌入文档资源服务

验证场景：
- get_embedded_documents_paginated 返回正确分页结构
- get_embedded_documents_paginated 搜索关键字过滤
- get_embedded_documents_paginated 跳过缺少必填字段的文件
- get_embedded_document_by_id 通过 id 字段找到详情
- get_embedded_document_by_id 未找到时返回 None
- delete_embedded_document 删除成功
- delete_embedded_document 未找到时返回 success=False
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



def _write_embed_jsonl(directory: Path, filename: str, embed_id: str, item_count: int) -> Path:
    file = directory / filename
    metadata = {
        "id": embed_id,
        "doc_id": f"doc_{embed_id}",
        "doc_name": filename,
        "doc_category": "txt",
        "doc_size": 300,
        "timestamp": "2024-01-01T00:00:00",
        "embedding": {
            "provider_code": "test_provider",
            "provider_name": "Test Provider",
            "embedding_model": "test_model",
            "embedding_model_name": "Test Model",
            "embedding_duration": 0.5,
            "embedding_params": {"dimension": 1536},
            "total": item_count,
        },
    }
    items = [
        {
            "id": f"{embed_id}_{i}",
            "content": f"embed_content_{i}",
            "vector": [0.1] * 4,
            "word_count": 20,
            "dimension": 1536,
            "token_count": 10,
        }
        for i in range(item_count)
    ]
    write_jsonl_file(file_path=file, metadata=metadata, items=items, item_type="document")
    return file


def _write_invalid_embed_jsonl(directory: Path, filename: str) -> Path:
    file = directory / filename
    metadata = {
        "id": "",
        "doc_id": "",
        "doc_name": "",
        "timestamp": "2024-01-01T00:00:00",
        "embedding": {},
    }
    write_jsonl_file(file_path=file, metadata=metadata, items=[], item_type="document")
    return file


class TestGetEmbeddedDocumentsPaginated:
    @pytest.mark.asyncio
    async def test_returns_correct_total(self, tmp_path, registry_session):
        for i in range(3):
            _register_file(registry_session, "embed", _write_embed_jsonl(tmp_path, f"embed_{i}.jsonl", f"eid{i}", 2))

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())

        result = await svc.get_embedded_documents_paginated(page=1, page_size=10)
        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 3

    @pytest.mark.asyncio
    async def test_pagination_second_page(self, tmp_path, registry_session):
        for i in range(5):
            _register_file(registry_session, "embed", _write_embed_jsonl(tmp_path, f"e_{i}.jsonl", f"id{i}", 1))

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())

        result = await svc.get_embedded_documents_paginated(page=2, page_size=3)
        assert len(result["data"]["items"]) == 2

    @pytest.mark.asyncio
    async def test_search_filters_by_doc_name(self, tmp_path, registry_session):
        for args in [("news_embed.jsonl", "n1", 1), ("report_embed.jsonl", "r1", 1), ("news_v2_embed.jsonl", "n2", 1)]:
            _register_file(registry_session, "embed", _write_embed_jsonl(tmp_path, *args))

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())

        result = await svc.get_embedded_documents_paginated(search="news")
        assert len(result["data"]["items"]) == 2

    @pytest.mark.asyncio
    async def test_invalid_file_never_registered_not_listed(self, tmp_path, registry_session):
        # 缺少必填字段（id 为空）的产物在登记时即被拒绝，列表自然不展示
        valid_file = _write_embed_jsonl(tmp_path, "valid.jsonl", "valid_id", 1)
        _register_file(registry_session, "embed", valid_file)
        _write_invalid_embed_jsonl(tmp_path, "invalid.jsonl")

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())

        result = await svc.get_embedded_documents_paginated()
        assert result["data"]["pagination"]["total"] == 1
        assert len(result["data"]["items"]) == 1

    @pytest.mark.asyncio
    async def test_returns_empty_when_registry_empty(self, tmp_path, registry_session):
        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())

        result = await svc.get_embedded_documents_paginated()
        assert result["data"]["pagination"]["total"] == 0


class TestGetEmbeddedDocumentById:
    @pytest.mark.asyncio
    async def test_find_by_id_returns_detail(self, tmp_path):
        _write_embed_jsonl(tmp_path, "target.jsonl", "embed_target_id", 2)

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())
        svc._embed_dir = tmp_path

        result = await svc.get_embedded_document_by_id("embed_target_id")
        assert result is not None
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_returns_none_for_missing_id(self, tmp_path):
        _write_embed_jsonl(tmp_path, "exists.jsonl", "real_embed_id", 1)

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())
        svc._embed_dir = tmp_path

        result = await svc.get_embedded_document_by_id("fake_embed_id")
        assert result is None

    @pytest.mark.asyncio
    async def test_detail_contains_embeddings(self, tmp_path):
        _write_embed_jsonl(tmp_path, "with_embeds.jsonl", "eid_detail", 3)

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())
        svc._embed_dir = tmp_path

        result = await svc.get_embedded_document_by_id("eid_detail", page=1, page_size=10)
        assert len(result["data"]["embeddings"]) == 3

    @pytest.mark.asyncio
    async def test_pagination_in_detail(self, tmp_path):
        _write_embed_jsonl(tmp_path, "paginated.jsonl", "eid_paged", 6)

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())
        svc._embed_dir = tmp_path

        result = await svc.get_embedded_document_by_id("eid_paged", page=1, page_size=4)
        assert result["pagination"]["total"] == 6
        assert len(result["data"]["embeddings"]) == 4


class TestDeleteEmbeddedDocument:
    @pytest.mark.asyncio
    async def test_delete_success_via_registry(self, tmp_path, registry_session):
        _register_file(registry_session, "embed", _write_embed_jsonl(tmp_path, "del_embed.jsonl", "del_embed_id", 1))

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())

        result = await svc.delete_embedded_document("del_embed_id")
        assert result["success"] is True
        assert not (tmp_path / "del_embed.jsonl").exists()

    @pytest.mark.asyncio
    async def test_delete_scan_fallback_when_not_registered(self, tmp_path, registry_session):
        _write_embed_jsonl(tmp_path, "legacy_embed.jsonl", "legacy_embed_id", 1)

        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())
        svc._embed_dir = tmp_path

        result = await svc.delete_embedded_document("legacy_embed_id")
        assert result["success"] is True
        assert not (tmp_path / "legacy_embed.jsonl").exists()

    @pytest.mark.asyncio
    async def test_delete_returns_failure_when_not_found(self, tmp_path):
        from rag_workbench.studio.services.pipeline.embed_resource_service import (
            EmbeddedDocumentService,
        )

        svc = EmbeddedDocumentService(session=AsyncMock())
        svc._embed_dir = tmp_path

        result = await svc.delete_embedded_document("nonexistent_embed_id")
        assert result["success"] is False

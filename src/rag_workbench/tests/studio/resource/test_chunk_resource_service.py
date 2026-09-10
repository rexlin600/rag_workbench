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

from rag_workbench.utils.datahub.file_util import write_jsonl_file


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
    async def test_returns_correct_total(self, tmp_path):
        for i in range(4):
            _write_chunk_jsonl(tmp_path, f"chunk_{i}.jsonl", f"cid{i}", 3)

        from rag_workbench.studio.services.resource.chunk_resource_service import ChunkedDocumentService

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.get_chunked_documents_paginated(page=1, page_size=10)
        assert result["success"] is True
        assert result["data"].pagination.total == 4

    @pytest.mark.asyncio
    async def test_pagination_limits_items(self, tmp_path):
        for i in range(5):
            _write_chunk_jsonl(tmp_path, f"c_{i}.jsonl", f"id{i}", 1)

        from rag_workbench.studio.services.resource.chunk_resource_service import ChunkedDocumentService

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.get_chunked_documents_paginated(page=1, page_size=2)
        assert len(result["data"].items) == 2

    @pytest.mark.asyncio
    async def test_search_filters_by_filename(self, tmp_path):
        _write_chunk_jsonl(tmp_path, "article_fixed.jsonl", "a1", 1)
        _write_chunk_jsonl(tmp_path, "news_sent.jsonl", "n1", 1)
        _write_chunk_jsonl(tmp_path, "article_sent.jsonl", "a2", 1)

        from rag_workbench.studio.services.resource.chunk_resource_service import ChunkedDocumentService

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.get_chunked_documents_paginated(search="article")
        assert len(result["data"].items) == 2

    @pytest.mark.asyncio
    async def test_returns_empty_when_dir_not_exists(self, tmp_path):
        from rag_workbench.studio.services.resource.chunk_resource_service import ChunkedDocumentService

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path / "no_such"

        result = await svc.get_chunked_documents_paginated()
        assert result["data"].pagination.total == 0


class TestGetChunkedDocumentById:
    @pytest.mark.asyncio
    async def test_find_by_id_returns_detail(self, tmp_path):
        _write_chunk_jsonl(tmp_path, "target.jsonl", "chunk_meta_id_001", 2)

        from rag_workbench.studio.services.resource.chunk_resource_service import ChunkedDocumentService

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.get_chunked_document_by_id("chunk_meta_id_001")
        assert result is not None
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_returns_none_for_missing_id(self, tmp_path):
        _write_chunk_jsonl(tmp_path, "existing.jsonl", "real_id", 1)

        from rag_workbench.studio.services.resource.chunk_resource_service import ChunkedDocumentService

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.get_chunked_document_by_id("fake_id")
        assert result is None

    @pytest.mark.asyncio
    async def test_detail_contains_chunks(self, tmp_path):
        _write_chunk_jsonl(tmp_path, "with_chunks.jsonl", "cid_detail", 3)

        from rag_workbench.studio.services.resource.chunk_resource_service import ChunkedDocumentService

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.get_chunked_document_by_id("cid_detail", page=1, page_size=10)
        assert len(result["data"].chunks) == 3


class TestDeleteChunkedDocument:
    @pytest.mark.asyncio
    async def test_delete_success(self, tmp_path):
        _write_chunk_jsonl(tmp_path, "delete_me.jsonl", "del_id", 1)

        from rag_workbench.studio.services.resource.chunk_resource_service import ChunkedDocumentService

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.delete_chunked_document("del_id")
        assert result["success"] is True
        assert not (tmp_path / "delete_me.jsonl").exists()

    @pytest.mark.asyncio
    async def test_delete_returns_failure_when_not_found(self, tmp_path):
        from rag_workbench.studio.services.resource.chunk_resource_service import ChunkedDocumentService

        svc = ChunkedDocumentService(session=AsyncMock())
        svc._chunk_dir = tmp_path

        result = await svc.delete_chunked_document("phantom_id")
        assert result["success"] is False

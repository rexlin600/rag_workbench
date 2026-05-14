"""Unit tests for ChunkedDocumentService."""

from pathlib import Path
from unittest.mock import patch

import pytest

from src.services.resource.chunked_document_service import ChunkedDocumentService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def service(mock_session, tmp_path):
    svc = ChunkedDocumentService(mock_session)
    svc.chunk_dir = tmp_path
    return svc


def _write_jsonl(path: Path, lines: list):
    """Write .jsonl lines to a file."""
    import json
    with open(path, "w") as f:
        for line in lines:
            f.write(json.dumps(line) + "\n")


def _make_metadata(file_id="id-001", doc_id="doc-001", doc_name="test.txt"):
    return {
        "id": file_id,
        "doc_id": doc_id,
        "doc_name": doc_name,
        "doc_category": "text",
        "doc_size": 100,
        "timestamp": "2025-01-01T00:00:00",
        "chunk": {
            "total": 2,
            "chunk_code": "recursive",
            "chunk_name": "Recursive",
            "chunk_duration": 0.5,
            "chunk_params": {"chunk_size": 512},
        },
    }


def _make_document(chunk_id="c1", content="hello", word_count=1):
    return {
        "content": content,
        "metadata": {
            "chunk_id": chunk_id,
            "word_count": word_count,
            "schema": {},
        },
    }


# ---------------------------------------------------------------------------
# _get_all_json_files
# ---------------------------------------------------------------------------


class TestGetAllJsonFiles:
    def test_returns_empty_when_dir_not_exists(self, mock_session, tmp_path):
        svc = ChunkedDocumentService(mock_session)
        svc.chunk_dir = tmp_path / "nonexistent"
        assert svc._get_all_json_files() == []

    def test_returns_jsonl_files_sorted_by_mtime(self, service, tmp_path):
        import time

        f1 = tmp_path / "a.jsonl"
        f2 = tmp_path / "b.jsonl"
        f3 = tmp_path / "c.txt"  # should be excluded

        _write_jsonl(f1, [_make_metadata(file_id="1")])
        time.sleep(0.05)
        _write_jsonl(f2, [_make_metadata(file_id="2")])
        f3.write_text("not jsonl")

        files = service._get_all_json_files()
        assert len(files) == 2
        # b was created later so it comes first (sorted by mtime desc)
        assert files[0].name == "b.jsonl"
        assert files[1].name == "a.jsonl"

    def test_excludes_directories(self, service, tmp_path):
        (tmp_path / "subdir.jsonl").mkdir()
        files = service._get_all_json_files()
        assert len(files) == 0


# ---------------------------------------------------------------------------
# _load_json_file
# ---------------------------------------------------------------------------


class TestLoadJsonFile:
    def test_success(self, service, tmp_path):
        f = tmp_path / "test.jsonl"
        metadata = _make_metadata()
        _write_jsonl(f, [metadata])

        with patch(
            "src.utils.file_utils.read_jsonl_file",
            return_value={"metadata": metadata},
        ):
            result = service._load_json_file(f)
            assert result is not None

    def test_returns_none_on_exception(self, service, tmp_path):
        f = tmp_path / "bad.jsonl"
        f.write_text("not valid")

        with patch(
            "src.utils.file_utils.read_jsonl_file", side_effect=Exception("boom")
        ):
            result = service._load_json_file(f)
            assert result is None


# ---------------------------------------------------------------------------
# _load_metadata_only
# ---------------------------------------------------------------------------


class TestLoadMetadataOnly:
    def test_success(self, service, tmp_path):
        f = tmp_path / "test.jsonl"
        metadata = _make_metadata()
        _write_jsonl(f, [metadata])

        with patch(
            "src.utils.file_utils.read_jsonl_metadata", return_value=metadata
        ):
            result = service._load_metadata_only(f)
            assert result == metadata

    def test_returns_none_on_exception(self, service, tmp_path):
        f = tmp_path / "test.jsonl"
        f.write_text("data")

        with patch(
            "src.utils.file_utils.read_jsonl_metadata", side_effect=Exception("err")
        ):
            result = service._load_metadata_only(f)
            assert result is None


# ---------------------------------------------------------------------------
# get_chunked_documents_paginated
# ---------------------------------------------------------------------------


class TestGetChunkedDocumentsPaginated:
    @pytest.mark.asyncio
    async def test_empty_dir(self, service):
        result = await service.get_chunked_documents_paginated()
        assert result["success"] is True
        assert result["data"].pagination.total == 0
        assert result["data"].items == []

    @pytest.mark.asyncio
    async def test_pagination_page2(self, service, tmp_path):
        for i in range(5):
            f = tmp_path / f"doc_{i}.jsonl"
            metadata = _make_metadata(file_id=f"id-{i}", doc_id=f"doc-{i}")
            _write_jsonl(f, [metadata])

        result = await service.get_chunked_documents_paginated(page=2, page_size=2)
        assert result["success"] is True
        assert result["data"].pagination.total == 5
        assert result["data"].pagination.page == 2
        assert result["data"].pagination.total_pages == 3

    @pytest.mark.asyncio
    async def test_items_have_correct_fields(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata()
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_chunked_documents_paginated()

        assert result["success"] is True
        items = result["data"].items
        assert len(items) == 1
        item = items[0]
        assert item.id == "id-001"
        assert item.doc_id == "doc-001"
        assert item.doc_name == "test.txt"
        assert item.total == 2
        assert item.chunk_code == "recursive"

    @pytest.mark.asyncio
    async def test_skips_files_with_no_metadata(self, service, tmp_path):
        f = tmp_path / "bad.jsonl"
        _write_jsonl(f, [{}])

        with patch.object(service, "_load_metadata_only", return_value=None):
            result = await service.get_chunked_documents_paginated()

        assert result["success"] is True
        assert len(result["data"].items) == 0

    @pytest.mark.asyncio
    async def test_raises_on_exception(self, service, tmp_path):
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("disk error")
        ):
            with pytest.raises(Exception, match="disk error"):
                await service.get_chunked_documents_paginated()


# ---------------------------------------------------------------------------
# get_chunked_document_by_id
# ---------------------------------------------------------------------------


class TestGetChunkedDocumentById:
    @pytest.mark.asyncio
    async def test_found_returns_detail(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        docs = [_make_document(chunk_id="c1", content="chunk content")]

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=docs
            ):
                result = await service.get_chunked_document_by_id("target-id")

        assert result is not None
        assert result["success"] is True
        # metadata is a ChunkedDocumentMetadata pydantic model
        assert result["data"].metadata.id == "target-id"
        assert result["data"].metadata.doc_name == "test.txt"
        assert len(result["data"].chunks) == 1
        # chunks are ChunkItem pydantic models
        assert result["data"].chunks[0].chunk_id == "c1"
        assert result["data"].chunks[0].content == "chunk content"

    @pytest.mark.asyncio
    async def test_found_with_total_from_metadata(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        metadata["chunk"]["total"] = 10
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=[]
            ):
                result = await service.get_chunked_document_by_id("target-id")

        assert result["pagination"]["total"] == 10

    @pytest.mark.asyncio
    async def test_not_found_returns_none(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="other-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_chunked_document_by_id("missing-id")

        assert result is None

    @pytest.mark.asyncio
    async def test_old_format_metadata_is_none(self, service, tmp_path):
        """When metadata field in raw chunk is None, falls back to top-level keys."""
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        raw_chunks = [
            {"content": "text", "metadata": None, "chunk_id": "old-c1", "word_count": 5, "schema": {}}
        ]

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=raw_chunks
            ):
                result = await service.get_chunked_document_by_id("target-id")

        assert result is not None
        # chunks are ChunkItem pydantic models with attribute access
        assert result["data"].chunks[0].chunk_id == "old-c1"
        assert result["data"].chunks[0].word_count == 5

    @pytest.mark.asyncio
    async def test_raises_on_exception(self, service):
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("err")
        ):
            with pytest.raises(Exception, match="err"):
                await service.get_chunked_document_by_id("any-id")


# ---------------------------------------------------------------------------
# delete_chunked_document
# ---------------------------------------------------------------------------


class TestDeleteChunkedDocument:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.delete_chunked_document("target-id")

        assert result["success"] is True
        assert result["message"] == "删除成功"
        assert not f.exists()

    @pytest.mark.asyncio
    async def test_delete_file_failure(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        original_unlink = Path.unlink

        def _unlink_side_effect(self_path, *args, **kwargs):
            if str(self_path) == str(f):
                raise PermissionError("denied")
            return original_unlink(self_path, *args, **kwargs)

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch.object(Path, "unlink", _unlink_side_effect):
                result = await service.delete_chunked_document("target-id")

        assert result["success"] is False
        assert "denied" in result["message"]

    @pytest.mark.asyncio
    async def test_not_found(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="other-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.delete_chunked_document("missing-id")

        assert result["success"] is False
        assert "missing-id" in result["message"]

    @pytest.mark.asyncio
    async def test_skip_file_with_no_metadata(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        _write_jsonl(f, [{}])

        with patch.object(service, "_load_metadata_only", return_value=None):
            result = await service.delete_chunked_document("any-id")

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_raises_on_exception(self, service):
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("err")
        ):
            with pytest.raises(Exception, match="err"):
                await service.delete_chunked_document("any-id")

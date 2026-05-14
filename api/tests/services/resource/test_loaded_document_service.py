"""Unit tests for LoadedDocumentService."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.services.resource.loaded_document_service import LoadedDocumentService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def service(mock_session, tmp_path):
    svc = LoadedDocumentService(mock_session)
    svc.load_dir = tmp_path
    return svc


def _write_jsonl(path: Path, lines: list):
    with open(path, "w") as f:
        for line in lines:
            f.write(json.dumps(line) + "\n")


def _make_metadata(file_id="load-001", doc_name="test.txt"):
    return {
        "id": file_id,
        "doc_id": file_id,
        "doc_name": doc_name,
        "doc_category": "text",
        "doc_size": 100,
        "timestamp": "2025-01-01T00:00:00",
        "loading": {
            "loading_code": "pypdf",
            "loading_name": "PyPDF",
            "loading_params": {"page": 1},
            "loading_duration": 0.3,
            "total": 3,
        },
    }


# ---------------------------------------------------------------------------
# _get_all_json_files
# ---------------------------------------------------------------------------


class TestGetAllJsonFiles:
    def test_returns_empty_when_dir_not_exists(self, mock_session, tmp_path):
        svc = LoadedDocumentService(mock_session)
        svc.load_dir = tmp_path / "nonexistent"
        assert svc._get_all_json_files() == []

    def test_returns_jsonl_sorted_by_mtime(self, service, tmp_path):
        import time

        f1 = tmp_path / "a.jsonl"
        f2 = tmp_path / "b.jsonl"
        f3 = tmp_path / "c.txt"

        _write_jsonl(f1, [_make_metadata()])
        time.sleep(0.05)
        _write_jsonl(f2, [_make_metadata()])
        f3.write_text("ignored")

        files = service._get_all_json_files()
        assert len(files) == 2
        assert files[0].name == "b.jsonl"

    def test_excludes_directories(self, service, tmp_path):
        (tmp_path / "subdir.jsonl").mkdir()
        assert service._get_all_json_files() == []


# ---------------------------------------------------------------------------
# _load_json_file
# ---------------------------------------------------------------------------


class TestLoadJsonFile:
    def test_success(self, service, tmp_path):
        f = tmp_path / "test.jsonl"
        with patch(
            "src.utils.file_utils.read_jsonl_file", return_value={"data": True}
        ):
            result = service._load_json_file(f)
            assert result is not None

    def test_failure_returns_none(self, service, tmp_path):
        f = tmp_path / "bad.jsonl"
        with patch(
            "src.utils.file_utils.read_jsonl_file", side_effect=Exception("err")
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
        with patch(
            "src.utils.file_utils.read_jsonl_metadata", return_value=metadata
        ):
            result = service._load_metadata_only(f)
            assert result == metadata

    def test_failure_returns_none(self, service, tmp_path):
        f = tmp_path / "test.jsonl"
        with patch(
            "src.utils.file_utils.read_jsonl_metadata", side_effect=Exception("err")
        ):
            result = service._load_metadata_only(f)
            assert result is None


# ---------------------------------------------------------------------------
# get_loaded_documents_paginated
# ---------------------------------------------------------------------------


class TestGetLoadedDocumentsPaginated:
    @pytest.mark.asyncio
    async def test_empty_dir(self, service):
        result = await service.get_loaded_documents_paginated()
        assert result["success"] is True
        assert result["data"].pagination.total == 0
        assert result["data"].items == []

    @pytest.mark.asyncio
    async def test_with_valid_items(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata()
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_loaded_documents_paginated()

        assert result["success"] is True
        items = result["data"].items
        assert len(items) == 1
        assert items[0].id == "load-001"
        assert items[0].loading_code == "pypdf"

    @pytest.mark.asyncio
    async def test_skip_file_with_no_metadata(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        _write_jsonl(f, [{}])

        with patch.object(service, "_load_metadata_only", return_value=None):
            result = await service.get_loaded_documents_paginated()

        assert len(result["data"].items) == 0

    @pytest.mark.asyncio
    async def test_pagination(self, service, tmp_path):
        for i in range(5):
            f = tmp_path / f"doc_{i}.jsonl"
            _write_jsonl(f, [_make_metadata(file_id=f"id-{i}")])

        with patch.object(
            service, "_load_metadata_only", return_value=_make_metadata()
        ):
            result = await service.get_loaded_documents_paginated(page=2, page_size=2)

        assert result["data"].pagination.total == 5
        assert result["data"].pagination.page == 2
        assert result["data"].pagination.total_pages == 3

    @pytest.mark.asyncio
    async def test_raises_on_exception(self, service):
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("err")
        ):
            with pytest.raises(Exception, match="err"):
                await service.get_loaded_documents_paginated()


# ---------------------------------------------------------------------------
# get_loaded_document_by_id
# ---------------------------------------------------------------------------


class TestGetLoadedDocumentById:
    @pytest.mark.asyncio
    async def test_found(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        docs = [
            {
                "content": "page 1",
                "metadata": {
                    "document_id": "d1",
                    "word_count": 10,
                },
            }
        ]

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=docs
            ):
                result = await service.get_loaded_document_by_id("target-id")

        assert result is not None
        assert result["success"] is True
        assert len(result["data"].documents) == 1
        # documents are Document pydantic models
        assert result["data"].documents[0].document_id == "d1"

    @pytest.mark.asyncio
    async def test_found_old_format_metadata_none(self, service, tmp_path):
        """When metadata field is None, falls back to top-level keys."""
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        docs = [
            {
                "content": "page 1",
                "metadata": None,
                "document_id": "old-d1",
                "word_count": 10,
            }
        ]

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=docs
            ):
                result = await service.get_loaded_document_by_id("target-id")

        assert result is not None
        assert result["data"].documents[0].document_id == "old-d1"

    @pytest.mark.asyncio
    async def test_total_from_metadata(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        metadata["loading"]["total"] = 50
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=[]
            ):
                result = await service.get_loaded_document_by_id("target-id")

        assert result["pagination"]["total"] == 50

    @pytest.mark.asyncio
    async def test_total_null_falls_back_to_count(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        metadata["loading"]["total"] = None
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=[]
            ):
                with patch(
                    "src.utils.file_utils.count_jsonl_items", return_value=8
                ):
                    result = await service.get_loaded_document_by_id("target-id")

        assert result["pagination"]["total"] == 8

    @pytest.mark.asyncio
    async def test_not_found(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="other-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_loaded_document_by_id("missing-id")

        assert result is None

    @pytest.mark.asyncio
    async def test_raises_on_exception(self, service):
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("err")
        ):
            with pytest.raises(Exception, match="err"):
                await service.get_loaded_document_by_id("any-id")


# ---------------------------------------------------------------------------
# delete_loaded_document
# ---------------------------------------------------------------------------


class TestDeleteLoadedDocument:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.delete_loaded_document("target-id")

        assert result["success"] is True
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
                result = await service.delete_loaded_document("target-id")

        assert result["success"] is False
        assert "denied" in result["message"]

    @pytest.mark.asyncio
    async def test_not_found(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="other-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.delete_loaded_document("missing-id")

        assert result["success"] is False
        assert "missing-id" in result["message"]

    @pytest.mark.asyncio
    async def test_raises_on_exception(self, service):
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("err")
        ):
            with pytest.raises(Exception, match="err"):
                await service.delete_loaded_document("any-id")


# ---------------------------------------------------------------------------
# get_loaded_document_by_id_stream
# ---------------------------------------------------------------------------


class TestGetLoadedDocumentByIdStream:
    @pytest.mark.asyncio
    async def test_not_found_yields_error(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="other-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            chunks = []
            async for chunk in service.get_loaded_document_by_id_stream("missing-id"):
                chunks.append(json.loads(chunk))

        assert any(c["type"] == "error" for c in chunks)

    @pytest.mark.asyncio
    async def test_found_yields_metadata_and_done(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        docs = [
            {"content": "text", "metadata": {"document_id": "d1", "word_count": 5}}
        ]

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items_batch", return_value=docs
            ):
                chunks = []
                async for chunk in service.get_loaded_document_by_id_stream(
                    "target-id", batch_size=10
                ):
                    chunks.append(json.loads(chunk))

        types = [c["type"] for c in chunks]
        assert "progress" in types
        assert "metadata" in types
        assert "document_batch" in types
        assert "done" in types

        # Check metadata chunk
        meta_chunk = next(c for c in chunks if c["type"] == "metadata")
        assert meta_chunk["data"]["doc_id"] == "target-id"

        # Check done chunk
        done_chunk = next(c for c in chunks if c["type"] == "done")
        assert done_chunk["total"] == 3

    @pytest.mark.asyncio
    async def test_total_null_falls_back_to_count(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        metadata["loading"]["total"] = None
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.count_jsonl_items", return_value=5
            ):
                with patch(
                    "src.utils.file_utils.read_jsonl_items_batch", return_value=[]
                ):
                    chunks = []
                    async for chunk in service.get_loaded_document_by_id_stream(
                        "target-id", batch_size=10
                    ):
                        chunks.append(json.loads(chunk))

        done_chunk = next(c for c in chunks if c["type"] == "done")
        assert done_chunk["total"] == 5

    @pytest.mark.asyncio
    async def test_old_format_metadata_none(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        docs = [
            {"content": "text", "metadata": None, "document_id": "old-d1", "word_count": 5}
        ]

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items_batch", return_value=docs
            ):
                chunks = []
                async for chunk in service.get_loaded_document_by_id_stream(
                    "target-id", batch_size=10
                ):
                    chunks.append(json.loads(chunk))

        batch_chunk = next(c for c in chunks if c["type"] == "document_batch")
        assert batch_chunk["documents"][0]["document_id"] == "old-d1"

    @pytest.mark.asyncio
    async def test_exception_yields_error(self, service):
        """When _get_all_json_files raises, the stream should yield progress + error."""
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("disk error")
        ):
            chunks = []
            async for chunk in service.get_loaded_document_by_id_stream("any-id"):
                chunks.append(json.loads(chunk))

        # The progress event is yielded before the error, so we get 2 chunks
        types = [c["type"] for c in chunks]
        assert "error" in types
        error_chunk = next(c for c in chunks if c["type"] == "error")
        assert "disk error" in error_chunk["message"]

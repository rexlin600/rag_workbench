"""Unit tests for EmbeddedDocumentService."""

from pathlib import Path
from unittest.mock import patch

import pytest

from src.services.resource.embedded_document_service import EmbeddedDocumentService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def service(mock_session, tmp_path):
    svc = EmbeddedDocumentService(mock_session)
    svc.embed_dir = tmp_path
    return svc


def _write_jsonl(path: Path, lines: list):
    import json
    with open(path, "w") as f:
        for line in lines:
            f.write(json.dumps(line) + "\n")


def _make_metadata(
    file_id="embed-001",
    doc_id="doc-001",
    doc_name="test.txt",
    embedding_info=None,
):
    if embedding_info is None:
        embedding_info = {
            "provider_code": "openai",
            "provider_name": "OpenAI",
            "embedding_model": "text-embedding-3-small",
            "embedding_model_name": "OpenAI Small",
            "total": 2,
            "embedding_duration": 0.5,
            "embedding_params": {"batch_size": 32},
        }
    return {
        "id": file_id,
        "doc_id": doc_id,
        "doc_name": doc_name,
        "doc_category": "text",
        "doc_size": 100,
        "timestamp": "2025-01-01T00:00:00",
        "embedding": embedding_info,
    }


# ---------------------------------------------------------------------------
# _get_all_json_files
# ---------------------------------------------------------------------------


class TestGetAllJsonFiles:
    def test_returns_empty_when_dir_not_exists(self, mock_session, tmp_path):
        svc = EmbeddedDocumentService(mock_session)
        svc.embed_dir = tmp_path / "nonexistent"
        assert svc._get_all_json_files() == []

    def test_returns_jsonl_files_sorted_desc(self, service, tmp_path):
        import time

        f1 = tmp_path / "a.jsonl"
        f2 = tmp_path / "b.jsonl"
        f3 = tmp_path / "c.txt"

        _write_jsonl(f1, [_make_metadata(file_id="1")])
        time.sleep(0.05)
        _write_jsonl(f2, [_make_metadata(file_id="2")])
        f3.write_text("not jsonl")

        files = service._get_all_json_files()
        assert len(files) == 2
        assert files[0].name == "b.jsonl"
        assert files[1].name == "a.jsonl"

    def test_excludes_directories(self, service, tmp_path):
        (tmp_path / "subdir.jsonl").mkdir()
        assert service._get_all_json_files() == []


# ---------------------------------------------------------------------------
# _load_json_file
# ---------------------------------------------------------------------------


class TestLoadJsonFile:
    def test_success(self, service, tmp_path):
        f = tmp_path / "test.jsonl"
        metadata = _make_metadata()
        with patch(
            "src.utils.file_utils.read_jsonl_file", return_value={"data": metadata}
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
# get_embedded_documents_paginated
# ---------------------------------------------------------------------------


class TestGetEmbeddedDocumentsPaginated:
    @pytest.mark.asyncio
    async def test_empty_dir(self, service):
        result = await service.get_embedded_documents_paginated()
        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 0

    @pytest.mark.asyncio
    async def test_with_valid_items(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata()
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_embedded_documents_paginated()

        assert result["success"] is True
        data = result["data"]
        assert len(data["items"]) == 1
        item = data["items"][0]
        assert item["id"] == "embed-001"
        assert item["provider_code"] == "openai"

    @pytest.mark.asyncio
    async def test_skip_file_with_no_metadata(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        _write_jsonl(f, [{}])

        with patch.object(service, "_load_metadata_only", return_value=None):
            result = await service.get_embedded_documents_paginated()

        assert result["success"] is True
        assert len(result["data"]["items"]) == 0

    @pytest.mark.asyncio
    async def test_skip_file_missing_required_fields(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata()
        del metadata["id"]
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_embedded_documents_paginated()

        assert result["success"] is True
        assert len(result["data"]["items"]) == 0

    @pytest.mark.asyncio
    async def test_skip_file_missing_embedding_fields(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata()
        del metadata["embedding"]["provider_code"]
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_embedded_documents_paginated()

        assert result["success"] is True
        assert len(result["data"]["items"]) == 0

    @pytest.mark.asyncio
    async def test_skip_file_with_invalid_embedding_field(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata()
        metadata["embedding"] = "not a dict"
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_embedded_documents_paginated()

        assert result["success"] is True
        assert len(result["data"]["items"]) == 0

    @pytest.mark.asyncio
    async def test_provider_name_fallback(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata()
        metadata["embedding"]["provider_name"] = ""
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_embedded_documents_paginated()

        items = result["data"]["items"]
        assert len(items) == 1
        assert items[0]["provider_name"] == "openai"  # falls back to provider_code

    @pytest.mark.asyncio
    async def test_pagination_page2(self, service, tmp_path):
        for i in range(5):
            f = tmp_path / f"doc_{i}.jsonl"
            metadata = _make_metadata(file_id=f"id-{i}")
            _write_jsonl(f, [metadata])

        with patch.object(
            service, "_load_metadata_only", return_value=_make_metadata()
        ):
            result = await service.get_embedded_documents_paginated(page=2, page_size=2)

        assert result["data"]["pagination"]["total"] == 5
        assert result["data"]["pagination"]["page"] == 2

    @pytest.mark.asyncio
    async def test_raises_on_exception(self, service):
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("disk error")
        ):
            with pytest.raises(Exception, match="disk error"):
                await service.get_embedded_documents_paginated()

    @pytest.mark.asyncio
    async def test_pydantic_validation_failure_fallback(self, service, tmp_path):
        """When EmbeddedDocumentListResponse validation fails, raw data is returned."""
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata()
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.services.resource.embedded_document_service.EmbeddedDocumentListResponse",
                side_effect=Exception("validation error"),
            ):
                result = await service.get_embedded_documents_paginated()

        assert result["success"] is True
        assert "items" in result["data"]

    @pytest.mark.asyncio
    async def test_file_processing_exception_continues(self, service, tmp_path):
        """When a single file throws, processing continues for other files."""
        f1 = tmp_path / "bad.jsonl"
        f2 = tmp_path / "good.jsonl"
        metadata = _make_metadata(file_id="good")
        _write_jsonl(f1, [_make_metadata(file_id="bad")])
        _write_jsonl(f2, [metadata])

        call_count = [0]

        def mock_load_metadata(path):
            call_count[0] += 1
            if "bad" in str(path):
                raise RuntimeError("unexpected error")
            return metadata

        with patch.object(
            service, "_load_metadata_only", side_effect=mock_load_metadata
        ):
            result = await service.get_embedded_documents_paginated()

        assert result["success"] is True


# ---------------------------------------------------------------------------
# get_embedded_document_by_id
# ---------------------------------------------------------------------------


class TestGetEmbeddedDocumentById:
    @pytest.mark.asyncio
    async def test_found(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        raw_embeddings = [
            {
                "content": "text",
                "embedding": [0.1, 0.2],
                "metadata": {
                    "embedding_id": "e1",
                    "word_count": 5,
                    "dimension": 2,
                    "schema": {},
                },
            }
        ]

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=raw_embeddings
            ):
                result = await service.get_embedded_document_by_id("target-id")

        assert result is not None
        assert result["success"] is True
        assert len(result["data"]["embeddings"]) == 1
        assert result["data"]["embeddings"][0]["embedding_id"] == "e1"

    @pytest.mark.asyncio
    async def test_found_with_old_format_metadata_none(self, service, tmp_path):
        """When metadata field is None in raw embedding, falls back to top-level."""
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        raw_embeddings = [
            {
                "content": "text",
                "embedding": [0.1],
                "metadata": None,
                "embedding_id": "old-e1",
                "word_count": 3,
                "schema": {},
            }
        ]

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=raw_embeddings
            ):
                result = await service.get_embedded_document_by_id("target-id")

        assert result is not None
        emb = result["data"]["embeddings"][0]
        assert emb["embedding_id"] == "old-e1"
        assert emb["dimension"] == 1

    @pytest.mark.asyncio
    async def test_total_from_metadata(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        metadata["embedding"]["total"] = 42
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=[]
            ):
                result = await service.get_embedded_document_by_id("target-id")

        assert result["pagination"]["total"] == 42

    @pytest.mark.asyncio
    async def test_total_null_falls_back_to_count(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        metadata["embedding"]["total"] = None
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            with patch(
                "src.utils.file_utils.read_jsonl_items", return_value=[]
            ):
                with patch(
                    "src.utils.file_utils.count_jsonl_items", return_value=7
                ):
                    result = await service.get_embedded_document_by_id("target-id")

        assert result["pagination"]["total"] == 7

    @pytest.mark.asyncio
    async def test_not_found(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="other-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.get_embedded_document_by_id("missing-id")

        assert result is None

    @pytest.mark.asyncio
    async def test_raises_on_exception(self, service):
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("err")
        ):
            with pytest.raises(Exception, match="err"):
                await service.get_embedded_document_by_id("any-id")


# ---------------------------------------------------------------------------
# delete_embedded_document
# ---------------------------------------------------------------------------


class TestDeleteEmbeddedDocument:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="target-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.delete_embedded_document("target-id")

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
                result = await service.delete_embedded_document("target-id")

        assert result["success"] is False
        assert "denied" in result["message"]

    @pytest.mark.asyncio
    async def test_not_found(self, service, tmp_path):
        f = tmp_path / "doc.jsonl"
        metadata = _make_metadata(file_id="other-id")
        _write_jsonl(f, [metadata])

        with patch.object(service, "_load_metadata_only", return_value=metadata):
            result = await service.delete_embedded_document("missing-id")

        assert result["success"] is False
        assert "missing-id" in result["message"]

    @pytest.mark.asyncio
    async def test_raises_on_exception(self, service):
        with patch.object(
            service, "_get_all_json_files", side_effect=Exception("err")
        ):
            with pytest.raises(Exception, match="err"):
                await service.delete_embedded_document("any-id")

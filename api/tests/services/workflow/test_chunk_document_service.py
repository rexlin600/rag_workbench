"""
Tests for ChunkDocumentService.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.services.workflow.chunk_document_service import ChunkDocumentService


class TestExtractDefaults:
    def test_extracts_from_params(self):
        svc = ChunkDocumentService.__new__(ChunkDocumentService)
        params = [
            {"name": "chunk_size", "default": 1000},
            {"name": "overlap", "default": 200},
        ]
        result = svc._extract_defaults(params)
        assert result == {"chunk_size": 1000, "overlap": 200}

    def test_none_params(self):
        svc = ChunkDocumentService.__new__(ChunkDocumentService)
        result = svc._extract_defaults(None)
        assert result == {}

    def test_empty_params(self):
        svc = ChunkDocumentService.__new__(ChunkDocumentService)
        result = svc._extract_defaults([])
        assert result == {}


class TestChunkDocument:
    def test_raises_when_file_not_found(self):
        svc = ChunkDocumentService.__new__(ChunkDocumentService)
        svc.logger = MagicMock()

        with patch.object(svc, "_load_document_by_id", return_value=None):
            with pytest.raises(ValueError, match="未找到文件ID"):
                svc.chunk_document(file_id="nonexistent", chunk_strategy_code="simple")

    @patch("src.services.workflow.chunk_document_service.count_tokens", return_value=10)
    @patch("src.utils.file_utils.write_jsonl_file")
    @patch("src.services.workflow.chunk_document_service.ChunkStrategyFactory")
    @patch("src.services.workflow.chunk_document_service.DocumentLoaderService")
    @patch("src.services.workflow.chunk_document_service.ChunkStrategyService")
    def test_successful_chunk(self, mock_chunk_svc, mock_loader_svc, mock_factory, mock_write, mock_count):
        svc = ChunkDocumentService.__new__(ChunkDocumentService)
        svc.logger = MagicMock()
        svc.chunk_dir = Path("/tmp/test_chunks")

        # Mock loaded document
        with patch.object(svc, "_load_document_by_id") as mock_load:
            mock_load.return_value = {
                "metadata": {
                    "loading": {"loading_code": "text_loader"},
                    "doc_id": "test-doc-id",
                    "doc_name": "test.txt",
                    "doc_category": "txt",
                    "doc_size": 100,
                },
                "documents": [
                    {"content": "hello world", "metadata": {}},
                    {"content": "another doc", "metadata": {}},
                ],
            }

            # Mock loader service
            mock_loader = MagicMock()
            mock_loader_svc.get_document_loader_by_code_sync.return_value = mock_loader

            # Mock chunk strategy
            mock_strategy_config = MagicMock()
            mock_strategy_config.display_name = "Simple Chunk"
            mock_strategy_config.parameters = []
            mock_chunk_svc.get_chunk_strategy_by_code_sync.return_value = mock_strategy_config

            # Mock chunk strategy instance
            mock_chunk_instance = MagicMock()
            mock_chunk_instance.chunk.return_value = [
                MagicMock(content="hello world"),
                MagicMock(content="another doc"),
            ]
            mock_factory.create.return_value = mock_chunk_instance

            # Mock write_jsonl_file
            mock_write.return_value = None

            result = svc.chunk_document(
                file_id="test-doc-id",
                chunk_strategy_code="simple",
                db=MagicMock(),
            )

        assert result["success"] is True
        assert "metadata" in result
        assert "chunks" in result
        mock_write.assert_called_once()


class TestLoadDocumentById:
    def test_returns_none_when_dir_not_exists(self):
        svc = ChunkDocumentService.__new__(ChunkDocumentService)
        svc.logger = MagicMock()

        with patch("src.services.workflow.chunk_document_service.LOAD_DIR") as mock_dir:
            mock_dir.exists.return_value = False
            result = svc._load_document_by_id("nonexistent")
            assert result is None

    def test_returns_none_when_no_matching_file(self):
        svc = ChunkDocumentService.__new__(ChunkDocumentService)
        svc.logger = MagicMock()

        with patch("src.services.workflow.chunk_document_service.LOAD_DIR") as mock_dir, \
             patch("src.utils.file_utils.read_jsonl_metadata") as mock_meta:
            mock_dir.exists.return_value = True
            mock_file = MagicMock()
            mock_file.is_file.return_value = True
            mock_file.suffix = ".jsonl"
            mock_dir.iterdir.return_value = [mock_file]
            mock_meta.return_value = {"doc_id": "other-id"}

            result = svc._load_document_by_id("target-id")
            assert result is None

    def test_returns_data_when_matching_file(self):
        svc = ChunkDocumentService.__new__(ChunkDocumentService)
        svc.logger = MagicMock()

        with patch("src.services.workflow.chunk_document_service.LOAD_DIR") as mock_dir, \
             patch("src.utils.file_utils.read_jsonl_metadata") as mock_meta, \
             patch("src.utils.file_utils.read_jsonl_file") as mock_read:
            mock_dir.exists.return_value = True
            mock_file = MagicMock()
            mock_file.is_file.return_value = True
            mock_file.suffix = ".jsonl"
            mock_dir.iterdir.return_value = [mock_file]
            mock_meta.return_value = {"doc_id": "target-id"}
            mock_read.return_value = {
                "metadata": {"doc_id": "target-id"},
                "items": [{"content": "hello"}],
            }

            result = svc._load_document_by_id("target-id")
            assert result is not None
            assert "documents" in result

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from foundation.domains.pipeline.schemas.req.load_strategy_req import (
    DocumentLoaderCreate,
    DocumentLoaderUpdate,
)
from foundation.domains.pipeline.schemas.resp.load_strategy_resp import DocumentLoaderRead
from foundation.domains.pipeline.models.document_loader import DocumentLoader
from foundation.domains.pipeline.services.load_configuration_service import (
    LoadConfigurationService,
)


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _make_loader(loader_id=1, loader_code="pdf_loader", enabled=True, deleted=False):
    loader = MagicMock(spec=DocumentLoader)
    loader.id = loader_id
    loader.loader_code = loader_code
    loader.display_name = "PDF Loader"
    loader.description = "Load PDF files"
    loader.class_path = "foundation.domains.pipeline.services.loader.pdf.PDFLoader"
    loader.is_enable = enabled
    loader.deleted_flag = deleted
    loader.parameters = []
    return loader


def _mock_single(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    r.scalar.return_value = 1 if item else 0
    r.scalars.return_value.all.return_value = [item] if item else []
    r.scalars.return_value.first.return_value = item
    return r


class TestLoadConfigurationService:
    async def test_create_document_loader_success(self, mock_session):
        service = LoadConfigurationService(mock_session)
        not_exist_r = MagicMock()
        not_exist_r.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=not_exist_r)

        data = DocumentLoaderCreate(
            loader_code="pdf_loader",
            display_name="PDF Loader",
            class_path="foundation.domains.pipeline.services.loader.pdf.PDFLoader",
        )
        with patch.object(DocumentLoaderRead, 'model_validate', return_value=MagicMock()):
            result = await service.create_document_loader(data)
        assert result["success"] is True

    async def test_create_document_loader_duplicate_returns_failure(self, mock_session):
        service = LoadConfigurationService(mock_session)
        existing = _make_loader()
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        data = DocumentLoaderCreate(
            loader_code="pdf_loader",
            display_name="PDF Loader",
            class_path="some.path",
        )
        result = await service.create_document_loader(data)
        assert result["success"] is False
        assert "已存在" in result["message"]

    async def test_update_document_loader_success(self, mock_session):
        service = LoadConfigurationService(mock_session)
        loader = _make_loader()
        r = MagicMock()
        r.scalars.return_value.first.return_value = loader
        mock_session.execute = AsyncMock(return_value=r)

        data = DocumentLoaderUpdate(display_name="Updated PDF Loader")
        with patch.object(DocumentLoaderRead, 'model_validate', return_value=MagicMock()):
            result = await service.update_document_loader("pdf_loader", data)
        assert result["success"] is True

    async def test_update_document_loader_not_found(self, mock_session):
        service = LoadConfigurationService(mock_session)
        r = MagicMock()
        r.scalars.return_value.first.return_value = None
        mock_session.execute = AsyncMock(return_value=r)

        data = DocumentLoaderUpdate(display_name="X")
        result = await service.update_document_loader("nonexistent", data)
        assert result["success"] is False

    async def test_toggle_enable_status_success(self, mock_session):
        service = LoadConfigurationService(mock_session)
        loader = _make_loader(enabled=True)
        r = MagicMock()
        r.scalars.return_value.first.return_value = loader
        mock_session.execute = AsyncMock(return_value=r)

        with patch.object(DocumentLoaderRead, 'model_validate', return_value=MagicMock()):
            result = await service.toggle_enable_status("pdf_loader", False)
        assert result["success"] is True
        assert loader.is_enable is False

    async def test_toggle_enable_status_not_found(self, mock_session):
        service = LoadConfigurationService(mock_session)
        r = MagicMock()
        r.scalars.return_value.first.return_value = None
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.toggle_enable_status("nonexistent", True)
        assert result["success"] is False

    async def test_delete_documentloader_success(self, mock_session):
        service = LoadConfigurationService(mock_session)
        loader = _make_loader()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = loader
        mock_session.execute = AsyncMock(return_value=mock_result)

        with patch.object(service, 'soft_delete', new=AsyncMock(return_value=True)):
            result = await service.delete_documentloader(1)
        assert result["success"] is True

    async def test_delete_documentloader_not_found(self, mock_session):
        service = LoadConfigurationService(mock_session)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.delete_documentloader(999)
        assert result["success"] is False

    async def test_restore_documentloader_success(self, mock_session):
        service = LoadConfigurationService(mock_session)
        loader = _make_loader(deleted=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(loader))

        with patch.object(service, 'restore', new=AsyncMock(return_value=True)):
            result = await service.restore_documentloader(1)
        assert result["success"] is True

    async def test_restore_documentloader_not_found(self, mock_session):
        service = LoadConfigurationService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.restore_documentloader(999)
        assert result["success"] is False

    async def test_get_document_loaders_paginated(self, mock_session):
        service = LoadConfigurationService(mock_session)
        loaders = [_make_loader(1), _make_loader(2, "docx_loader")]
        count_r = MagicMock()
        count_r.scalar.return_value = 2
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = loaders
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        with patch.object(DocumentLoaderRead, 'model_validate', return_value=MagicMock()):
            result = await service.get_document_loaders_paginated(page=1, page_size=10)
        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 2

    async def test_get_document_loaders_grouped_by_file_type(self, mock_session):
        service = LoadConfigurationService(mock_session)
        loader = _make_loader()
        r = MagicMock()
        r.scalars.return_value.all.return_value = [loader]
        mock_session.execute = AsyncMock(return_value=r)

        mock_loader_cls = MagicMock()
        mock_loader_cls.file_types = MagicMock(return_value=[".pdf"])

        with patch(
            "foundation.engine.processing.loader.factory.LoaderFactory"
        ) as mock_factory:
            mock_factory.is_registered.return_value = True
            mock_factory.get_loader_class.return_value = mock_loader_cls

            with patch.object(DocumentLoaderRead, 'model_validate') as mock_validate:
                mock_validate.return_value.model_dump.return_value = {
                    "id": 1, "loader_code": "pdf_loader"
                }
                result = await service.get_document_loaders_grouped_by_file_type()
        assert result["success"] is True

    async def test_get_all_supported_file_types(self, mock_session):
        service = LoadConfigurationService(mock_session)
        mock_loader_cls = MagicMock()
        mock_loader_cls.file_types.return_value = [".pdf", ".docx"]

        with patch(
            "foundation.engine.processing.loader.factory.LoaderFactory"
        ) as mock_factory:
            mock_factory.list_loaders.return_value = ["pdf_loader"]
            mock_factory.get_loader_class.return_value = mock_loader_cls

            result = await service.get_all_supported_file_types()
        assert result["success"] is True
        assert ".pdf" in result["data"]

    async def test_get_document_loaders_by_file_extension_found(self, mock_session):
        service = LoadConfigurationService(mock_session)
        loader = _make_loader()
        r = MagicMock()
        r.scalars.return_value.all.return_value = [loader]
        mock_session.execute = AsyncMock(return_value=r)

        with patch(
            "foundation.engine.processing.loader.factory.LoaderFactory"
        ) as mock_factory:
            mock_factory.get_loaders_for_extension.return_value = ["pdf_loader"]
            with patch.object(DocumentLoaderRead, 'model_validate') as mock_validate:
                mock_read = MagicMock()
                mock_read.loader_code = "pdf_loader"
                mock_validate.return_value = mock_read
                result = await service.get_document_loaders_by_file_extension(".pdf")
        assert result["success"] is True

    async def test_get_document_loaders_by_file_extension_no_match(self, mock_session):
        service = LoadConfigurationService(mock_session)
        with patch(
            "foundation.engine.processing.loader.factory.LoaderFactory"
        ) as mock_factory:
            mock_factory.get_loaders_for_extension.return_value = []
            result = await service.get_document_loaders_by_file_extension(".xyz")
        assert result["success"] is True
        assert result["data"] == []

    def test_get_document_loader_by_code_sync_found(self):
        sync_session = MagicMock()
        loader = _make_loader()
        r = MagicMock()
        r.scalars.return_value.first.return_value = loader
        sync_session.execute = MagicMock(return_value=r)

        result = LoadConfigurationService.get_document_loader_by_code_sync(sync_session, "pdf_loader")
        assert result is loader

    async def test_get_document_loaders_paginated_raises_on_db_error(self, mock_session):
        service = LoadConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.get_document_loaders_paginated()

    async def test_create_document_loader_raises_on_db_error(self, mock_session):
        service = LoadConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        data = DocumentLoaderCreate(
            loader_code="pdf_loader",
            display_name="PDF",
            class_path="some.path",
        )
        with pytest.raises(RuntimeError):
            await service.create_document_loader(data)

    async def test_update_document_loader_raises_on_db_error(self, mock_session):
        service = LoadConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        data = DocumentLoaderUpdate(display_name="X")
        with pytest.raises(RuntimeError):
            await service.update_document_loader("pdf_loader", data)

    async def test_toggle_enable_status_raises_on_db_error(self, mock_session):
        service = LoadConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.toggle_enable_status("pdf_loader", True)

    async def test_delete_documentloader_raises_on_db_error(self, mock_session):
        service = LoadConfigurationService(mock_session)
        loader = _make_loader()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = loader
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock(side_effect=RuntimeError("commit fail"))

        with pytest.raises(RuntimeError):
            await service.delete_documentloader(1)

    async def test_restore_documentloader_raises_on_db_error(self, mock_session):
        service = LoadConfigurationService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await service.restore_documentloader(1)

    async def test_get_document_loader_by_code_found(self, mock_session):
        service = LoadConfigurationService(mock_session)
        loader = _make_loader()
        r = MagicMock()
        r.scalars.return_value.first.return_value = loader
        mock_session.execute = AsyncMock(return_value=r)

        with patch.object(DocumentLoaderRead, 'model_validate', return_value=MagicMock()):
            result = await service.get_document_loader_by_code("pdf_loader")
        assert result["success"] is True

    async def test_get_document_loader_by_code_not_found(self, mock_session):
        service = LoadConfigurationService(mock_session)
        r = MagicMock()
        r.scalars.return_value.first.return_value = None
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.get_document_loader_by_code("nonexistent")
        assert result["success"] is False

    async def test_get_all_supported_file_types_deduplicates(self, mock_session):
        service = LoadConfigurationService(mock_session)
        mock_loader_cls = MagicMock()
        mock_loader_cls.file_types.return_value = [".pdf", ".pdf", ".docx"]

        with patch(
            "foundation.engine.processing.loader.factory.LoaderFactory"
        ) as mock_factory:
            mock_factory.list_loaders.return_value = ["pdf_loader", "pdf_loader2"]
            mock_factory.get_loader_class.return_value = mock_loader_cls

            result = await service.get_all_supported_file_types()
        assert result["data"].count(".pdf") == 1

    def test_get_document_loader_by_code_sync_fallback_when_enabled_not_found(self):
        sync_session = MagicMock()
        loader = _make_loader(enabled=False)
        r = MagicMock()
        r.scalars.return_value.first.side_effect = [None, loader]
        sync_session.execute = MagicMock(return_value=r)

        result = LoadConfigurationService.get_document_loader_by_code_sync(sync_session, "pdf_loader")
        assert result is loader

    def test_get_document_loader_by_code_sync_raises_on_db_error(self):
        sync_session = MagicMock()
        sync_session.execute = MagicMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            LoadConfigurationService.get_document_loader_by_code_sync(sync_session, "code")

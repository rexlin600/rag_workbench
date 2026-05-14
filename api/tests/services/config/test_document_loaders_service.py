"""Unit tests for DocumentLoaderService."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.config.document_loaders_service import DocumentLoaderService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service(mock_session):
    return DocumentLoaderService(mock_session)


_DT = datetime(2024, 1, 1, 0, 0, 0)

_LOADER_FACTORY_PATH = "src.services.workflow.loaders.LoaderFactory"


def _make_loader(**overrides):
    """Create a mock DocumentLoader object with valid datetime fields."""
    obj = MagicMock()
    obj.id = overrides.get("id", 1)
    obj.loader_code = overrides.get("loader_code", "txt_loader")
    obj.display_name = overrides.get("display_name", "TXT Loader")
    obj.description = overrides.get("description", "desc")
    obj.class_path = overrides.get("class_path", "some.path.Loader")
    obj.is_enable = overrides.get("is_enable", True)
    obj.parameters = overrides.get("parameters", [])
    obj.created_at = overrides.get("created_at", _DT)
    obj.updated_at = overrides.get("updated_at", _DT)
    obj.deleted_flag = False
    return obj


# ---------------------------------------------------------------------------
# get_document_loaders_paginated
# ---------------------------------------------------------------------------

class TestGetDocumentLoadersPaginated:
    @pytest.mark.asyncio
    async def test_success_with_data(self, service, mock_session):
        mock_loader = _make_loader()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_loader]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_document_loaders_paginated(page=1, page_size=20)

        assert result["success"] is True
        assert result["data"]["pagination"]["total"] == 1

    @pytest.mark.asyncio
    async def test_empty(self, service, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.get_document_loaders_paginated()

        assert result["success"] is True
        assert result["data"]["items"] == []

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_document_loaders_paginated()


# ---------------------------------------------------------------------------
# get_document_loaders_grouped_by_file_type
# ---------------------------------------------------------------------------

class TestGetDocumentLoadersGroupedByFileType:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_session):
        loader1 = _make_loader(id=1, loader_code="txt_loader")
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [loader1]
        mock_session.execute = AsyncMock(return_value=data_result)

        mock_loader_cls = MagicMock()
        mock_loader_cls.file_types.return_value = [".txt", ".md"]

        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.is_registered.return_value = True
            mock_factory.get_loader_class.return_value = mock_loader_cls

            result = await service.get_document_loaders_grouped_by_file_type()

        assert result["success"] is True
        assert len(result["data"]) == 2

    @pytest.mark.asyncio
    async def test_unregistered_loader_skipped(self, service, mock_session):
        loader1 = _make_loader(id=1, loader_code="unknown_loader")
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [loader1]
        mock_session.execute = AsyncMock(return_value=data_result)

        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.is_registered.return_value = False

            result = await service.get_document_loaders_grouped_by_file_type()

        assert result["success"] is True
        assert result["data"] == []

    @pytest.mark.asyncio
    async def test_loader_cls_no_file_types(self, service, mock_session):
        loader1 = _make_loader(id=1, loader_code="txt_loader")
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [loader1]
        mock_session.execute = AsyncMock(return_value=data_result)

        mock_loader_cls = MagicMock(spec=[])  # no file_types attribute

        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.is_registered.return_value = True
            mock_factory.get_loader_class.return_value = mock_loader_cls

            result = await service.get_document_loaders_grouped_by_file_type()

        assert result["success"] is True
        assert result["data"] == []

    @pytest.mark.asyncio
    async def test_file_types_callable_exception(self, service, mock_session):
        loader1 = _make_loader(id=1, loader_code="txt_loader")
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [loader1]
        mock_session.execute = AsyncMock(return_value=data_result)

        mock_loader_cls = MagicMock()
        mock_loader_cls.file_types.side_effect = Exception("file_types error")

        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.is_registered.return_value = True
            mock_factory.get_loader_class.return_value = mock_loader_cls

            result = await service.get_document_loaders_grouped_by_file_type()

        assert result["success"] is True
        assert result["data"] == []

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.get_document_loaders_grouped_by_file_type()


# ---------------------------------------------------------------------------
# get_all_supported_file_types
# ---------------------------------------------------------------------------

class TestGetAllSupportedFileTypes:
    @pytest.mark.asyncio
    async def test_success(self, service):
        mock_loader_cls = MagicMock()
        mock_loader_cls.file_types.return_value = [".txt", ".md"]

        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.list_loaders.return_value = ["txt_loader"]
            mock_factory.get_loader_class.return_value = mock_loader_cls

            result = await service.get_all_supported_file_types()

        assert result["success"] is True
        assert result["data"] == [".md", ".txt"]  # sorted

    @pytest.mark.asyncio
    async def test_no_loaders(self, service):
        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.list_loaders.return_value = []

            result = await service.get_all_supported_file_types()

        assert result["success"] is True
        assert result["data"] == []

    @pytest.mark.asyncio
    async def test_exception_in_file_types(self, service):
        mock_loader_cls = MagicMock()
        mock_loader_cls.file_types.side_effect = Exception("fail")

        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.list_loaders.return_value = ["bad_loader"]
            mock_factory.get_loader_class.return_value = mock_loader_cls

            result = await service.get_all_supported_file_types()

        assert result["success"] is True
        assert result["data"] == []

    @pytest.mark.asyncio
    async def test_factory_exception(self, service):
        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.list_loaders.side_effect = Exception("factory fail")

            with pytest.raises(Exception, match="factory fail"):
                await service.get_all_supported_file_types()


# ---------------------------------------------------------------------------
# create_document_loader
# ---------------------------------------------------------------------------

class TestCreateDocumentLoader:
    @pytest.mark.asyncio
    async def test_create_success(self, service, mock_session):
        from src.schemas.document.document_loader import DocumentLoaderCreate

        create_data = DocumentLoaderCreate(
            loader_code="new_loader",
            display_name="New Loader",
            class_path="some.path.Loader",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)

        async def _refresh(obj):
            obj.id = 99
            obj.created_at = _DT
            obj.updated_at = _DT

        mock_session.refresh = AsyncMock(side_effect=_refresh)

        result = await service.create_document_loader(create_data)

        assert result["success"] is True
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_duplicate(self, service, mock_session):
        from src.schemas.document.document_loader import DocumentLoaderCreate

        create_data = DocumentLoaderCreate(
            loader_code="existing_loader",
            display_name="Existing",
            class_path="some.path.Loader",
        )

        existing = _make_loader(loader_code="existing_loader")
        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=existing_result)

        result = await service.create_document_loader(create_data)

        assert result["success"] is False
        assert "已存在" in result["message"]

    @pytest.mark.asyncio
    async def test_create_exception_rollback(self, service, mock_session):
        from src.schemas.document.document_loader import DocumentLoaderCreate

        create_data = DocumentLoaderCreate(
            loader_code="fail_loader",
            display_name="Fail",
            class_path="some.path.Fail",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with pytest.raises(Exception, match="commit fail"):
            await service.create_document_loader(create_data)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# update_document_loader
# ---------------------------------------------------------------------------

class TestUpdateDocumentLoader:
    @pytest.mark.asyncio
    async def test_update_success(self, service, mock_session):
        from src.schemas.document.document_loader import DocumentLoaderUpdate

        update_data = DocumentLoaderUpdate(display_name="Updated")
        existing = _make_loader(loader_code="txt_loader")

        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=existing,
        ):
            result = await service.update_document_loader("txt_loader", update_data)

        assert result["success"] is True
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_not_found(self, service, mock_session):
        from src.schemas.document.document_loader import DocumentLoaderUpdate

        update_data = DocumentLoaderUpdate(display_name="Updated")

        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=None,
        ):
            result = await service.update_document_loader("nonexistent", update_data)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_update_excludes_is_enable(self, service, mock_session):
        from src.schemas.document.document_loader import DocumentLoaderUpdate

        update_data = DocumentLoaderUpdate(display_name="Updated", is_enable=False)
        existing = _make_loader(loader_code="txt_loader", is_enable=True)

        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=existing,
        ):
            result = await service.update_document_loader("txt_loader", update_data)

        assert result["success"] is True
        assert existing.is_enable is True

    @pytest.mark.asyncio
    async def test_update_exception_rollback(self, service, mock_session):
        from src.schemas.document.document_loader import DocumentLoaderUpdate

        update_data = DocumentLoaderUpdate(display_name="Updated")
        existing = _make_loader(loader_code="txt_loader")

        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=existing,
        ):
            mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))
            with pytest.raises(Exception, match="commit fail"):
                await service.update_document_loader("txt_loader", update_data)
            mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# toggle_enable_status
# ---------------------------------------------------------------------------

class TestToggleEnableStatus:
    @pytest.mark.asyncio
    async def test_enable(self, service, mock_session):
        existing = _make_loader(loader_code="txt_loader", is_enable=False)

        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=existing,
        ):
            result = await service.toggle_enable_status("txt_loader", True)

        assert result["success"] is True
        assert existing.is_enable is True

    @pytest.mark.asyncio
    async def test_disable(self, service, mock_session):
        existing = _make_loader(loader_code="txt_loader", is_enable=True)

        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=existing,
        ):
            result = await service.toggle_enable_status("txt_loader", False)

        assert result["success"] is True
        assert existing.is_enable is False

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=None,
        ):
            result = await service.toggle_enable_status("nonexistent", True)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_toggle_exception(self, service, mock_session):
        existing = _make_loader(loader_code="txt_loader")

        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=existing,
        ):
            mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))
            with pytest.raises(Exception, match="commit fail"):
                await service.toggle_enable_status("txt_loader", True)
            mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# _get_loader_safe_async
# ---------------------------------------------------------------------------

class TestGetLoaderSafeAsync:
    @pytest.mark.asyncio
    async def test_returns_enabled_loader(self, mock_session):
        mock_loader = _make_loader(loader_code="txt_loader", is_enable=True)
        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = mock_loader
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await DocumentLoaderService._get_loader_safe_async(
            mock_session, "txt_loader"
        )

        assert result is mock_loader

    @pytest.mark.asyncio
    async def test_falls_back_to_disabled_loader(self, mock_session):
        mock_loader = _make_loader(loader_code="txt_loader", is_enable=False)
        enabled_result = MagicMock()
        enabled_result.scalars.return_value.first.return_value = None
        disabled_result = MagicMock()
        disabled_result.scalars.return_value.first.return_value = mock_loader
        mock_session.execute = AsyncMock(
            side_effect=[enabled_result, disabled_result]
        )

        result = await DocumentLoaderService._get_loader_safe_async(
            mock_session, "txt_loader"
        )

        assert result is mock_loader

    @pytest.mark.asyncio
    async def test_not_found(self, mock_session):
        enabled_result = MagicMock()
        enabled_result.scalars.return_value.first.return_value = None
        disabled_result = MagicMock()
        disabled_result.scalars.return_value.first.return_value = None
        mock_session.execute = AsyncMock(
            side_effect=[enabled_result, disabled_result]
        )

        result = await DocumentLoaderService._get_loader_safe_async(
            mock_session, "nonexistent"
        )

        assert result is None


# ---------------------------------------------------------------------------
# get_document_loader_by_code_sync
# ---------------------------------------------------------------------------

class TestGetDocumentLoaderByCodeSync:
    def test_found_enabled(self):
        mock_db = MagicMock()
        mock_loader = _make_loader(loader_code="txt_loader")
        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = mock_loader
        mock_db.execute.return_value = mock_result

        result = DocumentLoaderService.get_document_loader_by_code_sync(
            mock_db, "txt_loader"
        )

        assert result is mock_loader

    def test_falls_back_to_disabled(self):
        mock_db = MagicMock()
        mock_loader = _make_loader(loader_code="txt_loader", is_enable=False)
        enabled_result = MagicMock()
        enabled_result.scalars.return_value.first.return_value = None
        disabled_result = MagicMock()
        disabled_result.scalars.return_value.first.return_value = mock_loader
        mock_db.execute.side_effect = [enabled_result, disabled_result]

        result = DocumentLoaderService.get_document_loader_by_code_sync(
            mock_db, "txt_loader"
        )

        assert result is mock_loader

    def test_not_found(self):
        mock_db = MagicMock()
        enabled_result = MagicMock()
        enabled_result.scalars.return_value.first.return_value = None
        disabled_result = MagicMock()
        disabled_result.scalars.return_value.first.return_value = None
        mock_db.execute.side_effect = [enabled_result, disabled_result]

        result = DocumentLoaderService.get_document_loader_by_code_sync(
            mock_db, "nonexistent"
        )

        assert result is None

    def test_exception(self):
        mock_db = MagicMock()
        mock_db.execute.side_effect = Exception("DB error")

        with pytest.raises(Exception, match="DB error"):
            DocumentLoaderService.get_document_loader_by_code_sync(
                mock_db, "code"
            )


# ---------------------------------------------------------------------------
# get_document_loader_by_code
# ---------------------------------------------------------------------------

class TestGetDocumentLoaderByCode:
    @pytest.mark.asyncio
    async def test_found(self, service, mock_session):
        mock_loader = _make_loader(loader_code="txt_loader")
        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=mock_loader,
        ):
            result = await service.get_document_loader_by_code("txt_loader")

        assert result["success"] is True
        assert result["data"].loader_code == "txt_loader"

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, return_value=None,
        ):
            result = await service.get_document_loader_by_code("nonexistent")

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        with patch.object(
            DocumentLoaderService, "_get_loader_safe_async",
            new_callable=AsyncMock, side_effect=Exception("DB error"),
        ):
            with pytest.raises(Exception, match="DB error"):
                await service.get_document_loader_by_code("code")


# ---------------------------------------------------------------------------
# get_document_loaders_by_file_extension
# ---------------------------------------------------------------------------

class TestGetDocumentLoadersByFileExtension:
    @pytest.mark.asyncio
    async def test_no_matching_ids(self, service):
        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.get_loaders_for_extension.return_value = []

            result = await service.get_document_loaders_by_file_extension(".xyz")

        assert result["success"] is True
        assert result["data"] == []

    @pytest.mark.asyncio
    async def test_with_matching_loaders(self, service, mock_session):
        mock_loader = _make_loader(loader_code="txt_loader")
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_loader]
        mock_session.execute = AsyncMock(return_value=data_result)

        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.get_loaders_for_extension.return_value = ["txt_loader"]

            result = await service.get_document_loaders_by_file_extension(".txt")

        assert result["success"] is True
        assert len(result["data"]) == 1

    @pytest.mark.asyncio
    async def test_exception(self, service):
        with patch(_LOADER_FACTORY_PATH) as mock_factory:
            mock_factory.get_loaders_for_extension.side_effect = Exception("fail")

            with pytest.raises(Exception, match="fail"):
                await service.get_document_loaders_by_file_extension(".txt")


# ---------------------------------------------------------------------------
# delete_documentloader
# ---------------------------------------------------------------------------

class TestDeleteDocumentLoader:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, mock_session):
        mock_obj = _make_loader(id=1)
        with patch.object(service, "get_by_id", new_callable=AsyncMock, return_value=mock_obj):
            with patch.object(service, "soft_delete", new_callable=AsyncMock):
                result = await service.delete_documentloader(1)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_delete_not_found(self, service, mock_session):
        with patch.object(service, "get_by_id", new_callable=AsyncMock, return_value=None):
            result = await service.delete_documentloader(999)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_delete_exception(self, service, mock_session):
        with patch.object(service, "get_by_id", new_callable=AsyncMock, side_effect=Exception("err")):
            with pytest.raises(Exception, match="err"):
                await service.delete_documentloader(1)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# restore_documentloader
# ---------------------------------------------------------------------------

class TestRestoreDocumentLoader:
    @pytest.mark.asyncio
    async def test_restore_success(self, service, mock_session):
        mock_obj = _make_loader(id=1)
        mock_obj.deleted_flag = True
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = mock_obj
        mock_session.execute = AsyncMock(return_value=result_mock)

        with patch.object(service, "restore", new_callable=AsyncMock):
            result = await service.restore_documentloader(1)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_restore_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.restore_documentloader(999)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_restore_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.restore_documentloader(1)
        mock_session.rollback.assert_called_once()

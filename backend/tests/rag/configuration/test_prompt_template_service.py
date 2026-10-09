from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from foundation.domains.ai_config.models.prompt_template import PromptTemplate
from foundation.domains.ai_config.services.prompt_template_service import (
    PromptTemplateManageService,
)
from foundation.domains.ai_config.schemas.req.prompt_template_req import (
    PromptTemplateCreate,
    PromptTemplateQuery,
    PromptTemplateUpdate,
)


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.delete = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _make_template(tmpl_id=1, template_code="rag_qa", version="v1.0", enabled=True, deleted=False):
    tmpl = MagicMock(spec=PromptTemplate)
    tmpl.id = tmpl_id
    tmpl.template_code = template_code
    tmpl.template_name = "RAG QA Template"
    tmpl.template_type = 1
    tmpl.language = 1
    tmpl.version = version
    tmpl.system_prompt = "You are a helpful assistant."
    tmpl.user_prompt_template = "Question: {question}\nContext: {context}"
    tmpl.variables = {}
    tmpl.example_input = None
    tmpl.example_output = None
    tmpl.description = "Test template"
    tmpl.is_enabled = enabled
    tmpl.deleted_flag = deleted
    tmpl.created_at = datetime(2024, 1, 1)
    tmpl.updated_at = datetime(2024, 1, 1)
    return tmpl


def _mock_single(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    r.scalar.return_value = 1 if item else 0
    r.scalars.return_value.all.return_value = [item] if item else []
    return r


class TestPromptTemplateManageService:
    async def test_create_template_success(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        existing_r = MagicMock()
        existing_r.scalar_one_or_none.return_value = None
        tmpl = _make_template()
        refresh_r = MagicMock()
        refresh_r.scalar_one_or_none.return_value = tmpl
        mock_session.execute = AsyncMock(side_effect=[existing_r, refresh_r])
        mock_session.refresh = AsyncMock(side_effect=lambda obj: None)

        data = PromptTemplateCreate(
            template_code="rag_qa",
            template_name="RAG QA",
            template_type=1,
            language=1,
            version="v1.0",
            user_prompt_template="Question: {question}",
            variables={},
        )

        with patch.object(service, '_to_info', return_value=MagicMock()):
            await service.create_template(data)
        mock_session.add.assert_called_once()
        mock_session.flush.assert_awaited_once()

    async def test_create_template_duplicate_raises_value_error(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        existing = _make_template()
        mock_session.execute = AsyncMock(return_value=_mock_single(existing))

        data = PromptTemplateCreate(
            template_code="rag_qa",
            template_name="RAG QA",
            template_type=1,
            language=1,
            version="v1.0",
            user_prompt_template="Question: {question}",
            variables={},
        )
        with pytest.raises(ValueError, match="已存在"):
            await service.create_template(data)

    async def test_get_template_found(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        tmpl = _make_template()
        mock_session.execute = AsyncMock(return_value=_mock_single(tmpl))

        with patch.object(service, '_to_info', return_value=MagicMock(id=1)):
            result = await service.get_template(1)
        assert result is not None

    async def test_get_template_not_found_returns_none(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.get_template(999)
        assert result is None

    async def test_update_template_success(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        tmpl = _make_template()
        mock_session.execute = AsyncMock(return_value=_mock_single(tmpl))
        mock_session.refresh = AsyncMock()

        data = PromptTemplateUpdate(template_name="Updated Name")
        with patch.object(service, '_to_info', return_value=MagicMock()):
            result = await service.update_template(1, data)
        assert result is not None

    async def test_update_template_not_found_returns_none(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        data = PromptTemplateUpdate(template_name="X")
        result = await service.update_template(999, data)
        assert result is None

    async def test_delete_template_success(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        tmpl = _make_template()
        mock_session.execute = AsyncMock(return_value=_mock_single(tmpl))

        result = await service.delete_template(1)
        assert result is True
        mock_session.delete.assert_awaited_once_with(tmpl)

    async def test_delete_template_not_found_returns_false(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.delete_template(999)
        assert result is False

    async def test_toggle_template_enable(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        tmpl = _make_template(enabled=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(tmpl))
        mock_session.refresh = AsyncMock()

        with patch.object(service, '_to_info', return_value=MagicMock()):
            result = await service.toggle_template(1, False)
        assert result is not None
        assert tmpl.is_enabled is False

    async def test_toggle_template_not_found_returns_none(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.toggle_template(999, True)
        assert result is None

    async def test_batch_delete_templates_success(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        templates = [_make_template(1), _make_template(2)]
        r = MagicMock()
        r.scalars.return_value.all.return_value = templates
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.batch_delete_templates([1, 2])
        assert result["success_count"] == 2
        assert result["failed_count"] == 0

    async def test_list_templates_returns_paginated(self, mock_session):
        from foundation.domains.ai_config.schemas.resp.prompt_template_resp import PromptTemplateInfo

        service = PromptTemplateManageService(mock_session)
        tmpl = _make_template()
        count_r = MagicMock()
        count_r.scalar.return_value = 1
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = [tmpl]
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        fake_info = PromptTemplateInfo(
            id=1,
            template_code="rag_qa",
            template_name="RAG QA",
            template_type=1,
            language=1,
            version="v1.0",
            system_prompt=None,
            user_prompt_template="Question: {question}",
            variables={},
            example_input=None,
            example_output=None,
            description=None,
            is_enabled=True,
            created_at=datetime(2024, 1, 1),
            updated_at=datetime(2024, 1, 1),
            template_type_name="RAG查询",
            language_name="中文",
        )
        with patch.object(service, '_to_info', return_value=fake_info):
            result = await service.list_templates(page=1, page_size=20)
        assert result.pagination.total == 1

    async def test_list_templates_with_query_filters(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        count_r = MagicMock()
        count_r.scalar.return_value = 0
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        query = PromptTemplateQuery(
            template_code="rag",
            template_name="QA",
            template_type=1,
            language=1,
            is_enabled=True,
        )
        result = await service.list_templates(page=1, page_size=20, query=query)
        assert result.pagination.total == 0
        assert result.pagination.total_pages == 0

    async def test_list_templates_with_sort_by_valid_field(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        count_r = MagicMock()
        count_r.scalar.return_value = 0
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        query = PromptTemplateQuery(sort_by="template_name", sort_order="desc")
        result = await service.list_templates(page=1, page_size=20, query=query)
        assert result.pagination.total == 0

    async def test_list_templates_with_sort_by_invalid_field_uses_default(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        count_r = MagicMock()
        count_r.scalar.return_value = 0
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        query = PromptTemplateQuery(sort_by="nonexistent_field")
        result = await service.list_templates(page=1, page_size=20, query=query)
        assert result.pagination.total == 0

    async def test_list_templates_with_sort_asc(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        count_r = MagicMock()
        count_r.scalar.return_value = 0
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        query = PromptTemplateQuery(sort_by="created_at", sort_order="asc")
        result = await service.list_templates(page=1, page_size=20, query=query)
        assert result.pagination.total == 0

    async def test_update_template_version_conflict_raises(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        tmpl = _make_template(tmpl_id=1, version="v1.0")
        existing_other = _make_template(tmpl_id=2, version="v2.0")
        first_r = _mock_single(tmpl)
        second_r = _mock_single(existing_other)
        mock_session.execute = AsyncMock(side_effect=[first_r, second_r])

        data = PromptTemplateUpdate(version="v2.0")
        with pytest.raises(ValueError, match="已存在"):
            await service.update_template(1, data)

    async def test_batch_toggle_templates_enables(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        execute_r = MagicMock()
        execute_r.rowcount = 3
        mock_session.execute = AsyncMock(return_value=execute_r)

        result = await service.batch_toggle_templates([1, 2, 3], is_enabled=True)
        assert result["updated_count"] == 3

    async def test_batch_toggle_templates_disables(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        execute_r = MagicMock()
        execute_r.rowcount = 2
        mock_session.execute = AsyncMock(return_value=execute_r)

        result = await service.batch_toggle_templates([1, 2], is_enabled=False)
        assert result["updated_count"] == 2
        assert "禁用" in result["message"] or "更新" in result["message"]

    async def test_batch_delete_templates_empty_list(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        r = MagicMock()
        r.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=r)

        result = await service.batch_delete_templates([])
        assert result["success_count"] == 0
        assert result["failed_count"] == 0

    async def test_list_templates_db_error_raises(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError, match="db error"):
            await service.list_templates(page=1, page_size=20)

    async def test_get_template_db_error_raises(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError, match="db error"):
            await service.get_template(1)

    async def test_create_template_db_error_raises(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))
        mock_session.flush = AsyncMock(side_effect=RuntimeError("flush error"))
        mock_session.add = MagicMock()

        data = PromptTemplateCreate(
            template_code="new_code",
            template_name="New Template",
            template_type=1,
            language=1,
            version="v1.0",
            user_prompt_template="{question}",
            variables={},
        )
        with pytest.raises(RuntimeError, match="flush error"):
            await service.create_template(data)

    async def test_update_template_db_error_raises(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        tmpl = _make_template()
        mock_session.execute = AsyncMock(return_value=_mock_single(tmpl))
        mock_session.flush = AsyncMock(side_effect=RuntimeError("flush error"))

        data = PromptTemplateUpdate(template_name="New Name")
        with pytest.raises(RuntimeError, match="flush error"):
            await service.update_template(1, data)

    async def test_delete_template_db_error_raises(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        tmpl = _make_template()
        mock_session.execute = AsyncMock(return_value=_mock_single(tmpl))
        mock_session.delete = AsyncMock(side_effect=RuntimeError("delete error"))

        with pytest.raises(RuntimeError, match="delete error"):
            await service.delete_template(1)

    async def test_toggle_template_db_error_raises(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        tmpl = _make_template()
        mock_session.execute = AsyncMock(return_value=_mock_single(tmpl))
        mock_session.flush = AsyncMock(side_effect=RuntimeError("flush error"))

        with pytest.raises(RuntimeError, match="flush error"):
            await service.toggle_template(1, True)

    async def test_batch_delete_db_error_raises(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError, match="db error"):
            await service.batch_delete_templates([1, 2])

    async def test_batch_toggle_db_error_raises(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError, match="db error"):
            await service.batch_toggle_templates([1, 2], True)

    async def test_list_templates_empty_total_pages_zero(self, mock_session):
        service = PromptTemplateManageService(mock_session)
        count_r = MagicMock()
        count_r.scalar.return_value = 0
        list_r = MagicMock()
        list_r.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[count_r, list_r])

        result = await service.list_templates(page=1, page_size=20)
        assert result.pagination.total_pages == 0

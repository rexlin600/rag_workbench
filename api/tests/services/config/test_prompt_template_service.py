"""Unit tests for PromptTemplateManageService."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.services.config.prompt_template_manage_service import PromptTemplateManageService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service(mock_session):
    return PromptTemplateManageService(mock_session)


_DT = datetime(2024, 1, 1, 0, 0, 0)


def _make_template(**overrides):
    """Create a mock PromptTemplate object."""
    obj = MagicMock()
    obj.id = overrides.get("id", 1)
    obj.template_code = overrides.get("template_code", "rag_default")
    obj.template_name = overrides.get("template_name", "RAG Default")
    obj.template_type = overrides.get("template_type", 1)
    obj.language = overrides.get("language", 1)
    obj.version = overrides.get("version", "v1.0")
    obj.system_prompt = overrides.get("system_prompt", "You are a helpful assistant")
    obj.user_prompt_template = overrides.get("user_prompt_template", "{context}\n{query}")
    obj.variables = overrides.get("variables", {})
    obj.example_input = overrides.get("example_input", None)
    obj.example_output = overrides.get("example_output", None)
    obj.is_default = overrides.get("is_default", True)
    obj.is_system = overrides.get("is_system", True)
    obj.is_enabled = overrides.get("is_enabled", True)
    obj.description = overrides.get("description", "desc")
    obj.created_at = overrides.get("created_at", _DT)
    obj.updated_at = overrides.get("updated_at", _DT)
    obj.deleted_flag = False
    return obj


# ---------------------------------------------------------------------------
# _to_info
# ---------------------------------------------------------------------------

class TestToInfo:
    def test_converts_template_to_info(self, service):
        template = _make_template()

        info = service._to_info(template)

        assert info.id == 1
        assert info.template_code == "rag_default"
        assert info.template_type_name == "RAG查询"
        assert info.language_name == "中文"

    def test_different_types_and_languages(self, service):
        """Test with different valid template_type and language values."""
        for t_type, t_name in [(2, "查询重写"), (3, "HyDE"), (5, "内容摘要")]:
            template = _make_template(template_type=t_type, language=2)
            info = service._to_info(template)
            assert info.template_type_name == t_name
            assert info.language_name == "英文"


# ---------------------------------------------------------------------------
# list_templates
# ---------------------------------------------------------------------------

class TestListTemplates:
    @pytest.mark.asyncio
    async def test_default_no_query(self, service, mock_session):
        mock_template = _make_template()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_template]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.list_templates(page=1, page_size=20)

        assert len(result.items) == 1
        assert result.pagination.total == 1

    @pytest.mark.asyncio
    async def test_with_query_filters(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateQuery

        query = PromptTemplateQuery(
            template_code="rag",
            template_type=1,
            is_enabled=True,
        )
        mock_template = _make_template()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_template]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.list_templates(page=1, page_size=20, query=query)

        assert len(result.items) == 1

    @pytest.mark.asyncio
    async def test_with_sorting(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateQuery

        query = PromptTemplateQuery(sort_by="template_name", sort_order="asc")
        mock_template = _make_template()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_template]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.list_templates(query=query)

        assert len(result.items) == 1

    @pytest.mark.asyncio
    async def test_with_invalid_sort_field(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateQuery

        query = PromptTemplateQuery(sort_by="invalid_field")
        mock_template = _make_template()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_template]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.list_templates(query=query)

        assert len(result.items) == 1

    @pytest.mark.asyncio
    async def test_with_all_query_params(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateQuery

        query = PromptTemplateQuery(
            template_code="rag",
            template_name="default",
            template_type=1,
            language=1,
            is_enabled=True,
            is_system=False,
        )
        mock_template = _make_template()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_template]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.list_templates(query=query)

        assert len(result.items) == 1

    @pytest.mark.asyncio
    async def test_desc_sort_order(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateQuery

        query = PromptTemplateQuery(sort_by="id", sort_order="desc")
        mock_template = _make_template()
        count_result = MagicMock()
        count_result.scalar.return_value = 1
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [mock_template]
        mock_session.execute = AsyncMock(side_effect=[count_result, data_result])

        result = await service.list_templates(query=query)

        assert len(result.items) == 1

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.list_templates()


# ---------------------------------------------------------------------------
# get_template
# ---------------------------------------------------------------------------

class TestGetTemplate:
    @pytest.mark.asyncio
    async def test_found(self, service, mock_session):
        mock_template = _make_template()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = mock_template
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_template(1)

        assert result is not None
        assert result.id == 1

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.get_template(999)

        assert result is None


# ---------------------------------------------------------------------------
# create_template
# ---------------------------------------------------------------------------

class TestCreateTemplate:
    @pytest.mark.asyncio
    async def test_create_success(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateCreate

        create_data = PromptTemplateCreate(
            template_code="new_template",
            template_name="New Template",
            template_type=1,
            user_prompt_template="{context}\n{query}",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)

        async def _refresh(obj):
            obj.id = 42
            obj.created_at = _DT
            obj.updated_at = _DT

        mock_session.refresh = AsyncMock(side_effect=_refresh)

        result = await service.create_template(create_data)

        assert result.id == 42
        assert result.template_code == "new_template"

    @pytest.mark.asyncio
    async def test_create_duplicate_raises(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateCreate

        create_data = PromptTemplateCreate(
            template_code="rag_default",
            template_name="RAG Default",
            template_type=1,
            version="v1.0",
            user_prompt_template="{context}\n{query}",
        )

        existing = _make_template(template_code="rag_default", version="v1.0")
        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=existing_result)

        with pytest.raises(ValueError, match="组合已存在"):
            await service.create_template(create_data)

    @pytest.mark.asyncio
    async def test_create_exception(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateCreate

        create_data = PromptTemplateCreate(
            template_code="fail",
            template_name="Fail",
            template_type=1,
            user_prompt_template="{context}",
        )

        existing_result = MagicMock()
        existing_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=existing_result)
        mock_session.flush = AsyncMock(side_effect=Exception("flush fail"))

        with pytest.raises(Exception, match="flush fail"):
            await service.create_template(create_data)


# ---------------------------------------------------------------------------
# update_template
# ---------------------------------------------------------------------------

class TestUpdateTemplate:
    @pytest.mark.asyncio
    async def test_update_success(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateUpdate

        update_data = PromptTemplateUpdate(template_name="Updated")
        existing = _make_template(is_system=False)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_template(1, update_data)

        assert result is not None
        mock_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_not_found(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateUpdate

        update_data = PromptTemplateUpdate(template_name="Updated")
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_template(999, update_data)

        assert result is None

    @pytest.mark.asyncio
    async def test_update_system_template_type_raises(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateUpdate

        update_data = PromptTemplateUpdate(template_type=2)
        existing = _make_template(is_system=True, template_type=1)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        with pytest.raises(ValueError, match="系统模板不允许修改模板类型"):
            await service.update_template(1, update_data)

    @pytest.mark.asyncio
    async def test_update_version_conflict_raises(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateUpdate

        update_data = PromptTemplateUpdate(version="v2.0")
        existing = _make_template(is_system=False, version="v1.0")
        conflict = _make_template(id=2, template_code="rag_default", version="v2.0")

        result_mock1 = MagicMock()
        result_mock1.scalar_one_or_none.return_value = existing
        result_mock2 = MagicMock()
        result_mock2.scalar_one_or_none.return_value = conflict
        mock_session.execute = AsyncMock(side_effect=[result_mock1, result_mock2])

        with pytest.raises(ValueError, match="组合已存在"):
            await service.update_template(1, update_data)

    @pytest.mark.asyncio
    async def test_update_system_template_same_type_allowed(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateUpdate

        # System template can update name if template_type is same
        update_data = PromptTemplateUpdate(template_type=1, template_name="New Name")
        existing = _make_template(is_system=True, template_type=1)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.update_template(1, update_data)

        assert result is not None

    @pytest.mark.asyncio
    async def test_update_exception(self, service, mock_session):
        from src.schemas.config.prompt_template import PromptTemplateUpdate

        update_data = PromptTemplateUpdate(template_name="Updated")
        existing = _make_template(is_system=False)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.flush = AsyncMock(side_effect=Exception("flush fail"))

        with pytest.raises(Exception, match="flush fail"):
            await service.update_template(1, update_data)


# ---------------------------------------------------------------------------
# delete_template
# ---------------------------------------------------------------------------

class TestDeleteTemplate:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, mock_session):
        existing = _make_template(is_system=False)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.delete_template(1)

        assert result is True
        mock_session.delete.assert_called_once_with(existing)
        mock_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.delete_template(999)

        assert result is False

    @pytest.mark.asyncio
    async def test_delete_system_template_raises(self, service, mock_session):
        existing = _make_template(is_system=True)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        with pytest.raises(ValueError, match="系统模板不允许删除"):
            await service.delete_template(1)

    @pytest.mark.asyncio
    async def test_delete_exception(self, service, mock_session):
        existing = _make_template(is_system=False)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.delete = AsyncMock(side_effect=Exception("delete fail"))

        with pytest.raises(Exception, match="delete fail"):
            await service.delete_template(1)


# ---------------------------------------------------------------------------
# toggle_template
# ---------------------------------------------------------------------------

class TestToggleTemplate:
    @pytest.mark.asyncio
    async def test_toggle_success(self, service, mock_session):
        existing = _make_template(is_enabled=True)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_template(1, False)

        assert result is not None
        assert existing.is_enabled is False
        mock_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_toggle_not_found(self, service, mock_session):
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await service.toggle_template(999, True)

        assert result is None

    @pytest.mark.asyncio
    async def test_toggle_exception(self, service, mock_session):
        existing = _make_template()
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = existing
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.flush = AsyncMock(side_effect=Exception("flush fail"))

        with pytest.raises(Exception, match="flush fail"):
            await service.toggle_template(1, True)


# ---------------------------------------------------------------------------
# batch_delete_templates
# ---------------------------------------------------------------------------

class TestBatchDeleteTemplates:
    @pytest.mark.asyncio
    async def test_mixed_system_and_normal(self, service, mock_session):
        normal = _make_template(id=1, is_system=False)
        system = _make_template(id=2, is_system=True)
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [normal, system]
        mock_session.execute = AsyncMock(return_value=data_result)

        result = await service.batch_delete_templates([1, 2])

        assert result["success_count"] == 1
        assert result["failed_count"] == 1
        assert 2 in result["failed_ids"]
        mock_session.delete.assert_called_once_with(normal)

    @pytest.mark.asyncio
    async def test_all_normal(self, service, mock_session):
        t1 = _make_template(id=1, is_system=False)
        t2 = _make_template(id=2, is_system=False)
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = [t1, t2]
        mock_session.execute = AsyncMock(return_value=data_result)

        result = await service.batch_delete_templates([1, 2])

        assert result["success_count"] == 2
        assert result["failed_count"] == 0

    @pytest.mark.asyncio
    async def test_empty_ids(self, service, mock_session):
        data_result = MagicMock()
        data_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=data_result)

        result = await service.batch_delete_templates([])

        assert result["success_count"] == 0

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.batch_delete_templates([1])


# ---------------------------------------------------------------------------
# batch_toggle_templates
# ---------------------------------------------------------------------------

class TestBatchToggleTemplates:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_session):
        update_result = MagicMock()
        update_result.rowcount = 3
        mock_session.execute = AsyncMock(return_value=update_result)

        result = await service.batch_toggle_templates([1, 2, 3], True)

        assert result["updated_count"] == 3
        assert "成功更新 3 个模板" in result["message"]

    @pytest.mark.asyncio
    async def test_disable(self, service, mock_session):
        update_result = MagicMock()
        update_result.rowcount = 1
        mock_session.execute = AsyncMock(return_value=update_result)

        result = await service.batch_toggle_templates([1], False)

        assert result["updated_count"] == 1

    @pytest.mark.asyncio
    async def test_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.batch_toggle_templates([1], True)

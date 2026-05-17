"""Unit tests for QAConfigDefaultsService."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.config.qa_config_defaults_service import QAConfigDefaultsService

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service(mock_session):
    return QAConfigDefaultsService(mock_session)


def _mock_result(return_value=None):
    """Create a mock execute result."""
    r = MagicMock()
    r.scalar_one_or_none.return_value = return_value
    return r


def _make_qa_config_defaults(**overrides):
    """Create a mock QAConfigDefaults object."""
    obj = MagicMock()
    obj.id = overrides.get("id", 1)
    obj.name = overrides.get("name", "Default Config")
    obj.description = overrides.get("description", "desc")
    obj.answer_llm_config = overrides.get("answer_llm_config", {
        "llm_config_id": 1,
        "prompt_template_mode": "custom",
        "llm_parameters": {"temperature": 1},
    })
    obj.fast_llm_config = overrides.get("fast_llm_config", {
        "llm_config_id": 2,
        "llm_parameters": {"temperature": 0.2},
    })
    obj.retrieval_config = overrides.get("retrieval_config", {
        "retrieve_n": 100,
        "top_k": 30,
        "similarity_threshold": 0.5,
        "enable_rerank": False,
        "rerank_top_n": 20,
        "rerank_threshold": 0.6,
    })
    obj.memory_config = overrides.get("memory_config", {
        "enabled": True,
        "recent_turns": 6,
    })
    obj.evaluation_llm_config = overrides.get("evaluation_llm_config", {
        "llm_config_id": 1,
        "prompt_template_mode": "custom",
        "llm_parameters": {"temperature": 1},
    })
    obj.is_active = overrides.get("is_active", True)
    obj.created_at = overrides.get("created_at", "2024-01-01T00:00:00")
    obj.updated_at = overrides.get("updated_at", "2024-01-01T00:00:00")
    obj.deleted_flag = False
    return obj


def _mock_llm():
    m = MagicMock()
    m.id = 1
    return m


def _validate_refs_mocks(num_fast_llm_bindings=0):
    """Generate execute mock side effects for _validate_refs.

    With prompt_template_mode="custom": answer_llm + eval_llm + fast_llm + (bindings * prompt)
    """
    effects = [
        _mock_result(_mock_llm()),  # answer llm
        _mock_result(_mock_llm()),  # eval llm
        _mock_result(_mock_llm()),  # fast llm
    ]
    for _ in range(num_fast_llm_bindings):
        effects.append(_mock_result(MagicMock()))
    return effects


def _make_eval_llm():
    """Default evaluation_llm for _validate_refs tests."""
    from src.schemas.config.qa_config_sections import AnswerLLMConfig
    return AnswerLLMConfig(llm_config_id=1, prompt_template_mode="custom")


# ---------------------------------------------------------------------------
# _sanitize_memory_config
# ---------------------------------------------------------------------------

class TestSanitizeMemoryConfig:
    def test_removes_summary_keys(self):
        raw = {
            "enabled": True,
            "recent_turns": 6,
            "summary_enabled": True,
            "summary_max_tokens": 600,
            "summary_update": "on_overflow",
        }
        result = QAConfigDefaultsService._sanitize_memory_config(raw)

        assert "summary_enabled" not in result
        assert "summary_max_tokens" not in result
        assert "summary_update" not in result
        assert result["enabled"] is True

    def test_empty_input(self):
        result = QAConfigDefaultsService._sanitize_memory_config({})
        assert result == {}

    def test_none_input(self):
        result = QAConfigDefaultsService._sanitize_memory_config(None)
        assert result == {}


# ---------------------------------------------------------------------------
# _sanitize_fast_llm_config
# ---------------------------------------------------------------------------

class TestSanitizeFastLLMConfig:
    def test_removes_summary_keys(self):
        raw = {
            "llm_config_id": 1,
            "summary_max_tokens": 600,
            "summary_update": "on_overflow",
        }
        result = QAConfigDefaultsService._sanitize_fast_llm_config(raw)

        assert "summary_max_tokens" not in result
        assert "summary_update" not in result
        assert result["llm_config_id"] == 1

    def test_empty_input(self):
        result = QAConfigDefaultsService._sanitize_fast_llm_config({})
        assert result == {}

    def test_none_input(self):
        result = QAConfigDefaultsService._sanitize_fast_llm_config(None)
        assert result == {}


# ---------------------------------------------------------------------------
# _get_active_record
# ---------------------------------------------------------------------------

class TestGetActiveRecord:
    @pytest.mark.asyncio
    async def test_found(self, service, mock_session):
        mock_config = _make_qa_config_defaults()
        mock_session.execute = AsyncMock(return_value=_mock_result(mock_config))

        result = await service._get_active_record()

        assert result is mock_config

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_session):
        mock_session.execute = AsyncMock(return_value=_mock_result(None))

        result = await service._get_active_record()

        assert result is None


# ---------------------------------------------------------------------------
# get_active_config
# ---------------------------------------------------------------------------

class TestGetActiveConfig:
    @pytest.mark.asyncio
    async def test_no_active_config(self, service):
        with patch.object(service, "_get_active_record", new_callable=AsyncMock, return_value=None):
            result = await service.get_active_config()

        assert result is None

    @pytest.mark.asyncio
    async def test_success_custom_mode(self, service, mock_session):
        """Custom mode with no prompt_template_id: only queries llm."""
        mock_config = _make_qa_config_defaults()

        mock_llm = MagicMock()
        mock_llm.id = 1
        mock_llm.provider = "openai"
        mock_llm.provider_display_name = "OpenAI"
        mock_llm.model_name = "gpt-4o"
        mock_llm.model_display_name = "GPT-4o"
        mock_llm.description = "desc"

        # Only llm query (custom mode, no prompt_template_id, rerank disabled)
        mock_session.execute = AsyncMock(
            side_effect=[_mock_result(mock_llm)]
        )

        with patch.object(service, "_get_active_record", new_callable=AsyncMock, return_value=mock_config):
            result = await service.get_active_config()

        assert result is not None
        assert "llm_config" in result
        assert "rerank_model" not in result

    @pytest.mark.asyncio
    async def test_success_with_prompt_template(self, service, mock_session):
        config = _make_qa_config_defaults(
            answer_llm_config={
                "llm_config_id": 1,
                "prompt_template_mode": "system",
                "prompt_template_id": 1,
                "llm_parameters": {"temperature": 1},
            }
        )

        mock_prompt = MagicMock()
        mock_prompt.id = 1
        mock_prompt.template_name = "RAG Default"
        mock_prompt.template_type = 1
        mock_prompt.system_prompt = "sys"
        mock_prompt.user_prompt_template = "{context}"
        mock_prompt.is_default = True
        mock_prompt.is_enabled = True

        mock_llm = MagicMock()
        mock_llm.id = 1
        mock_llm.provider = "openai"
        mock_llm.provider_display_name = "OpenAI"
        mock_llm.model_name = "gpt-4o"
        mock_llm.model_display_name = "GPT-4o"
        mock_llm.description = "desc"

        # prompt, llm queries
        mock_session.execute = AsyncMock(
            side_effect=[
                _mock_result(mock_prompt),
                _mock_result(mock_llm),
            ]
        )

        with patch.object(service, "_get_active_record", new_callable=AsyncMock, return_value=config):
            result = await service.get_active_config()

        assert result is not None
        assert "prompt_template" in result

    @pytest.mark.asyncio
    async def test_success_with_rerank(self, service, mock_session):
        """Custom mode + rerank enabled: queries llm then rerank."""
        config = _make_qa_config_defaults(
            retrieval_config={
                "retrieve_n": 100,
                "top_k": 30,
                "similarity_threshold": 0.5,
                "enable_rerank": True,
                "rerank_model_id": 1,
                "rerank_top_n": 20,
                "rerank_threshold": 0.6,
            }
        )

        mock_llm = MagicMock()
        mock_llm.id = 1
        mock_llm.provider = "openai"
        mock_llm.provider_display_name = "OpenAI"
        mock_llm.model_name = "gpt-4o"
        mock_llm.model_display_name = "GPT-4o"
        mock_llm.description = "desc"

        mock_rerank = MagicMock()
        mock_rerank.id = 1
        mock_rerank.provider = "dashscope"
        mock_rerank.provider_display_name = "Dashscope"
        mock_rerank.model_name = "rerank-v1"
        mock_rerank.model_display_name = "Rerank V1"
        mock_rerank.description = "desc"

        # custom mode: no prompt query; llm + rerank
        mock_session.execute = AsyncMock(
            side_effect=[
                _mock_result(mock_llm),
                _mock_result(mock_rerank),
            ]
        )

        with patch.object(service, "_get_active_record", new_callable=AsyncMock, return_value=config):
            result = await service.get_active_config()

        assert result is not None
        assert "rerank_model" in result

    @pytest.mark.asyncio
    async def test_exception(self, service):
        with patch.object(service, "_get_active_record", new_callable=AsyncMock, side_effect=Exception("err")):
            with pytest.raises(Exception, match="err"):
                await service.get_active_config()


# ---------------------------------------------------------------------------
# _validate_refs
# ---------------------------------------------------------------------------

class TestValidateRefs:
    @pytest.mark.asyncio
    async def test_prompt_template_mode_system_without_id_raises(self, service):
        from src.schemas.config.qa_config_sections import (
            AnswerLLMConfig,
            FastLLMConfig,
            MemoryConfig,
            RetrievalConfig,
        )
        answer_llm = AnswerLLMConfig(
            llm_config_id=1,
            prompt_template_mode="system",
            prompt_template_id=None,
        )
        fast_llm = FastLLMConfig(llm_config_id=2)
        retrieval = RetrievalConfig()
        memory = MemoryConfig()

        with pytest.raises(ValueError, match="必须选择提示词模板"):
            await service._validate_refs(answer_llm, _make_eval_llm(), fast_llm, retrieval, memory)

    @pytest.mark.asyncio
    async def test_prompt_template_not_found_raises(self, service, mock_session):
        from src.schemas.config.qa_config_sections import (
            AnswerLLMConfig,
            FastLLMConfig,
            MemoryConfig,
            RetrievalConfig,
        )
        answer_llm = AnswerLLMConfig(
            llm_config_id=1,
            prompt_template_mode="system",
            prompt_template_id=999,
        )
        fast_llm = FastLLMConfig(llm_config_id=2)
        retrieval = RetrievalConfig()
        memory = MemoryConfig()

        mock_session.execute = AsyncMock(return_value=_mock_result(None))

        with pytest.raises(ValueError, match="未找到或未启用应答 LLM 提示词模板"):
            await service._validate_refs(answer_llm, _make_eval_llm(), fast_llm, retrieval, memory)

    @pytest.mark.asyncio
    async def test_answer_llm_not_found_raises(self, service, mock_session):
        from src.schemas.config.qa_config_sections import (
            AnswerLLMConfig,
            FastLLMConfig,
            MemoryConfig,
            RetrievalConfig,
        )
        answer_llm = AnswerLLMConfig(
            llm_config_id=999,
            prompt_template_mode="custom",
        )
        fast_llm = FastLLMConfig(llm_config_id=2)
        retrieval = RetrievalConfig()
        memory = MemoryConfig()

        mock_session.execute = AsyncMock(return_value=_mock_result(None))

        with pytest.raises(ValueError, match="未找到或未启用应答 LLM"):
            await service._validate_refs(answer_llm, _make_eval_llm(), fast_llm, retrieval, memory)

    @pytest.mark.asyncio
    async def test_fast_llm_not_found_raises(self, service, mock_session):
        from src.schemas.config.qa_config_sections import (
            AnswerLLMConfig,
            FastLLMConfig,
            MemoryConfig,
            RetrievalConfig,
        )
        answer_llm = AnswerLLMConfig(
            llm_config_id=1,
            prompt_template_mode="custom",
        )
        fast_llm = FastLLMConfig(llm_config_id=999)
        retrieval = RetrievalConfig()
        memory = MemoryConfig()

        mock_session.execute = AsyncMock(
            side_effect=[_mock_result(_mock_llm()), _mock_result(_mock_llm()), _mock_result(None)]
        )

        with pytest.raises(ValueError, match="未找到或未启用快速 LLM"):
            await service._validate_refs(answer_llm, _make_eval_llm(), fast_llm, retrieval, memory)

    @pytest.mark.asyncio
    async def test_fast_llm_scene_prompt_missing_id_raises(self, service, mock_session):
        from src.schemas.config.qa_config_sections import (
            AnswerLLMConfig,
            FastLLMConfig,
            MemoryConfig,
            RetrievalConfig,
        )
        answer_llm = AnswerLLMConfig(llm_config_id=1, prompt_template_mode="custom")
        fast_llm = FastLLMConfig(
            llm_config_id=2,
            prompt_template_config=[
                {"category": 1, "enabled": True, "prompt_template_id": None, "prompt_template_mode": "system"},
            ],
        )
        retrieval = RetrievalConfig()
        memory = MemoryConfig()

        mock_session.execute = AsyncMock(
            side_effect=[
                _mock_result(_mock_llm()),  # answer llm
                _mock_result(_mock_llm()),  # eval llm
                _mock_result(_mock_llm()),  # fast llm
            ]
        )

        with pytest.raises(ValueError, match="快速 LLM 场景必须绑定提示词模板"):
            await service._validate_refs(answer_llm, _make_eval_llm(), fast_llm, retrieval, memory)

    @pytest.mark.asyncio
    async def test_rerank_not_found_raises(self, service, mock_session):
        from src.schemas.config.qa_config_sections import (
            AnswerLLMConfig,
            FastLLMConfig,
            MemoryConfig,
            RetrievalConfig,
        )
        answer_llm = AnswerLLMConfig(llm_config_id=1, prompt_template_mode="custom")
        fast_llm = FastLLMConfig(llm_config_id=2)
        retrieval = RetrievalConfig(enable_rerank=True, rerank_model_id=999)
        memory = MemoryConfig()

        mock_session.execute = AsyncMock(
            side_effect=[
                _mock_result(_mock_llm()),  # answer llm
                _mock_result(_mock_llm()),  # eval llm
                _mock_result(_mock_llm()),  # fast llm
                _mock_result(None),          # rerank not found
            ]
        )

        with pytest.raises(ValueError, match="未找到或未启用 Rerank"):
            await service._validate_refs(answer_llm, _make_eval_llm(), fast_llm, retrieval, memory)

    @pytest.mark.asyncio
    async def test_all_refs_pass(self, service, mock_session):
        from src.schemas.config.qa_config_sections import (
            AnswerLLMConfig,
            FastLLMConfig,
            MemoryConfig,
            RetrievalConfig,
        )
        answer_llm = AnswerLLMConfig(llm_config_id=1, prompt_template_mode="custom")
        fast_llm = FastLLMConfig(llm_config_id=2)
        retrieval = RetrievalConfig()
        memory = MemoryConfig()

        mock_session.execute = AsyncMock(side_effect=_validate_refs_mocks())

        await service._validate_refs(answer_llm, _make_eval_llm(), fast_llm, retrieval, memory)

    @pytest.mark.asyncio
    async def test_system_prompt_template_found(self, service, mock_session):
        from src.schemas.config.qa_config_sections import (
            AnswerLLMConfig,
            FastLLMConfig,
            MemoryConfig,
            RetrievalConfig,
        )
        answer_llm = AnswerLLMConfig(
            llm_config_id=1,
            prompt_template_mode="system",
            prompt_template_id=1,
        )
        fast_llm = FastLLMConfig(llm_config_id=2)
        retrieval = RetrievalConfig()
        memory = MemoryConfig()

        mock_session.execute = AsyncMock(
            side_effect=[
                _mock_result(MagicMock()),  # answer prompt template
                _mock_result(_mock_llm()),  # answer llm
                _mock_result(_mock_llm()),  # eval llm
                _mock_result(_mock_llm()),  # fast llm
            ]
        )

        await service._validate_refs(answer_llm, _make_eval_llm(), fast_llm, retrieval, memory)


# ---------------------------------------------------------------------------
# update_config
# ---------------------------------------------------------------------------

class TestUpdateConfig:
    @pytest.mark.asyncio
    async def test_update_existing_config(self, service, mock_session):
        mock_config = _make_qa_config_defaults()

        mock_session.execute = AsyncMock(side_effect=_validate_refs_mocks())

        config_data = {"name": "Updated Config"}

        with patch.object(service, "_get_active_record", new_callable=AsyncMock, return_value=mock_config):
            with patch.object(service, "get_active_config", new_callable=AsyncMock, return_value={"id": 1}):
                result = await service.update_config(config_data)

        assert result is not None
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_new_config(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=_validate_refs_mocks())

        config_data = {
            "answer_llm_config": {
                "llm_config_id": 1,
                "prompt_template_mode": "custom",
                "llm_parameters": {"temperature": 1},
            },
            "fast_llm_config": {
                "llm_config_id": 2,
                "llm_parameters": {"temperature": 0.2},
            },
            "retrieval_config": {
                "retrieve_n": 100,
                "top_k": 30,
                "similarity_threshold": 0.5,
                "enable_rerank": False,
                "rerank_top_n": 20,
                "rerank_threshold": 0.6,
            },
            "memory_config": {
                "enabled": True,
                "recent_turns": 6,
            },
        }

        with patch.object(service, "_get_active_record", new_callable=AsyncMock, return_value=None):
            with patch.object(service, "get_active_config", new_callable=AsyncMock, return_value={"id": 1}):
                result = await service.update_config(config_data)

        assert result is not None
        mock_session.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_config_validate_error(self, service):
        config_data = {"name": "Bad"}

        with patch.object(service, "_get_active_record", new_callable=AsyncMock, return_value=None):
            with pytest.raises(ValueError):
                await service.update_config(config_data)

    @pytest.mark.asyncio
    async def test_update_config_exception(self, service, mock_session):
        mock_config = _make_qa_config_defaults()
        mock_session.execute = AsyncMock(side_effect=_validate_refs_mocks())
        mock_session.commit = AsyncMock(side_effect=Exception("commit fail"))

        with patch.object(service, "_get_active_record", new_callable=AsyncMock, return_value=mock_config):
            with patch.object(service, "get_active_config", new_callable=AsyncMock, return_value={"id": 1}):
                with pytest.raises(Exception, match="commit fail"):
                    await service.update_config({"name": "test"})
                mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# delete_config
# ---------------------------------------------------------------------------

class TestDeleteConfig:
    @pytest.mark.asyncio
    async def test_delete_success(self, service, mock_session):
        mock_config = _make_qa_config_defaults()
        mock_session.execute = AsyncMock(return_value=_mock_result(mock_config))

        with patch.object(service, "soft_delete", new_callable=AsyncMock):
            result = await service.delete_config(1)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_delete_not_found(self, service, mock_session):
        mock_session.execute = AsyncMock(return_value=_mock_result(None))

        result = await service.delete_config(999)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_delete_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.delete_config(1)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# restore_config
# ---------------------------------------------------------------------------

class TestRestoreConfig:
    @pytest.mark.asyncio
    async def test_restore_success(self, service, mock_session):
        mock_config = _make_qa_config_defaults()
        mock_config.deleted_flag = True
        mock_session.execute = AsyncMock(return_value=_mock_result(mock_config))

        with patch.object(service, "restore", new_callable=AsyncMock):
            with patch.object(service, "get_active_config", new_callable=AsyncMock, return_value={"id": 1}):
                result = await service.restore_config(1)

        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_restore_not_found(self, service, mock_session):
        mock_session.execute = AsyncMock(return_value=_mock_result(None))

        result = await service.restore_config(999)

        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_restore_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("err"))

        with pytest.raises(Exception, match="err"):
            await service.restore_config(1)
        mock_session.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# reset_config
# ---------------------------------------------------------------------------

class TestResetConfig:
    @pytest.mark.asyncio
    async def test_reset_missing_default_prompt(self, service, mock_session):
        mock_session.execute = AsyncMock(return_value=_mock_result(None))

        with pytest.raises(ValueError):
            await service.reset_config()

    @pytest.mark.asyncio
    async def test_reset_missing_default_llm(self, service, mock_session):
        mock_prompt = MagicMock()

        mock_session.execute = AsyncMock(
            side_effect=[
                _mock_result(mock_prompt),
                _mock_result(None),
            ]
        )

        with pytest.raises(ValueError):
            await service.reset_config()

    @pytest.mark.asyncio
    async def test_reset_missing_qwen_flash(self, service, mock_session):
        mock_prompt = MagicMock()
        mock_llm = MagicMock()

        mock_session.execute = AsyncMock(
            side_effect=[
                _mock_result(mock_prompt),
                _mock_result(mock_llm),
                _mock_result(None),
                _mock_result(None),
            ]
        )

        with pytest.raises(ValueError, match="qwen-flash"):
            await service.reset_config()

    @pytest.mark.asyncio
    async def test_reset_exception(self, service, mock_session):
        mock_session.execute = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await service.reset_config()
        mock_session.rollback.assert_called_once()

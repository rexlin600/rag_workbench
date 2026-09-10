import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from rag_workbench.rag.models.qa_config_defaults import QAConfigDefaults
from rag_workbench.rag.services.configuration.qa_config_defaults_service import QAConfigDefaultsService
from rag_workbench.rag.services.configuration.qa_config_defaults_service import QAConfigDefaultsService as _Svc


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _make_qa_config(cfg_id=1, active=True, deleted=False):
    cfg = MagicMock(spec=QAConfigDefaults)
    cfg.id = cfg_id
    cfg.name = "默认配置"
    cfg.description = None
    cfg.is_active = active
    cfg.deleted_flag = deleted
    cfg.created_at = datetime(2024, 1, 1)
    cfg.updated_at = datetime(2024, 1, 1)
    cfg.answer_llm_config = {"llm_config_id": 1, "prompt_template_mode": "system"}
    cfg.retrieval_config = {
        "retrieve_n": 100, "top_k": 10, "similarity_threshold": 0.0,
        "enable_rerank": False, "rerank_model_id": None, "rerank_top_n": 5,
        "rerank_threshold": 0.0, "enable_hybrid_search": False,
        "hybrid_fallback_strategy": "dense_only", "query_expansion_enabled": False,
        "rewrite_scene": None,
    }
    cfg.memory_config = {
        "enabled": True, "related_top_n": 3, "scan_limit_turns": 3,
        "denoise_enabled": True, "dedup_threshold": 0.9, "relevance_min_score": 0.5,
        "coreference_detection_enabled": True, "rewrite_context_min_score": 0.3,
        "session_history_scan_enabled": False, "session_history_max_messages": 2000,
        "summary_scene": None,
    }
    cfg.intent_llm_config = {}
    cfg.fast_llm_config = {}
    cfg.rewrite_scene = {
        "enabled": True,
        "llm_config_id": 4,
        "llm_parameters": {},
        "prompt_template_id": None,
    }
    cfg.knowledge_base = {
        "provider": "Milvus",
        "vector_db_name": "default",
        "collection_name": "demo",
        "embedding_config_id": 1,
        "dimension": 1024,
    }
    return cfg


def _mock_single(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    return r


class TestQAConfigDefaultsService:
    async def test_get_active_config_returns_data(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_svc_cls, patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_runtime = MagicMock()
            mock_llm_runtime.id = 1
            mock_llm_runtime.provider = "openai"
            mock_llm_runtime.model_name = "gpt-4"
            mock_llm_runtime.model_display_name = "GPT-4"
            mock_llm_inst.get_by_id = AsyncMock(return_value=mock_llm_runtime)
            mock_llm_svc_cls.return_value = mock_llm_inst

            result = await service.get_active_config()

        assert result is not None
        assert result["id"] == 1

    async def test_get_active_config_returns_none_when_no_active(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.get_active_config()
        assert result is None

    async def test_update_config_creates_new_when_no_existing(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        config_data = {
            "answer_llm_config": {"llm_config_id": 1, "prompt_template_mode": "system"},
            "retrieval_config": {
                "retrieve_n": 100, "top_k": 10, "similarity_threshold": 0.0,
                "enable_rerank": False, "rerank_top_n": 5, "rerank_threshold": 0.0,
                "enable_hybrid_search": False, "hybrid_fallback_strategy": "dense_only",
                "query_expansion_enabled": False, "query_expansion_count": 2,
            },
            "memory_config": {
                "enabled": True, "related_top_n": 3, "scan_limit_turns": 3,
            },
            "rewrite_scene": {"enabled": True, "llm_config_id": 4, "llm_parameters": {}},
            "knowledge_base": {
                "provider": "Milvus",
                "vector_db_name": "default",
                "collection_name": "demo",
                "embedding_config_id": 1,
                "dimension": 1024,
            },
        }

        with patch.object(service, '_validate_refs', new=AsyncMock()), \
             patch.object(service, '_normalize_knowledge_base', new=AsyncMock(return_value=config_data["knowledge_base"])), \
             patch.object(service, 'get_active_config', new=AsyncMock(return_value={"id": 1})):
            await service.update_config(config_data)
        mock_session.add.assert_called_once()

    async def test_update_config_missing_sections_raises(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        with pytest.raises(ValueError, match="首次创建"):
            await service.update_config({"answer_llm_config": {}})

    async def test_update_config_rejects_disabled_rewrite_scene(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        with patch.object(service, '_validate_refs', new=AsyncMock()):
            with pytest.raises(ValueError, match="规划检索"):
                await service.update_config({
                    "rewrite_scene": {"enabled": False, "llm_config_id": 4},
                })

    async def test_update_config_rejects_rewrite_scene_without_llm(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        with patch.object(service, '_validate_refs', new=AsyncMock()):
            with pytest.raises(ValueError, match="规划检索"):
                await service.update_config({
                    "rewrite_scene": {"enabled": True, "llm_config_id": None},
                })

    async def test_update_config_rejects_null_knowledge_base(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        with patch.object(service, '_validate_refs', new=AsyncMock()), \
             patch.object(service, '_normalize_knowledge_base', new=AsyncMock(return_value=None)):
            with pytest.raises(ValueError, match="必须绑定默认知识库"):
                await service.update_config({"knowledge_base": None})

    async def test_delete_config_success(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        with patch.object(service, 'soft_delete', new=AsyncMock(return_value=True)):
            result = await service.delete_config(1)
        assert result["success"] is True

    async def test_delete_config_not_found(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.delete_config(999)
        assert result["success"] is False

    async def test_restore_config_success(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config(deleted=True)
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        with patch.object(service, 'restore', new=AsyncMock(return_value=True)), \
             patch.object(service, 'get_active_config', new=AsyncMock(return_value={"id": 1})):
            result = await service.restore_config(1)
        assert result["success"] is True

    async def test_restore_config_not_found(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        mock_session.execute = AsyncMock(return_value=_mock_single(None))

        result = await service.restore_config(999)
        assert result["success"] is False


class TestMemoryConfigStmMigration:
    def test_migrates_inject_enabled_and_related_top_n(self):
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import MemoryConfig

        cfg = MemoryConfig.model_validate({"inject_enabled": True, "related_top_n": 4})
        assert cfg.stm_enabled is True
        assert cfg.stm_tail_turns == 4
        assert cfg.memory_token_budget == 2000

    def test_long_term_flush_defaults(self):
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import MemoryConfig

        cfg = MemoryConfig.model_validate({"long_term": {"enabled": True}})
        assert cfg.long_term is not None
        assert cfg.long_term.enabled is True
        assert cfg.long_term.flush_every_n_turns == 5


class TestSanitizeMethods:
    def test_sanitize_memory_config_removes_summary_fields(self):
        raw = {"enabled": True, "summary_enabled": True, "summary_max_tokens": 500, "summary_update": True, "other": "val"}
        result = _Svc._sanitize_memory_config(raw)
        assert "summary_enabled" not in result
        assert "summary_max_tokens" not in result
        assert "summary_update" not in result
        assert result["enabled"] is True
        assert result["other"] == "val"

    def test_sanitize_memory_config_empty_returns_empty(self):
        assert _Svc._sanitize_memory_config({}) == {}
        assert _Svc._sanitize_memory_config(None) == {}

    def test_sanitize_fast_llm_config_removes_summary_fields(self):
        raw = {"llm_config_id": 1, "summary_max_tokens": 100, "summary_update": False}
        result = _Svc._sanitize_fast_llm_config(raw)
        assert "summary_max_tokens" not in result
        assert "summary_update" not in result
        assert result["llm_config_id"] == 1

    def test_sanitize_fast_llm_config_empty_returns_empty(self):
        assert _Svc._sanitize_fast_llm_config({}) == {}
        assert _Svc._sanitize_fast_llm_config(None) == {}

    def test_sanitize_scene_config_none_returns_none(self):
        assert _Svc._sanitize_scene_config(None) is None
        assert _Svc._sanitize_scene_config({}) is None

    def test_sanitize_scene_config_enabled_without_llm_id_disables(self):
        raw = {"enabled": True, "llm_config_id": None}
        result = _Svc._sanitize_scene_config(raw)
        assert result["enabled"] is False

    def test_sanitize_scene_config_enabled_with_llm_id_preserved(self):
        raw = {"enabled": True, "llm_config_id": 5}
        result = _Svc._sanitize_scene_config(raw)
        assert result["enabled"] is True

    def test_merge_section_patch_none_returns_base_copy(self):
        base = {"a": 1, "b": 2}
        result = _Svc._merge_section(base, None)
        assert result == {"a": 1, "b": 2}

    def test_merge_section_patch_overrides_base(self):
        base = {"a": 1, "b": 2}
        patch_data = {"b": 99, "c": 3}
        result = _Svc._merge_section(base, patch_data)
        assert result == {"a": 1, "b": 99, "c": 3}


class TestParseSections:
    def test_parse_sections_rerank_enabled_no_model_disables_rerank(self, mock_session):
        service = _Svc(mock_session)
        answer_llm, intent_llm, retrieval, memory = service._parse_sections(
            answer_llm_config={"llm_config_id": 1},
            retrieval_config={
                "retrieve_n": 10, "top_k": 5, "similarity_threshold": 0.0,
                "enable_rerank": True, "rerank_model_id": None, "rerank_top_n": 5,
                "rerank_threshold": 0.0, "enable_hybrid_search": False,
                "hybrid_fallback_strategy": "dense_only", "query_expansion_enabled": False,
                "rewrite_scene": None,
            },
            memory_config={"enabled": True, "related_top_n": 3, "scan_limit_turns": 3},
        )
        assert retrieval.enable_rerank is False

    def test_parse_sections_with_fast_llm_migration(self, mock_session):
        service = _Svc(mock_session)
        answer_llm, intent_llm, retrieval, memory = service._parse_sections(
            answer_llm_config={"llm_config_id": 1},
            retrieval_config={
                "retrieve_n": 10, "top_k": 5, "similarity_threshold": 0.0,
                "enable_rerank": False, "rerank_model_id": None, "rerank_top_n": 5,
                "rerank_threshold": 0.0, "enable_hybrid_search": False,
                "hybrid_fallback_strategy": "dense_only", "query_expansion_enabled": False,
                "rewrite_scene": None,
            },
            memory_config={"enabled": True, "related_top_n": 3, "scan_limit_turns": 3},
            fast_llm_config=None,
        )
        assert answer_llm.llm_config_id == 1


class TestValidateRefs:
    async def test_validate_refs_no_llm_config_id_raises(self, mock_session):
        service = _Svc(mock_session)
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, IntentLLMConfig, RetrievalConfig, MemoryConfig
        answer_llm = AnswerLLMConfig(llm_config_id=None)
        intent_llm = IntentLLMConfig()
        retrieval = RetrievalConfig()
        memory = MemoryConfig()
        with pytest.raises(ValueError, match="必须选择 LLM 配置"):
            await service._validate_refs(answer_llm, intent_llm, retrieval, memory)

    async def test_validate_refs_disabled_llm_raises(self, mock_session):
        service = _Svc(mock_session)
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, IntentLLMConfig, RetrievalConfig, MemoryConfig

        mock_llm = MagicMock()
        mock_llm.is_enabled = False
        mock_llm.deleted_flag = False

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls:
            mock_inst = AsyncMock()
            mock_inst.get_orm_by_id = AsyncMock(return_value=mock_llm)
            mock_llm_cls.return_value = mock_inst

            answer_llm = AnswerLLMConfig(llm_config_id=1)
            intent_llm = IntentLLMConfig()
            retrieval = RetrievalConfig()
            memory = MemoryConfig()
            with pytest.raises(ValueError, match="未找到或未启用"):
                await service._validate_refs(answer_llm, intent_llm, retrieval, memory)

    async def test_validate_refs_system_mode_no_template_raises(self, mock_session):
        service = _Svc(mock_session)
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, IntentLLMConfig, RetrievalConfig, MemoryConfig

        mock_llm = MagicMock()
        mock_llm.is_enabled = True
        mock_llm.deleted_flag = False

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls:
            mock_inst = AsyncMock()
            mock_inst.get_orm_by_id = AsyncMock(return_value=mock_llm)
            mock_llm_cls.return_value = mock_inst

            answer_llm = AnswerLLMConfig(
                llm_config_id=1,
                prompt_template_mode="system",
                prompt_template_id=None,
            )
            intent_llm = IntentLLMConfig()
            retrieval = RetrievalConfig()
            memory = MemoryConfig()
            with pytest.raises(ValueError, match="必须选择提示词模板"):
                await service._validate_refs(answer_llm, intent_llm, retrieval, memory)

    async def test_validate_refs_system_mode_template_not_found_raises(self, mock_session):
        service = _Svc(mock_session)
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, IntentLLMConfig, RetrievalConfig, MemoryConfig

        mock_llm = MagicMock()
        mock_llm.is_enabled = True
        mock_llm.deleted_flag = False

        mock_template_result = MagicMock()
        mock_template_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_template_result)

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls:
            mock_inst = AsyncMock()
            mock_inst.get_orm_by_id = AsyncMock(return_value=mock_llm)
            mock_llm_cls.return_value = mock_inst

            answer_llm = AnswerLLMConfig(
                llm_config_id=1,
                prompt_template_mode="system",
                prompt_template_id=5,
            )
            intent_llm = IntentLLMConfig()
            retrieval = RetrievalConfig()
            memory = MemoryConfig()
            with pytest.raises(ValueError, match="未找到或未启用"):
                await service._validate_refs(answer_llm, intent_llm, retrieval, memory)

    async def test_validate_refs_rerank_enabled_disabled_raises(self, mock_session):
        service = _Svc(mock_session)
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, IntentLLMConfig, RetrievalConfig, MemoryConfig

        mock_llm = MagicMock()
        mock_llm.is_enabled = True
        mock_llm.deleted_flag = False

        mock_rerank = MagicMock()
        mock_rerank.is_enabled = False
        mock_rerank.deleted_flag = False

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.RerankConfigService"
        ) as mock_rerank_cls:
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_orm_by_id = AsyncMock(return_value=mock_llm)
            mock_llm_cls.return_value = mock_llm_inst

            mock_rerank_inst = AsyncMock()
            mock_rerank_inst.get_by_id = AsyncMock(return_value=mock_rerank)
            mock_rerank_cls.return_value = mock_rerank_inst

            answer_llm = AnswerLLMConfig(llm_config_id=1, prompt_template_mode="default")
            intent_llm = IntentLLMConfig()
            retrieval = RetrievalConfig(enable_rerank=True, rerank_model_id=2)
            memory = MemoryConfig()
            with pytest.raises(ValueError, match="未找到或未启用 Rerank 配置"):
                await service._validate_refs(answer_llm, intent_llm, retrieval, memory)

    async def test_validate_refs_scene_enabled_validates_llm(self, mock_session):
        service = _Svc(mock_session)
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, IntentLLMConfig, RetrievalConfig, MemoryConfig

        mock_llm = MagicMock()
        mock_llm.is_enabled = True
        mock_llm.deleted_flag = False

        mock_scene_llm = MagicMock()
        mock_scene_llm.is_enabled = False
        mock_scene_llm.deleted_flag = False

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls:
            mock_inst = AsyncMock()
            mock_inst.get_orm_by_id = AsyncMock(side_effect=[mock_llm, mock_scene_llm])
            mock_llm_cls.return_value = mock_inst

            answer_llm = AnswerLLMConfig(llm_config_id=1, prompt_template_mode="default")
            intent_llm = IntentLLMConfig()
            retrieval = RetrievalConfig()
            memory = MemoryConfig()
            memory_scene = MagicMock()
            memory_scene.enabled = True
            memory_scene.llm_config_id = 3
            memory_scene.prompt_template_id = None
            memory.summary_scene = memory_scene

            with pytest.raises(ValueError, match="未找到或未启用"):
                await service._validate_refs(answer_llm, intent_llm, retrieval, memory)

    async def test_validate_refs_disabled_non_default_preset_allowed(self, mock_session):
        """非默认 Preset 引用已禁用模型时，不应阻断整份配置保存。"""
        service = _Svc(mock_session)
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
            AnswerLLMConfig,
            AnswerLLMPreset,
            IntentLLMConfig,
            RetrievalConfig,
            MemoryConfig,
        )

        enabled = MagicMock(is_enabled=True, deleted_flag=False)
        disabled = MagicMock(is_enabled=False, deleted_flag=False)

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls:
            mock_inst = AsyncMock()
            mock_inst.get_orm_by_id = AsyncMock(side_effect=[enabled, disabled])
            mock_llm_cls.return_value = mock_inst

            answer_llm = AnswerLLMConfig(presets=[
                AnswerLLMPreset(id="p-default", llm_config_id=15, is_default=True),
                AnswerLLMPreset(id="p-disabled", llm_config_id=23, is_default=False),
            ])
            intent_llm = IntentLLMConfig()
            retrieval = RetrievalConfig()
            memory = MemoryConfig()
            await service._validate_refs(answer_llm, intent_llm, retrieval, memory)

    async def test_validate_refs_disabled_default_preset_raises(self, mock_session):
        service = _Svc(mock_session)
        from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
            AnswerLLMConfig,
            AnswerLLMPreset,
            IntentLLMConfig,
            RetrievalConfig,
            MemoryConfig,
        )

        disabled = MagicMock(is_enabled=False, deleted_flag=False)

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls:
            mock_inst = AsyncMock()
            mock_inst.get_orm_by_id = AsyncMock(return_value=disabled)
            mock_llm_cls.return_value = mock_inst

            answer_llm = AnswerLLMConfig(presets=[
                AnswerLLMPreset(id="p-default", llm_config_id=23, is_default=True),
            ])
            intent_llm = IntentLLMConfig()
            retrieval = RetrievalConfig()
            memory = MemoryConfig()
            with pytest.raises(ValueError, match="未找到或未启用"):
                await service._validate_refs(answer_llm, intent_llm, retrieval, memory)


class TestGetActiveConfigPresetEnabledFlag:
    async def test_get_active_config_marks_preset_llm_enabled(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        qa_cfg.answer_llm_config = {
            "prompt_template_mode": "system",
            "presets": [
                {"id": "p-on", "llm_config_id": 1, "is_default": True},
                {"id": "p-off", "llm_config_id": 2, "is_default": False},
                {"id": "p-missing", "llm_config_id": 99, "is_default": False},
            ],
        }
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        enabled = MagicMock(
            is_enabled=True,
            deleted_flag=False,
            model_display_name="On",
            model_name="on",
            provider_display_name="P",
            provider="p",
            supports_reasoning=False,
            sort_order=0,
        )
        disabled = MagicMock(
            is_enabled=False,
            deleted_flag=False,
            model_display_name="Off",
            model_name="off",
            provider_display_name="P",
            provider="p",
            supports_reasoning=False,
            sort_order=1,
        )

        async def orm_by_id(config_id):
            return {1: enabled, 2: disabled}.get(config_id)

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_orm_by_id = AsyncMock(side_effect=orm_by_id)
            mock_llm_cls.return_value = mock_llm_inst

            result = await service.get_active_config()

        presets = result["answer_llm_config"]["presets"]
        by_id = {p["id"]: p for p in presets}
        assert set(by_id) == {"p-on", "p-off", "p-missing"}
        assert by_id["p-on"]["llm_is_enabled"] is True
        assert by_id["p-off"]["llm_is_enabled"] is False
        assert by_id["p-missing"]["llm_is_enabled"] is False


class TestGetActiveConfigWithRelatedObjects:
    async def test_get_active_config_with_llm_not_found_uses_none(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(side_effect=ValueError("not found"))
            mock_llm_cls.return_value = mock_llm_inst

            result = await service.get_active_config()

        assert result is not None
        assert result.get("llm_config") is None

    async def test_get_active_config_with_rerank_enabled(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        qa_cfg.retrieval_config = {
            "retrieve_n": 100, "top_k": 10, "similarity_threshold": 0.0,
            "enable_rerank": True, "rerank_model_id": 2, "rerank_top_n": 5,
            "rerank_threshold": 0.0, "enable_hybrid_search": False,
            "hybrid_fallback_strategy": "dense_only", "query_expansion_enabled": False,
            "rewrite_scene": None,
        }
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        mock_rerank_runtime = MagicMock()
        mock_rerank_runtime.id = 2
        mock_rerank_runtime.provider = "cohere"
        mock_rerank_runtime.model_name = "rerank-v3"
        mock_rerank_runtime.model_display_name = "Rerank v3"

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.RerankConfigService"
        ) as mock_rerank_cls:
            mock_llm_inst = AsyncMock()
            mock_llm_runtime = MagicMock()
            mock_llm_runtime.id = 1
            mock_llm_runtime.provider = "openai"
            mock_llm_runtime.model_name = "gpt-4"
            mock_llm_runtime.model_display_name = "GPT-4"
            mock_llm_inst.get_by_id = AsyncMock(return_value=mock_llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            mock_rerank_inst = AsyncMock()
            mock_rerank_inst.get_by_id = AsyncMock(return_value=mock_rerank_runtime)
            mock_rerank_cls.return_value = mock_rerank_inst

            result = await service.get_active_config()

        assert result is not None
        assert result.get("rerank_model") is not None

    async def test_update_config_existing_updates_fields(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        config_data = {
            "name": "新名称",
            "answer_llm_config": {"llm_config_id": 1, "prompt_template_mode": "system"},
        }

        with patch.object(service, '_validate_refs', new=AsyncMock()), \
             patch.object(service, 'get_active_config', new=AsyncMock(return_value={"id": 1})):
            await service.update_config(config_data)

        assert qa_cfg.name == "新名称"

    async def test_update_config_updates_description_and_is_active(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))

        config_data = {
            "description": "新描述",
            "is_active": False,
            "answer_llm_config": {"llm_config_id": 1, "prompt_template_mode": "system"},
        }

        with patch.object(service, '_validate_refs', new=AsyncMock()), \
             patch.object(service, 'get_active_config', new=AsyncMock(return_value={"id": 1})):
            await service.update_config(config_data)

        assert qa_cfg.description == "新描述"
        assert qa_cfg.is_active is False

    async def test_update_config_db_error_raises_and_rollbacks(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        mock_session.execute = AsyncMock(return_value=_mock_single(qa_cfg))
        mock_session.commit = AsyncMock(side_effect=RuntimeError("commit failed"))

        config_data = {
            "answer_llm_config": {"llm_config_id": 1, "prompt_template_mode": "system"},
        }

        with patch.object(service, '_validate_refs', new=AsyncMock()):
            with pytest.raises(RuntimeError, match="commit failed"):
                await service.update_config(config_data)
        mock_session.rollback.assert_awaited()

    async def test_delete_config_db_error_raises(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError, match="db error"):
            await service.delete_config(1)
        mock_session.rollback.assert_awaited()

    async def test_restore_config_db_error_raises(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError, match="db error"):
            await service.restore_config(1)
        mock_session.rollback.assert_awaited()

    async def test_get_active_config_with_prompt_template(self, mock_session):
        service = QAConfigDefaultsService(mock_session)
        qa_cfg = _make_qa_config()
        qa_cfg.answer_llm_config = {
            "llm_config_id": 1,
            "prompt_template_mode": "system",
            "prompt_template_id": 10,
        }

        mock_template = MagicMock()
        mock_template.id = 10
        mock_template.template_name = "测试模板"
        mock_template.template_type = 1
        mock_template.system_prompt = "系统提示词"
        mock_template.user_prompt_template = "{question} {context}"
        mock_template.is_enabled = True

        exec_results = iter([
            _mock_single(qa_cfg),
            _mock_single(mock_template),
        ])
        mock_session.execute = AsyncMock(side_effect=lambda *a, **k: next(exec_results))

        with patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.qa_config_defaults_service.RerankConfigService"
        ):
            mock_llm_inst = AsyncMock()
            mock_llm_runtime = MagicMock()
            mock_llm_runtime.id = 1
            mock_llm_runtime.provider = "openai"
            mock_llm_runtime.model_name = "gpt-4"
            mock_llm_runtime.model_display_name = "GPT-4"
            mock_llm_inst.get_by_id = AsyncMock(return_value=mock_llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            result = await service.get_active_config()

        assert result is not None
        assert result.get("prompt_template") is not None

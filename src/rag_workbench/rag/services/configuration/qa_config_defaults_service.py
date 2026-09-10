"""
知识问答默认配置服务层
提供知识问答默认配置的业务逻辑处理（仅 JSONB 分区）
"""

from typing import Any, Dict, Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

import logging
from rag_workbench.rag.models.qa_config_defaults import QAConfigDefaults
from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    IntentLLMConfig,
    MemoryConfig,
    RetrievalConfig,
)
from rag_workbench.schemas.configuration.dto._migrate import migrate_fast_llm_to_scenes
from rag_workbench.services.base_service import BaseService
from rag_workbench.rag.services.configuration.llm_config_service import LLMConfigService
from rag_workbench.rag.services.configuration.rerank_config_service import RerankConfigService
from rag_workbench.rag.models.prompt_template import PromptTemplate

logger = logging.getLogger(__name__)


class QAConfigDefaultsService(BaseService):
    """知识问答默认配置服务类"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def _get_active_record(self) -> Optional[QAConfigDefaults]:
        stmt = select(QAConfigDefaults)
        stmt = self.filter_not_deleted(stmt, QAConfigDefaults)
        stmt = stmt.where(QAConfigDefaults.is_active).order_by(
            QAConfigDefaults.updated_at.desc()
        ).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    def _sanitize_memory_config(raw: Dict[str, Any]) -> Dict[str, Any]:
        if not raw:
            return {}
        sanitized = dict(raw)
        sanitized.pop("summary_enabled", None)
        sanitized.pop("summary_max_tokens", None)
        sanitized.pop("summary_update", None)
        return sanitized

    @staticmethod
    def _sanitize_fast_llm_config(raw: Dict[str, Any]) -> Dict[str, Any]:
        if not raw:
            return {}
        sanitized = dict(raw)
        sanitized.pop("summary_max_tokens", None)
        sanitized.pop("summary_update", None)
        return sanitized

    @staticmethod
    def _sanitize_scene_config(raw: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not raw:
            return None
        sanitized = dict(raw)
        if sanitized.get("enabled") and not sanitized.get("llm_config_id"):
            logger.warning(
                "场景配置已启用但缺少 llm_config_id，自动降级为禁用 scene=%s",
                sanitized,
            )
            sanitized["enabled"] = False
        return sanitized

    @staticmethod
    def _merge_section(base: Dict[str, Any], patch: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if patch is None:
            return dict(base or {})
        return {**(base or {}), **patch}

    def _parse_sections(
        self,
        answer_llm_config: Dict[str, Any],
        retrieval_config: Dict[str, Any],
        memory_config: Dict[str, Any],
        fast_llm_config: Optional[Dict[str, Any]] = None,
    ):
        answer_llm = AnswerLLMConfig.model_validate(answer_llm_config or {})
        fast = fast_llm_config or {}
        intent_llm = IntentLLMConfig.model_validate(fast.get("intent") or {})

        # 旧格式迁移
        memory_dict = dict(memory_config or {})
        retrieval_dict = dict(retrieval_config or {})
        memory_dict, retrieval_dict = migrate_fast_llm_to_scenes(
            memory_dict, retrieval_dict, fast_llm_config
        )
        memory_dict["summary_scene"] = self._sanitize_scene_config(
            memory_dict.get("summary_scene")
        )
        retrieval_dict["rewrite_scene"] = self._sanitize_scene_config(
            retrieval_dict.get("rewrite_scene")
        )
        if retrieval_dict.get("enable_rerank") and not retrieval_dict.get("rerank_model_id"):
            logger.warning(
                "Rerank 已启用但缺少 rerank_model_id，自动降级为禁用 retrieval=%s",
                retrieval_dict,
            )
            retrieval_dict["enable_rerank"] = False

        retrieval = RetrievalConfig.model_validate(retrieval_dict)
        memory = MemoryConfig.model_validate(memory_dict)
        return answer_llm, intent_llm, retrieval, memory

    async def _validate_refs(
        self,
        answer_llm: AnswerLLMConfig,
        intent_llm: IntentLLMConfig,
        retrieval: RetrievalConfig,
        memory: MemoryConfig,
    ) -> None:
        llm_svc = LLMConfigService(self.session)
        rerank_svc = RerankConfigService(self.session)

        async def _validate_llm(config_id: int, label: str, *, require_enabled: bool = True):
            # 配置保存用 ORM 查询，避免走运行时 get_by_id：后者对已禁用模型直接抛
            # 「LLM config id=N 未启用」，会把无关分区（如意图识别）的保存一并拦住。
            orm = await llm_svc.get_orm_by_id(config_id)
            if not orm or orm.deleted_flag:
                raise ValueError(f"未找到或未启用{label}配置")
            if require_enabled and not orm.is_enabled:
                raise ValueError(f"未找到或未启用{label}配置")
            return orm

        async def _validate_prompt(template_id: int, label: str) -> None:
            stmt = select(PromptTemplate).where(
                PromptTemplate.id == template_id,
                PromptTemplate.is_enabled,
                PromptTemplate.deleted_flag.is_(False),
            )
            result = await self.session.execute(stmt)
            if not result.scalar_one_or_none():
                raise ValueError(f"未找到或未启用{label}")

        async def _validate_answer_like_config(cfg: AnswerLLMConfig, label: str, require_llm: bool = True) -> None:
            # 多 preset 模式：默认 Preset 必须可用；非默认允许暂挂已禁用模型，
            # 避免用户只改意图识别等其它分区时被无关 Preset 整单拦截。
            if cfg.presets:
                enabled_presets = 0
                for preset in cfg.presets:
                    if not preset.llm_config_id:
                        raise ValueError(f"{label}Preset 必须选择 LLM 配置")
                    orm = await _validate_llm(
                        preset.llm_config_id,
                        f"{label}Preset",
                        require_enabled=bool(preset.is_default),
                    )
                    if orm.is_enabled:
                        enabled_presets += 1
                    tpl_id = getattr(preset, "prompt_template_id", None)
                    if tpl_id:
                        await _validate_prompt(tpl_id, f"{label}Preset 提示词模板")
                if enabled_presets == 0:
                    raise ValueError(f"{label}至少需要一个已启用模型的 Preset")
                return
            # 单 LLM 兼容模式
            if not cfg.llm_config_id:
                if require_llm:
                    raise ValueError(f"{label}必须选择 LLM 配置")
                return
            await _validate_llm(cfg.llm_config_id, label)
            if cfg.prompt_template_mode == "system":
                if not cfg.prompt_template_id:
                    raise ValueError(f"{label}必须选择提示词模板")
                await _validate_prompt(cfg.prompt_template_id, label)

        async def _validate_scene(scene, label: str) -> None:
            if not scene or not scene.enabled:
                return
            await _validate_llm(scene.llm_config_id, label)
            if scene.prompt_template_id:
                await _validate_prompt(scene.prompt_template_id, label)

        await _validate_answer_like_config(answer_llm, "应答 LLM ", require_llm=True)
        if intent_llm.llm_config_id:
            await _validate_llm(intent_llm.llm_config_id, "意图识别 LLM ")
            if intent_llm.prompt_template_id:
                await _validate_prompt(intent_llm.prompt_template_id, "意图识别提示词模板")
        await _validate_scene(memory.summary_scene, "摘要场景 ")
        await _validate_scene(retrieval.rewrite_scene, "规划检索场景 ")

        if retrieval.enable_rerank and retrieval.rerank_model_id:
            config = await rerank_svc.get_by_id(retrieval.rerank_model_id)
            if not config.is_enabled or config.deleted_flag:
                raise ValueError("未找到或未启用 Rerank 配置")

    @staticmethod
    def _scene_as_dict(scene: Any) -> Optional[Dict[str, Any]]:
        if not scene:
            return None
        if isinstance(scene, dict):
            return scene
        if hasattr(scene, "model_dump"):
            return scene.model_dump()
        return dict(scene)

    @classmethod
    def _resolve_rewrite_scene(
        cls,
        config: Optional[QAConfigDefaults],
        config_data: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        if "rewrite_scene" in config_data:
            return cls._scene_as_dict(config_data.get("rewrite_scene"))
        if config is not None and getattr(config, "rewrite_scene", None):
            return cls._scene_as_dict(config.rewrite_scene)
        retrieval = ((config.retrieval_config if config else None) or {})
        return cls._scene_as_dict(retrieval.get("rewrite_scene") if isinstance(retrieval, dict) else None)

    @staticmethod
    def _assert_required_rewrite_scene(scene: Optional[Dict[str, Any]]) -> None:
        if not scene or not scene.get("enabled") or not scene.get("llm_config_id"):
            raise ValueError("规划检索：必须启用并选择规划模型")

    @staticmethod
    def _assert_required_knowledge_base(binding: Optional[Dict[str, Any]]) -> None:
        if not binding:
            raise ValueError("必须绑定默认知识库")

    async def _normalize_knowledge_base(
        self, raw: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        from rag_workbench.rag.services.chat.kb_snapshot import (
            KnowledgeBaseUnavailable,
            KbSnapshotService,
        )

        try:
            return await KbSnapshotService(self.session).normalize_and_validate(raw)
        except KnowledgeBaseUnavailable as exc:
            raise ValueError(str(exc)) from exc

    async def get_active_config(self) -> Optional[Dict[str, Any]]:
        """
        获取当前激活的配置

        Returns:
            包含配置数据和关联信息的字典，如果没有则返回 None
        """
        try:
            config = await self._get_active_record()

            if not config:
                return None

            answer_llm, intent_llm, retrieval, memory = self._parse_sections(
                config.answer_llm_config,
                config.retrieval_config,
                config.memory_config,
                fast_llm_config=config.fast_llm_config,
            )

            prompt_template = None
            if answer_llm.prompt_template_id:
                try:
                    stmt = select(PromptTemplate).where(
                        PromptTemplate.id == answer_llm.prompt_template_id,
                        PromptTemplate.deleted_flag.is_(False),
                    )
                    result = await self.session.execute(stmt)
                    prompt_template = result.scalar_one_or_none()
                except ValueError:
                    prompt_template = None

            llm_svc = LLMConfigService(self.session)
            llm_config = None
            if answer_llm.llm_config_id:
                try:
                    llm_config = await llm_svc.get_by_id(answer_llm.llm_config_id)
                except ValueError:
                    llm_config = None

            # 为每个 preset 注入 model_display_name、llm_is_enabled 和 sort_order。
            # 用 ORM 读取，避免 get_by_id 对禁用模型抛错导致 enrichment 静默失败。
            # 同时以 LLM 实际 supports_reasoning 覆盖 preset 存储的 thinking.supported。
            answer_llm_dict = answer_llm.model_dump()
            if answer_llm.presets:
                enriched_presets = []
                for p in answer_llm.presets:
                    p_dict = p.model_dump()
                    p_dict.setdefault("_sort_order", 0)
                    p_dict["llm_is_enabled"] = False
                    if p.llm_config_id:
                        orm = await llm_svc.get_orm_by_id(p.llm_config_id)
                        if orm:
                            p_dict["llm_is_enabled"] = bool(orm.is_enabled)
                            p_dict["model_display_name"] = orm.model_display_name or orm.model_name or ""
                            p_dict["provider_display_name"] = orm.provider_display_name or orm.provider or ""
                            if not isinstance(p_dict.get("thinking"), dict):
                                p_dict["thinking"] = {}
                            p_dict["thinking"]["supported"] = bool(orm.supports_reasoning)
                            p_dict["_sort_order"] = orm.sort_order
                    enriched_presets.append(p_dict)
                # 排序：默认 preset 始终置顶，其余按 LLM sort_order 升序
                enriched_presets.sort(
                    key=lambda x: (0 if x.get("is_default") else 1, x.get("_sort_order", 0))
                )
                for p_dict in enriched_presets:
                    p_dict.pop("_sort_order", None)
                answer_llm_dict["presets"] = enriched_presets

            rerank_model = None
            if retrieval.enable_rerank and retrieval.rerank_model_id:
                try:
                    rerank_model = await RerankConfigService(self.session).get_by_id(retrieval.rerank_model_id)
                except ValueError:
                    rerank_model = None

            # 构建返回的 fast_llm_config：intent 始终来自解析后的 intent_llm，其他子键原样透传
            base_fast = dict(config.fast_llm_config or {})
            base_fast["intent"] = intent_llm.model_dump()

            result_data = {
                "id": config.id,
                "name": config.name,
                "description": config.description,
                "answer_llm_config": answer_llm_dict,
                "fast_llm_config": base_fast,
                "retrieval_config": retrieval.model_dump(),
                "memory_config": memory.model_dump(),
                "rewrite_scene": getattr(config, "rewrite_scene", None),
                "knowledge_base": getattr(config, "knowledge_base", None),
                "is_active": config.is_active,
                "created_at": config.created_at,
                "updated_at": config.updated_at,
            }

            if prompt_template:
                result_data["prompt_template"] = {
                    "id": prompt_template.id,
                    "template_name": prompt_template.template_name,
                    "template_type": prompt_template.template_type,
                    "system_prompt": prompt_template.system_prompt,
                    "user_prompt_template": prompt_template.user_prompt_template,
                    "is_enabled": prompt_template.is_enabled,
                }

            if llm_config:
                result_data["llm_config"] = {
                    "id": llm_config.id,
                    "provider": llm_config.provider,
                    "provider_display_name": llm_config.provider,  # Doc_Studio 响应无 provider_display_name，复用 provider
                    "model_name": llm_config.model_name,
                    "model_display_name": llm_config.model_display_name,
                    "description": None,  # Doc_Studio 响应无 description
                }

            if rerank_model:
                result_data["rerank_model"] = {
                    "id": rerank_model.id,
                    "provider": rerank_model.provider,
                    "provider_display_name": rerank_model.provider,  # Doc_Studio 响应无 provider_display_name，复用 provider
                    "model_name": rerank_model.model_name,
                    "model_display_name": rerank_model.model_display_name,
                    "description": None,  # Doc_Studio 响应无 description
                }

            return result_data
        except Exception as e:
            logger.error("获取激活配置失败 错误=%s", e)
            raise

    async def update_config(self, config_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        更新激活的配置

        Args:
            config_data: 配置更新数据(JSONB 分区)

        Returns:
            更新后的配置数据
        """
        try:
            config = await self._get_active_record()

            if not config:
                required_sections = (
                    "answer_llm_config",
                    "retrieval_config",
                    "memory_config",
                )
                missing_sections = [
                    section for section in required_sections if section not in config_data
                ]
                if missing_sections:
                    raise ValueError(
                        "首次创建默认配置必须包含完整 JSONB 分区: "
                        + ", ".join(missing_sections)
                    )

            base_answer = (config.answer_llm_config if config else {}) or {}
            base_retrieval = (config.retrieval_config if config else {}) or {}
            base_memory = (config.memory_config if config else {}) or {}
            base_fast = dict((config.fast_llm_config if config else {}) or {})

            answer_dict = self._merge_section(base_answer, config_data.get("answer_llm_config"))
            retrieval_dict = self._merge_section(base_retrieval, config_data.get("retrieval_config"))
            memory_dict = self._merge_section(base_memory, config_data.get("memory_config"))

            # fast_llm_config 合并：以 patch 子键为准，未传的子键保留原值
            fast_llm_patch = config_data.get("fast_llm_config") or {}
            merged_fast = {**base_fast, **fast_llm_patch}

            answer_llm, intent_llm, retrieval, memory = self._parse_sections(
                answer_dict, retrieval_dict, memory_dict,
                fast_llm_config=merged_fast,
            )
            await self._validate_refs(answer_llm, intent_llm, retrieval, memory)
            rewrite_scene = self._resolve_rewrite_scene(config, config_data)
            self._assert_required_rewrite_scene(rewrite_scene)

            if "knowledge_base" in config_data:
                knowledge_base = await self._normalize_knowledge_base(
                    config_data.get("knowledge_base")
                )
            elif config is not None:
                knowledge_base = config.knowledge_base
            else:
                knowledge_base = None
            self._assert_required_knowledge_base(knowledge_base)

            merged_fast["intent"] = intent_llm.model_dump()

            if config:
                if "name" in config_data:
                    config.name = config_data["name"]
                if "description" in config_data:
                    config.description = config_data["description"]
                if "is_active" in config_data:
                    config.is_active = config_data["is_active"]

                config.answer_llm_config = answer_llm.model_dump()
                config.fast_llm_config = merged_fast
                config.retrieval_config = retrieval.model_dump()
                config.memory_config = memory.model_dump()
                if "rewrite_scene" in config_data:
                    config.rewrite_scene = rewrite_scene
                config.knowledge_base = knowledge_base
            else:
                config = QAConfigDefaults(
                    name=config_data.get("name") or "默认配置",
                    description=config_data.get("description"),
                    answer_llm_config=answer_llm.model_dump(),
                    fast_llm_config=merged_fast,
                    retrieval_config=retrieval.model_dump(),
                    memory_config=memory.model_dump(),
                    rewrite_scene=rewrite_scene,
                    knowledge_base=knowledge_base,
                    is_active=config_data.get("is_active", True),
                )
                self.session.add(config)

            await self.session.commit()
            await self.session.refresh(config)
            logger.info("[QA配置] 配置已%s config_id=%s answer_llm_id=%s",
                        "更新" if config.id else "创建",
                        config.id,
                        answer_llm.llm_config_id)
            return await self.get_active_config()
        except ValueError:
            raise
        except Exception as e:
            await self.session.rollback()
            logger.error("[QA配置] 更新配置失败 错误=%s", e)
            raise

    async def delete_config(self, config_id: int) -> Dict[str, Any]:
        """
        软删除配置

        Args:
            config_id: 配置ID

        Returns:
            包含操作结果的字典
        """
        try:
            stmt = select(QAConfigDefaults).where(QAConfigDefaults.id == config_id)
            stmt = self.filter_not_deleted(stmt, QAConfigDefaults)
            result = await self.session.execute(stmt)
            config = result.scalar_one_or_none()

            if not config:
                return {
                    "success": False,
                    "message": "配置不存在"
                }

            await self.soft_delete(config, self.session)
            return {
                "success": True,
                "message": "配置已删除"
            }
        except Exception as e:
            await self.session.rollback()
            logger.error("删除配置失败 错误=%s", e)
            raise

    async def restore_config(self, config_id: int) -> Dict[str, Any]:
        """
        恢复已删除的配置

        Args:
            config_id: 配置ID

        Returns:
            包含操作结果和数据的字典
        """
        try:
            stmt = select(QAConfigDefaults).where(
                and_(
                    QAConfigDefaults.id == config_id,
                    QAConfigDefaults.deleted_flag,
                )
            )
            result = await self.session.execute(stmt)
            config = result.scalar_one_or_none()

            if not config:
                return {
                    "success": False,
                    "message": "未找到已删除的配置"
                }

            await self.restore(config, self.session)
            return {
                "success": True,
                "message": "配置已恢复",
                "data": await self.get_active_config()
            }
        except Exception as e:
            await self.session.rollback()
            logger.error("恢复配置失败 错误=%s", e)
            raise

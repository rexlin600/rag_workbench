"""
知识问答默认配置服务层
提供知识问答默认配置的业务逻辑处理（仅 JSONB 分区）
"""

import logging
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.prompt_template import PromptTemplate
from foundation.domains.ai_config.services.llm_config_service import LLMConfigService
from foundation.domains.ai_config.services.required_prompt_template_service import (
    require_prompt_template,
)
from foundation.domains.ai_config.services.rerank_config_service import (
    RerankConfigService,
)
from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
from foundation.domains.qa.schemas.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    EvalLLMConfig,
    GraphExtractLLMConfig,
    IntentLLMConfig,
    RetrievalConfig,
)
from foundation.domains.qa.services.qa_config_resolver import invalidate_qa_config_cache
from foundation.services.base_service import BaseService

logger = logging.getLogger(__name__)


class QAConfigDefaultsService(BaseService):
    """知识问答默认配置服务类"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def _get_active_record(self) -> QAConfigDefaults | None:
        stmt = select(QAConfigDefaults)
        stmt = self.filter_not_deleted(stmt, QAConfigDefaults)
        stmt = stmt.where(QAConfigDefaults.is_active).order_by(
            QAConfigDefaults.updated_at.desc()
        ).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    def _sanitize_fast_llm_config(raw: dict[str, Any]) -> dict[str, Any]:
        if not raw:
            return {}
        sanitized = dict(raw)
        sanitized.pop("summary_max_tokens", None)
        sanitized.pop("summary_update", None)
        return sanitized

    @staticmethod
    def _sanitize_scene_config(raw: dict[str, Any] | None) -> dict[str, Any] | None:
        if not raw:
            return None
        return dict(raw)

    @staticmethod
    def _merge_section(base: dict[str, Any], patch: dict[str, Any] | None) -> dict[str, Any]:
        if patch is None:
            return dict(base or {})
        return {**(base or {}), **patch}

    def _parse_sections(
        self,
        answer_llm_config: dict[str, Any],
        retrieval_config: dict[str, Any],
        fast_llm_config: dict[str, Any] | None = None,
    ):
        answer_llm = AnswerLLMConfig.model_validate(answer_llm_config or {})
        fast = fast_llm_config or {}
        intent_llm = IntentLLMConfig.model_validate(fast.get("intent") or {})
        eval_llm = EvalLLMConfig.model_validate(fast.get("eval") or {})

        retrieval_dict = dict(retrieval_config or {})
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
        return answer_llm, intent_llm, eval_llm, retrieval

    @staticmethod
    def _parse_graph_extract(
        fast_llm_config: dict[str, Any] | None,
    ) -> GraphExtractLLMConfig:
        """解析图谱抽取场景（fast_llm_config.graph_extract），缺省返回空配置。"""
        fast = fast_llm_config or {}
        return GraphExtractLLMConfig.model_validate(fast.get("graph_extract") or {})

    async def _validate_refs(
        self,
        answer_llm: AnswerLLMConfig,
        intent_llm: IntentLLMConfig,
        retrieval: RetrievalConfig,
        fast_llm_config: dict[str, Any] | None = None,
        eval_llm: EvalLLMConfig | None = None,
        graph_extract: GraphExtractLLMConfig | None = None,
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

        async def _validate_prompt(template_id: int | None, label: str, template_type: int) -> None:
            await require_prompt_template(
                self.session,
                template_id=template_id,
                expected_type=template_type,
                scene_name=label,
            )

        async def _validate_answer_like_config(cfg: AnswerLLMConfig, label: str, require_llm: bool = True) -> None:
            if not cfg.llm_config_id:
                if require_llm:
                    raise ValueError(f"{label}必须选择 LLM 配置")
                return
            await _validate_llm(cfg.llm_config_id, label)
            if not cfg.prompt_template_id:
                raise ValueError(f"{label}必须选择提示词模板")
            await _validate_prompt(cfg.prompt_template_id, label, 1)

        async def _validate_scene(scene, label: str, template_type: int) -> None:
            if not scene or not scene.enabled:
                return
            await _validate_llm(scene.llm_config_id, label)
            await _validate_prompt(scene.prompt_template_id, label, template_type)

        await _validate_answer_like_config(answer_llm, "应答 LLM ", require_llm=True)
        if not intent_llm.llm_config_id:
            raise ValueError("意图识别必须选择 LLM 配置")
        await _validate_llm(intent_llm.llm_config_id, "意图识别 LLM ")
        await _validate_prompt(intent_llm.prompt_template_id, "意图识别", 12)
        await _validate_scene(retrieval.rewrite_scene, "规划检索场景", 2)

        # 评测 LLM（默认必填）：评测任务的 RAGAS Judge 只能选已启用模型，且必须绑定已启用的 RAGAS 评测提示词模板
        if eval_llm is not None:
            if not eval_llm.llm_config_id:
                raise ValueError("评测 LLM 必须选择 LLM 配置")
            await _validate_llm(eval_llm.llm_config_id, "评测 LLM ")
            if not eval_llm.prompt_template_id:
                raise ValueError("评测 LLM 必须选择 RAGAS 评测提示词模板")
            await _validate_prompt(eval_llm.prompt_template_id, "评测 LLM ", 20)

        # 图谱抽取：配置了 LLM 时必须绑定 19-图谱抽取模板；
        # 未配置时运行时回退意图/规划 LLM + 内置默认提示词（兼容旧配置）
        if graph_extract is not None and graph_extract.llm_config_id:
            await _validate_llm(graph_extract.llm_config_id, "图谱抽取 LLM ")
            if not graph_extract.prompt_template_id:
                raise ValueError("图谱抽取 LLM 必须选择图谱抽取提示词模板")
            await _validate_prompt(graph_extract.prompt_template_id, "图谱抽取 LLM ", 19)

        adaptive = retrieval.adaptive_routing
        if adaptive and adaptive.enabled:
            await _validate_prompt(
                adaptive.direct_generation_prompt_template_id,
                "直接生成",
                16,
            )

        prompt_optimize = (fast_llm_config or {}).get("prompt_optimize") or {}
        if prompt_optimize.get("llm_config_id"):
            await _validate_llm(prompt_optimize["llm_config_id"], "提示词优化 LLM ")
            await _validate_prompt(
                prompt_optimize.get("prompt_template_id"),
                "提示词优化",
                14,
            )

        if retrieval.enable_rerank and retrieval.rerank_model_id:
            config = await rerank_svc.get_by_id(retrieval.rerank_model_id)
            if not config.is_enabled or config.deleted_flag:
                raise ValueError("未找到或未启用 Rerank 配置")

    @staticmethod
    def _scene_as_dict(scene: Any) -> dict[str, Any] | None:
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
        config: QAConfigDefaults | None,
        config_data: dict[str, Any],
    ) -> dict[str, Any] | None:
        if "rewrite_scene" in config_data:
            return cls._scene_as_dict(config_data.get("rewrite_scene"))
        if config is not None and getattr(config, "rewrite_scene", None):
            return cls._scene_as_dict(config.rewrite_scene)
        retrieval = ((config.retrieval_config if config else None) or {})
        return cls._scene_as_dict(retrieval.get("rewrite_scene") if isinstance(retrieval, dict) else None)

    @staticmethod
    def _assert_required_rewrite_scene(scene: dict[str, Any] | None) -> None:
        if not scene or not scene.get("enabled") or not scene.get("llm_config_id"):
            raise ValueError("规划检索：必须启用并选择规划模型")

    @staticmethod
    def _assert_required_knowledge_base(binding: dict[str, Any] | None) -> None:
        if not binding:
            raise ValueError("必须绑定默认知识库")

    async def _normalize_knowledge_base(
        self, raw: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        if raw is None:
            return None
        required = {"provider", "vector_db_name", "collection_name", "embedding_config_id"}
        if not isinstance(raw, dict) or any(not raw.get(key) for key in required):
            raise ValueError("默认知识库必须包含 provider、vector_db_name、collection_name、embedding_config_id")
        return dict(raw)

    async def _check_parent_context_warning(
        self, retrieval: Any, knowledge_base: dict[str, Any] | None
    ) -> str | None:
        """父块上下文注入与集合父子切块声明的一致性软检查（只提示，不拦截保存）。

        集合未声明父子切块时开启注入，检索会注入 chunk_level='child' 过滤，
        集合内无该字段值时必然 0 召回（评测全部兜底回答的典型根因）。
        """
        if not getattr(retrieval, "enable_parent_context", False):
            return None
        if not isinstance(knowledge_base, dict):
            return None
        provider = knowledge_base.get("provider")
        vector_db_name = knowledge_base.get("vector_db_name")
        collection_name = knowledge_base.get("collection_name")
        if not (provider and vector_db_name and collection_name):
            return None
        try:
            from foundation.domains.pipeline.services.collection_facts_service import (
                CollectionFactsService,
            )
            pc_enabled = await CollectionFactsService(self.session).is_parent_child_enabled(
                provider, vector_db_name, collection_name
            )
        except Exception as e:
            logger.warning("[QA配置] 读取集合父子切块标志失败，跳过一致性检查 错误=%s", e)
            return None
        if pc_enabled:
            return None
        return (
            f"父块上下文注入已开启，但绑定的集合 '{collection_name}' 未声明父子切块"
            f"（归属知识库未开启 parent_child_enabled，或为无归属的自建集合）。"
            f"该集合数据缺少 chunk_level 字段值，"
            f"检索会按 chunk_level='child' 过滤导致 0 召回。"
            f"建议关闭父块上下文注入，或用父子切块策略重新入库后再开启。"
        )

    async def get_active_config(self) -> dict[str, Any] | None:
        """
        获取当前激活的配置

        Returns:
            包含配置数据和关联信息的字典，如果没有则返回 None
        """
        try:
            config = await self._get_active_record()

            if not config:
                return None

            answer_llm, intent_llm, eval_llm, retrieval = self._parse_sections(
                config.answer_llm_config,
                config.retrieval_config,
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

            answer_llm_dict = answer_llm.model_dump()

            rerank_model = None
            if retrieval.enable_rerank and retrieval.rerank_model_id:
                try:
                    rerank_model = await RerankConfigService(self.session).get_by_id(retrieval.rerank_model_id)
                except ValueError:
                    rerank_model = None

            warnings: list[str] = []
            parent_context_warning = await self._check_parent_context_warning(
                retrieval, getattr(config, "knowledge_base", None)
            )
            if parent_context_warning:
                warnings.append(parent_context_warning)

            # 构建返回的 fast_llm_config：intent/eval/graph_extract 始终来自解析后对象，其他子键原样透传
            base_fast = dict(config.fast_llm_config or {})
            base_fast["intent"] = intent_llm.model_dump()
            base_fast["eval"] = eval_llm.model_dump()
            base_fast["graph_extract"] = self._parse_graph_extract(
                config.fast_llm_config
            ).model_dump()

            result_data = {
                "id": config.id,
                "name": config.name,
                "description": config.description,
                "answer_llm_config": answer_llm_dict,
                "fast_llm_config": base_fast,
                "retrieval_config": retrieval.model_dump(),
                "rewrite_scene": getattr(config, "rewrite_scene", None),
                "knowledge_base": getattr(config, "knowledge_base", None),
                "warnings": warnings,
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

    async def update_config(self, config_data: dict[str, Any]) -> dict[str, Any] | None:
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
            base_fast = dict((config.fast_llm_config if config else {}) or {})

            answer_dict = self._merge_section(base_answer, config_data.get("answer_llm_config"))
            retrieval_dict = self._merge_section(base_retrieval, config_data.get("retrieval_config"))

            # fast_llm_config 合并：以 patch 子键为准，未传的子键保留原值
            fast_llm_patch = config_data.get("fast_llm_config") or {}
            merged_fast = {**base_fast, **fast_llm_patch}

            rewrite_scene = self._resolve_rewrite_scene(config, config_data)
            if rewrite_scene is not None:
                retrieval_dict = {**retrieval_dict, "rewrite_scene": rewrite_scene}

            answer_llm, intent_llm, eval_llm, retrieval = self._parse_sections(
                answer_dict, retrieval_dict,
                fast_llm_config=merged_fast,
            )
            graph_extract = self._parse_graph_extract(merged_fast)
            await self._validate_refs(
                answer_llm,
                intent_llm,
                retrieval,
                merged_fast,
                eval_llm=eval_llm,
                graph_extract=graph_extract,
            )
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

            # 父块注入与集合父子切块声明不一致：仅告警，不拦截保存
            parent_context_warning = await self._check_parent_context_warning(
                retrieval, knowledge_base
            )
            if parent_context_warning:
                logger.warning("[QA配置][ALERT] %s", parent_context_warning)

            merged_fast["intent"] = intent_llm.model_dump()
            merged_fast["eval"] = eval_llm.model_dump()
            merged_fast["graph_extract"] = graph_extract.model_dump()

            # G5 问答模版存储在 answer_llm_config.presets JSONB；AnswerLLMConfig
            # 读取时整体弹出 presets，回写时须保留原键，避免 PUT /qa/config 静默清空模版
            preserved_presets = base_answer.get("presets")
            answer_llm_dict = answer_llm.model_dump()
            if preserved_presets is not None:
                answer_llm_dict["presets"] = preserved_presets

            if config:
                if "name" in config_data:
                    config.name = config_data["name"]
                if "description" in config_data:
                    config.description = config_data["description"]
                if "is_active" in config_data:
                    config.is_active = config_data["is_active"]

                config.answer_llm_config = answer_llm_dict
                config.fast_llm_config = merged_fast
                config.retrieval_config = retrieval.model_dump()
                if "rewrite_scene" in config_data:
                    config.rewrite_scene = rewrite_scene
                config.knowledge_base = knowledge_base
            else:
                config = QAConfigDefaults(
                    name=config_data.get("name") or "默认配置",
                    description=config_data.get("description"),
                    answer_llm_config=answer_llm_dict,
                    fast_llm_config=merged_fast,
                    retrieval_config=retrieval.model_dump(),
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

    async def delete_config(self, config_id: int) -> dict[str, Any]:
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
            invalidate_qa_config_cache()
            return {
                "success": True,
                "message": "配置已删除"
            }
        except Exception as e:
            await self.session.rollback()
            logger.error("删除配置失败 错误=%s", e)
            raise

    async def restore_config(self, config_id: int) -> dict[str, Any]:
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
            invalidate_qa_config_cache()
            return {
                "success": True,
                "message": "配置已恢复",
                "data": await self.get_active_config()
            }
        except Exception as e:
            await self.session.rollback()
            logger.error("恢复配置失败 错误=%s", e)
            raise

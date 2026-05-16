"""
知识问答默认配置服务层
提供知识问答默认配置的业务逻辑处理（仅 JSONB 分区）
"""

from typing import Any, Dict, Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.models.llm_config import LLMConfig
from src.models.prompt_template import PromptTemplate
from src.models.rerank_config import RerankConfig
from src.models.qa_config_defaults import QAConfigDefaults
from src.schemas.config.qa_config_sections import (
    AnswerLLMConfig,
    FastLLMConfig,
    MemoryConfig,
    RetrievalConfig,
)
from src.services.base_service import BaseService

logger = setup_logger(__name__)


class QAConfigDefaultsService(BaseService):
    """知识问答默认配置服务类"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def _get_active_record(self) -> Optional[QAConfigDefaults]:
        stmt = select(QAConfigDefaults)
        stmt = self.filter_not_deleted(stmt, QAConfigDefaults)
        stmt = stmt.where(QAConfigDefaults.is_active == True).order_by(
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

    def _parse_sections(
        self,
        answer_llm_config: Dict[str, Any],
        evaluation_llm_config: Dict[str, Any],
        fast_llm_config: Dict[str, Any],
        retrieval_config: Dict[str, Any],
        memory_config: Dict[str, Any],
    ):
        answer_llm = AnswerLLMConfig.model_validate(answer_llm_config or {})
        evaluation_llm = AnswerLLMConfig.model_validate(evaluation_llm_config or answer_llm.model_dump())
        fast_llm = FastLLMConfig.model_validate(self._sanitize_fast_llm_config(fast_llm_config or {}))
        retrieval = RetrievalConfig.model_validate(retrieval_config or {})
        memory = MemoryConfig.model_validate(self._sanitize_memory_config(memory_config or {}))
        return answer_llm, evaluation_llm, fast_llm, retrieval, memory

    async def _validate_refs(
        self,
        answer_llm: AnswerLLMConfig,
        evaluation_llm: AnswerLLMConfig,
        fast_llm: FastLLMConfig,
        retrieval: RetrievalConfig,
        memory: MemoryConfig,
    ) -> None:
        async def _validate_answer_like_config(cfg: AnswerLLMConfig, label: str) -> None:
            if cfg.prompt_template_mode == "system":
                if not cfg.prompt_template_id:
                    raise ValueError(f"{label}必须选择提示词模板")
                stmt = select(PromptTemplate).where(
                    PromptTemplate.id == cfg.prompt_template_id,
                    PromptTemplate.is_enabled == True,
                )
                stmt = self.filter_not_deleted(stmt, PromptTemplate)
                if not (await self.session.execute(stmt)).scalar_one_or_none():
                    raise ValueError(f"未找到或未启用{label}提示词模板")

            stmt = select(LLMConfig).where(
                LLMConfig.id == cfg.llm_config_id,
                LLMConfig.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, LLMConfig)
            if not (await self.session.execute(stmt)).scalar_one_or_none():
                raise ValueError(f"未找到或未启用{label}LLM 配置")

        # 提示词模板与 LLM 配置（应答/评估）
        await _validate_answer_like_config(answer_llm, "应答 LLM ")
        await _validate_answer_like_config(evaluation_llm, "评估 LLM ")

        # Fast LLM（必须配置）
        stmt = select(LLMConfig).where(
            LLMConfig.id == fast_llm.llm_config_id,
            LLMConfig.is_enabled == True,
        )
        stmt = self.filter_not_deleted(stmt, LLMConfig)
        if not (await self.session.execute(stmt)).scalar_one_or_none():
            raise ValueError("未找到或未启用快速 LLM 配置")

        # Fast LLM 场景提示词校验
        for binding in fast_llm.prompt_template_config:
            if not binding.enabled:
                continue
            if not binding.prompt_template_id:
                raise ValueError("快速 LLM 场景必须绑定提示词模板")
            stmt = select(PromptTemplate).where(
                PromptTemplate.id == binding.prompt_template_id,
                PromptTemplate.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, PromptTemplate)
            if not (await self.session.execute(stmt)).scalar_one_or_none():
                raise ValueError("未找到或未启用快速 LLM 场景提示词模板")

        # Rerank
        if retrieval.enable_rerank and retrieval.rerank_model_id:
            stmt = select(RerankConfig).where(
                RerankConfig.id == retrieval.rerank_model_id,
                RerankConfig.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, RerankConfig)
            if not (await self.session.execute(stmt)).scalar_one_or_none():
                raise ValueError("未找到或未启用 Rerank 配置")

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

            answer_llm, evaluation_llm, fast_llm, retrieval, memory = self._parse_sections(
                config.answer_llm_config,
                config.evaluation_llm_config,
                config.fast_llm_config,
                config.retrieval_config,
                config.memory_config,
            )

            # 关联信息（可选，用于前端显示）
            prompt_template = None
            if answer_llm.prompt_template_id:
                prompt_stmt = select(PromptTemplate).where(
                    PromptTemplate.id == answer_llm.prompt_template_id
                )
                prompt_stmt = self.filter_not_deleted(prompt_stmt, PromptTemplate)
                prompt_template = (await self.session.execute(prompt_stmt)).scalar_one_or_none()

            llm_config = None
            if answer_llm.llm_config_id:
                llm_stmt = select(LLMConfig).where(LLMConfig.id == answer_llm.llm_config_id)
                llm_stmt = self.filter_not_deleted(llm_stmt, LLMConfig)
                llm_config = (await self.session.execute(llm_stmt)).scalar_one_or_none()

            rerank_model = None
            if retrieval.enable_rerank and retrieval.rerank_model_id:
                rerank_stmt = select(RerankConfig).where(RerankConfig.id == retrieval.rerank_model_id)
                rerank_stmt = self.filter_not_deleted(rerank_stmt, RerankConfig)
                rerank_model = (await self.session.execute(rerank_stmt)).scalar_one_or_none()

            result_data = {
                "id": config.id,
                "name": config.name,
                "description": config.description,
                "answer_llm_config": answer_llm.model_dump(),
                "evaluation_llm_config": evaluation_llm.model_dump(),
                "fast_llm_config": fast_llm.model_dump(),
                "retrieval_config": retrieval.model_dump(),
                "memory_config": memory.model_dump(),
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
                    "is_default": prompt_template.is_default,
                    "is_enabled": prompt_template.is_enabled,
                }

            if llm_config:
                result_data["llm_config"] = {
                    "id": llm_config.id,
                    "provider": llm_config.provider,
                    "provider_display_name": llm_config.provider_display_name,
                    "model_name": llm_config.model_name,
                    "model_display_name": llm_config.model_display_name,
                    "description": llm_config.description,
                }

            if rerank_model:
                result_data["rerank_model"] = {
                    "id": rerank_model.id,
                    "provider": rerank_model.provider,
                    "provider_display_name": rerank_model.provider_display_name,
                    "model_name": rerank_model.model_name,
                    "model_display_name": rerank_model.model_display_name,
                    "description": rerank_model.description,
                }

            return result_data
        except Exception as e:
            logger.error(f"获取激活配置失败: {str(e)}")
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

            # 基于现有 JSONB 合并更新
            base_answer = (config.answer_llm_config if config else {}) or {}
            base_evaluation = (config.evaluation_llm_config if config else {}) or {}
            base_summary = (config.fast_llm_config if config else {}) or {}
            base_retrieval = (config.retrieval_config if config else {}) or {}
            base_memory = (config.memory_config if config else {}) or {}

            answer_dict = config_data.get("answer_llm_config", base_answer)
            evaluation_dict = config_data.get("evaluation_llm_config", base_evaluation)
            summary_dict = config_data.get("fast_llm_config", base_summary)
            retrieval_dict = config_data.get("retrieval_config", base_retrieval)
            memory_dict = config_data.get("memory_config", base_memory)

            answer_llm, evaluation_llm, fast_llm, retrieval, memory = self._parse_sections(
                answer_dict, evaluation_dict, summary_dict, retrieval_dict, memory_dict
            )
            await self._validate_refs(answer_llm, evaluation_llm, fast_llm, retrieval, memory)

            if config:
                if "name" in config_data:
                    config.name = config_data["name"]
                if "description" in config_data:
                    config.description = config_data["description"]
                if "is_active" in config_data:
                    config.is_active = config_data["is_active"]

                config.answer_llm_config = answer_llm.model_dump()
                config.evaluation_llm_config = evaluation_llm.model_dump()
                config.fast_llm_config = fast_llm.model_dump()
                config.retrieval_config = retrieval.model_dump()
                config.memory_config = memory.model_dump()
            else:
                # 创建新配置（要求提供四个 JSONB 分区）
                if not (answer_dict and summary_dict and retrieval_dict and memory_dict):
                    raise ValueError("首次创建默认配置必须包含完整 JSONB 分区（应答/评估/快速/检索/记忆）")
                config = QAConfigDefaults(
                    name=config_data.get("name") or "默认配置",
                    description=config_data.get("description"),
                    answer_llm_config=answer_llm.model_dump(),
                    evaluation_llm_config=evaluation_llm.model_dump(),
                    fast_llm_config=fast_llm.model_dump(),
                    retrieval_config=retrieval.model_dump(),
                    memory_config=memory.model_dump(),
                    is_active=config_data.get("is_active", True),
                )
                self.session.add(config)

            await self.session.commit()
            await self.session.refresh(config)
            return await self.get_active_config()
        except ValueError:
            raise
        except Exception as e:
            await self.session.rollback()
            logger.error(f"更新配置失败: {str(e)}")
            raise

    async def reset_config(self) -> Optional[Dict[str, Any]]:
        """
        重置为默认配置

        Returns:
            重置后的配置数据
        """
        try:
            # 获取默认的提示词模板和 LLM 配置
            prompt_stmt = select(PromptTemplate).where(
                and_(PromptTemplate.template_type == 1, PromptTemplate.is_default == True)
            )
            prompt_stmt = self.filter_not_deleted(prompt_stmt, PromptTemplate)
            default_prompt = (await self.session.execute(prompt_stmt)).scalar_one_or_none()

            llm_stmt = select(LLMConfig).where(LLMConfig.is_enabled == True).order_by(LLMConfig.id).limit(1)
            llm_stmt = self.filter_not_deleted(llm_stmt, LLMConfig)
            default_llm = (await self.session.execute(llm_stmt)).scalar_one_or_none()

            if not default_prompt or not default_llm:
                raise ValueError("缺少默认的提示词模板或 LLM 配置")

            # 获取第一个可用的 Rerank 配置（可选）
            rerank_stmt = select(RerankConfig).where(RerankConfig.is_enabled == True).order_by(RerankConfig.id).limit(1)
            rerank_stmt = self.filter_not_deleted(rerank_stmt, RerankConfig)
            default_rerank = (await self.session.execute(rerank_stmt)).scalar_one_or_none()

            # qwen-flash (id=8) 作为快速默认模型
            fast_llm_id = 8

            # 检查 qwen-flash 是否存在
            qwen_stmt = select(LLMConfig).where(LLMConfig.id == fast_llm_id, LLMConfig.is_enabled == True)
            qwen_stmt = self.filter_not_deleted(qwen_stmt, LLMConfig)
            qwen = (await self.session.execute(qwen_stmt)).scalar_one_or_none()
            if not qwen:
                raise ValueError("未找到 qwen-flash (llm_config_id=8)，请先插入配置")

            config_data = {
                "answer_llm_config": {
                    "llm_config_id": default_llm.id,
                    "prompt_template_mode": "system",
                    "prompt_template_id": default_prompt.id,
                    "llm_parameters": {
                        "temperature": 1,
                        "max_tokens": 10240,
                        "top_p": 0.7,
                        "top_k": 0,
                        "stream": True,
                        "result_format": "message",
                        "enable_thinking": True,
                        "repetition_penalty": 1,
                        "seed": None,
                        "stop": None,
                    },
                },
                "evaluation_llm_config": {
                    "llm_config_id": default_llm.id,
                    "prompt_template_mode": "system",
                    "prompt_template_id": default_prompt.id,
                    "llm_parameters": {
                        "temperature": 1,
                        "max_tokens": 10240,
                        "top_p": 0.7,
                        "top_k": 0,
                        "stream": True,
                        "result_format": "message",
                        "enable_thinking": True,
                        "repetition_penalty": 1,
                        "seed": None,
                        "stop": None,
                    },
                },
                "fast_llm_config": {
                    "llm_config_id": fast_llm_id,
                    "llm_parameters": {
                        "temperature": 0.2,
                        "top_p": 0.9,
                        "top_k": 0,
                        "max_tokens": 600,
                        "repetition_penalty": 1,
                        "result_format": "message",
                        "seed": None,
                        "stop": None,
                        "enable_thinking": False,
                        "stream": False,
                    },
                    "summary_max_tokens": 600,
                    "summary_update": "on_overflow",
                    "prompt_template_config": [
                        {
                            "category": 1,
                            "enabled": True,
                            "summary_max_tokens": 600,
                            "summary_update": "on_overflow",
                            "prompt_template_id": default_prompt.id,
                            "prompt_template_mode": "system",
                        },
                        {
                            "category": 2,
                            "enabled": True,
                            "prompt_template_id": default_prompt.id,
                            "prompt_template_mode": "system",
                        },
                    ],
                },
                "retrieval_config": {
                    "retrieve_n": 100,
                    "top_k": 30,
                    "similarity_threshold": 0.5,
                    "enable_rerank": True if default_rerank else False,
                    "rerank_model_id": default_rerank.id if default_rerank else None,
                    "rerank_top_n": 20,
                    "rerank_threshold": 0.6,
                },
                "memory_config": {
                    "enabled": True,
                    "recent_turns": 6,
                },
            }

            return await self.update_config(config_data)
        except Exception as e:
            await self.session.rollback()
            logger.error(f"重置配置失败: {str(e)}")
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
            logger.error(f"删除配置失败: {str(e)}")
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
                    QAConfigDefaults.deleted_flag == True,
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
            logger.error(f"恢复配置失败: {str(e)}")
            raise

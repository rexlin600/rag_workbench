"""
知识问答默认配置服务层
提供知识问答默认配置的业务逻辑处理
"""

from typing import Any, Dict, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.models.llm_config import LLMConfig
from src.models.prompt_template import PromptTemplate
from src.models.rerank_config import RerankConfig
from src.models.qa_config_defaults import QAConfigDefaults
from src.schemas.config.qa_config_defaults import (
    QAConfigDefaultsCreate,
    QAConfigDefaultsRead,
    QAConfigDefaultsWithRelations,
    QAConfigDefaultsUpdate,
)
from src.services.base_service import BaseService

logger = setup_logger(__name__)


class QAConfigDefaultsService(BaseService):
    """知识问答默认配置服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        super().__init__(session)

    async def get_active_config(self) -> Optional[Dict[str, Any]]:
        """
        获取当前激活的配置

        Returns:
            包含配置数据和关联信息的字典，如果没有则返回 None
        """
        try:
            stmt = select(QAConfigDefaults)
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, QAConfigDefaults)
            stmt = stmt.where(QAConfigDefaults.is_active == True).order_by(
                QAConfigDefaults.updated_at.desc()
            ).limit(1)
            result = await self.session.execute(stmt)
            config = result.scalar_one_or_none()

            if not config:
                return None

            # 获取关联的提示词模板
            prompt_stmt = select(PromptTemplate).where(
                PromptTemplate.id == config.prompt_template_id
            )
            prompt_stmt = self.filter_not_deleted(prompt_stmt, PromptTemplate)
            prompt_result = await self.session.execute(prompt_stmt)
            prompt_template = prompt_result.scalar_one_or_none()

            # 获取关联的 LLM 配置
            llm_stmt = select(LLMConfig).where(LLMConfig.id == config.llm_config_id)
            llm_stmt = self.filter_not_deleted(llm_stmt, LLMConfig)
            llm_result = await self.session.execute(llm_stmt)
            llm_config = llm_result.scalar_one_or_none()

            # 获取关联的 Rerank 配置（如果有）
            rerank_config = None
            if hasattr(config, 'rerank_model_id') and config.rerank_model_id:
                rerank_stmt = select(RerankConfig).where(
                    RerankConfig.id == config.rerank_model_id
                )
                rerank_stmt = self.filter_not_deleted(rerank_stmt, RerankConfig)
                rerank_result = await self.session.execute(rerank_stmt)
                rerank_model = rerank_result.scalar_one_or_none()
                if rerank_model:
                    rerank_config = {
                        "id": rerank_model.id,
                        "provider": rerank_model.provider,
                        "provider_display_name": rerank_model.provider_display_name,
                        "model_name": rerank_model.model_name,
                        "model_display_name": rerank_model.model_display_name,
                        "description": rerank_model.description,
                    }

            result_data = {
                "id": config.id,
                "name": config.name,
                "description": config.description,
                "prompt_template_id": config.prompt_template_id,
                "llm_config_id": config.llm_config_id,
                "llm_parameters": config.llm_parameters,
                "is_active": config.is_active,
                "created_at": config.created_at,
                "updated_at": config.updated_at,
                "prompt_template": {
                    "id": prompt_template.id if prompt_template else None,
                    "template_name": prompt_template.template_name if prompt_template else None,
                    "template_type": prompt_template.template_type if prompt_template else None,
                    "system_prompt": prompt_template.system_prompt if prompt_template else None,
                    "user_prompt_template": prompt_template.user_prompt_template if prompt_template else None,
                    "is_default": prompt_template.is_default if prompt_template else False,
                    "is_enabled": prompt_template.is_enabled if prompt_template else False,
                },
                "llm_config": {
                    "id": llm_config.id if llm_config else None,
                    "provider": llm_config.provider if llm_config else None,
                    "provider_display_name": llm_config.provider_display_name if llm_config else None,
                    "model_name": llm_config.model_name if llm_config else None,
                    "model_display_name": llm_config.model_display_name if llm_config else None,
                    "description": llm_config.description if llm_config else None,
                },
            }

            # 添加检索配置字段
            result_data["retrieve_n"] = config.retrieve_n
            result_data["top_k"] = config.top_k
            result_data["similarity_threshold"] = config.similarity_threshold
            result_data["enable_rerank"] = getattr(config, 'enable_rerank', False)
            result_data["rerank_model_id"] = config.rerank_model_id
            result_data["rerank_top_n"] = config.rerank_top_n
            result_data["rerank_threshold"] = config.rerank_threshold
            result_data["rerank_model"] = rerank_config

            return result_data
        except Exception as e:
            self.logger.error(f"获取激活配置失败: {str(e)}")
            raise

    async def update_config(
        self, config_data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        更新激活的配置

        Args:
            config_data: 配置更新数据

        Returns:
            更新后的配置数据
        """
        try:
            # 获取当前激活的配置
            stmt = select(QAConfigDefaults)
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, QAConfigDefaults)
            stmt = stmt.where(QAConfigDefaults.is_active == True).order_by(
                QAConfigDefaults.updated_at.desc()
            ).limit(1)
            result = await self.session.execute(stmt)
            config = result.scalar_one_or_none()

            # 验证配置约束
            if "retrieve_n" in config_data and "top_k" in config_data:
                if config_data["top_k"] > config_data["retrieve_n"]:
                    raise ValueError("top_k 不得超过 retrieve_n")

            if "top_k" in config_data and "rerank_top_n" in config_data:
                if config_data["rerank_top_n"] > config_data["top_k"]:
                    raise ValueError("rerank_top_n 不得超过 top_k")

            if "similarity_threshold" in config_data and "rerank_threshold" in config_data:
                if config_data["rerank_threshold"] < config_data["similarity_threshold"]:
                    raise ValueError("rerank_threshold 不得低于 similarity_threshold")

            if config:
                # 更新现有配置
                if "prompt_template_id" in config_data:
                    config.prompt_template_id = config_data["prompt_template_id"]
                if "llm_config_id" in config_data:
                    config.llm_config_id = config_data["llm_config_id"]
                if "llm_parameters" in config_data:
                    config.llm_parameters = config_data["llm_parameters"]
                # 检索配置
                if "retrieve_n" in config_data:
                    config.retrieve_n = config_data["retrieve_n"]
                if "top_k" in config_data:
                    config.top_k = config_data["top_k"]
                if "similarity_threshold" in config_data:
                    config.similarity_threshold = config_data["similarity_threshold"]
                # Rerank 配置
                if "enable_rerank" in config_data:
                    config.enable_rerank = config_data["enable_rerank"]
                if "rerank_model_id" in config_data:
                    config.rerank_model_id = config_data["rerank_model_id"]
                if "rerank_top_n" in config_data:
                    config.rerank_top_n = config_data["rerank_top_n"]
                if "rerank_threshold" in config_data:
                    config.rerank_threshold = config_data["rerank_threshold"]
            else:
                # 创建新配置
                config = QAConfigDefaults(
                    prompt_template_id=config_data.get("prompt_template_id", 1),
                    llm_config_id=config_data.get("llm_config_id", 1),
                    llm_parameters=config_data.get("llm_parameters", {}),
                    # 新字段
                    retrieve_n=config_data.get("retrieve_n", 100),
                    top_k=config_data.get("top_k", 10),
                    similarity_threshold=config_data.get("similarity_threshold", 0.0),
                    rerank_model_id=config_data.get("rerank_model_id", None),
                    rerank_top_n=config_data.get("rerank_top_n", 5),
                    rerank_threshold=config_data.get("rerank_threshold", 0.0),
                    is_active=True,
                )
                self.session.add(config)

            await self.session.commit()
            await self.session.refresh(config)

            # 返回完整的配置数据
            return await self.get_active_config()
        except ValueError:
            raise
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"更新配置失败: {str(e)}")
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
            prompt_result = await self.session.execute(prompt_stmt)
            default_prompt = prompt_result.scalar_one_or_none()

            llm_stmt = select(LLMConfig).where(LLMConfig.is_enabled == True).order_by(LLMConfig.id).limit(1)
            llm_stmt = self.filter_not_deleted(llm_stmt, LLMConfig)
            llm_result = await self.session.execute(llm_stmt)
            default_llm = llm_result.scalar_one_or_none()

            if not default_prompt or not default_llm:
                raise ValueError("缺少默认的提示词模板或 LLM 配置")

            # 获取第一个可用的 Rerank 配置（可选）
            rerank_stmt = select(RerankConfig).where(RerankConfig.is_enabled == True).order_by(RerankConfig.id).limit(1)
            rerank_stmt = self.filter_not_deleted(rerank_stmt, RerankConfig)
            rerank_result = await self.session.execute(rerank_stmt)
            default_rerank = rerank_result.scalar_one_or_none()

            # 更新或创建配置
            config_data = {
                "prompt_template_id": default_prompt.id,
                "llm_config_id": default_llm.id,
                "llm_parameters": {
                    "temperature": 0.7,
                    "max_tokens": 2000,
                    "top_p": 0.9,
                },
                # 新增默认检索配置
                "retrieve_n": 100,
                "top_k": 10,
                "similarity_threshold": 0.0,
                "enable_rerank": False,
                "rerank_model_id": default_rerank.id if default_rerank else None,
                "rerank_top_n": 5,
                "rerank_threshold": 0.0,
            }

            return await self.update_config(config_data)
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"重置配置失败: {str(e)}")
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
            self.logger.error(f"删除配置失败: {str(e)}")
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
            self.logger.error(f"恢复配置失败: {str(e)}")
            raise

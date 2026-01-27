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
from src.models.qa_config_defaults import QAConfigDefaults
from src.schemas.config.qa_config_defaults import (
    QAConfigDefaultsCreate,
    QAConfigDefaultsRead,
    QAConfigDefaultsWithRelations,
    QAConfigDefaultsUpdate,
)

logger = setup_logger(__name__)


class QAConfigDefaultsService:
    """知识问答默认配置服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        self.session = session
        self.logger = logger

    async def get_active_config(self) -> Optional[Dict[str, Any]]:
        """
        获取当前激活的配置

        Returns:
            包含配置数据和关联信息的字典，如果没有则返回 None
        """
        try:
            stmt = (
                select(QAConfigDefaults)
                .where(QAConfigDefaults.is_active == True)
                .order_by(QAConfigDefaults.updated_at.desc())
                .limit(1)
            )
            result = await self.session.execute(stmt)
            config = result.scalar_one_or_none()

            if not config:
                return None

            # 获取关联的提示词模板
            prompt_stmt = select(PromptTemplate).where(
                PromptTemplate.id == config.prompt_template_id
            )
            prompt_result = await self.session.execute(prompt_stmt)
            prompt_template = prompt_result.scalar_one_or_none()

            # 获取关联的 LLM 配置
            llm_stmt = select(LLMConfig).where(LLMConfig.id == config.llm_config_id)
            llm_result = await self.session.execute(llm_stmt)
            llm_config = llm_result.scalar_one_or_none()

            return {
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
            stmt = (
                select(QAConfigDefaults)
                .where(QAConfigDefaults.is_active == True)
                .order_by(QAConfigDefaults.updated_at.desc())
                .limit(1)
            )
            result = await self.session.execute(stmt)
            config = result.scalar_one_or_none()

            if config:
                # 更新现有配置
                if "prompt_template_id" in config_data:
                    config.prompt_template_id = config_data["prompt_template_id"]
                if "llm_config_id" in config_data:
                    config.llm_config_id = config_data["llm_config_id"]
                if "llm_parameters" in config_data:
                    config.llm_parameters = config_data["llm_parameters"]
            else:
                # 创建新配置
                config = QAConfigDefaults(
                    prompt_template_id=config_data.get("prompt_template_id", 1),
                    llm_config_id=config_data.get("llm_config_id", 1),
                    llm_parameters=config_data.get("llm_parameters", {}),
                    is_active=True,
                )
                self.session.add(config)

            await self.session.commit()
            await self.session.refresh(config)

            # 返回完整的配置数据
            return await self.get_active_config()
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
            prompt_result = await self.session.execute(prompt_stmt)
            default_prompt = prompt_result.scalar_one_or_none()

            llm_stmt = select(LLMConfig).where(LLMConfig.is_enabled == True).order_by(LLMConfig.id).limit(1)
            llm_result = await self.session.execute(llm_stmt)
            default_llm = llm_result.scalar_one_or_none()

            if not default_prompt or not default_llm:
                raise ValueError("缺少默认的提示词模板或 LLM 配置")

            # 更新或创建配置
            config_data = {
                "prompt_template_id": default_prompt.id,
                "llm_config_id": default_llm.id,
                "llm_parameters": {
                    "temperature": 0.7,
                    "max_tokens": 2000,
                    "top_p": 0.9,
                },
            }

            return await self.update_config(config_data)
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"重置配置失败: {str(e)}")
            raise

"""
LLM配置服务层
提供LLM配置的业务逻辑处理
"""

from typing import Any, Dict, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.models.llm_config import LLMConfig
from src.schemas.configuration.req.llm_config_req import LLMConfigCreate, LLMConfigUpdate
from src.schemas.configuration.resp.llm_config_resp import LLMConfigRead
from src.services.common.base_service import BaseService
def _clear_llm_chat_cache():
    from src.services.pipeline.engine.llm import clear_cache
    clear_cache()

logger = setup_logger(__name__)


class LLMConfigService(BaseService):
    """LLM配置服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        super().__init__(session)

    async def get_llm_configs_paginated(
        self, page: int = 1, page_size: int = 20, provider: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        分页查询LLM配置列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20
            provider: 供应商筛选（可选）

        Returns:
            包含LLM配置列表和分页信息的字典
        """
        try:
            # 计算偏移量
            offset = (page - 1) * page_size

            # 构建基础查询
            count_stmt = select(func.count()).select_from(LLMConfig)
            stmt = select(LLMConfig)

            # 添加软删除过滤
            count_stmt = self.filter_not_deleted(count_stmt, LLMConfig)
            stmt = self.filter_not_deleted(stmt, LLMConfig)

            # 如果指定了供应商，添加筛选条件
            if provider:
                count_stmt = count_stmt.where(LLMConfig.provider == provider)
                stmt = stmt.where(LLMConfig.provider == provider)

            # 查询总数
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            # 查询分页数据（按 id 排序）
            stmt = (
                stmt.order_by(LLMConfig.id)
                .offset(offset)
                .limit(page_size)
            )
            result = await self.session.execute(stmt)
            llm_configs = result.scalars().all()

            # 转换为响应模型
            items = [
                LLMConfigRead.model_validate(config) for config in llm_configs
            ]

            # 计算总页数
            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            return {
                "success": True,
                "data": {
                    "items": items,
                    "pagination": {
                        "page": page,
                        "page_size": page_size,
                        "total": total,
                        "total_pages": total_pages,
                    },
                },
            }
        except Exception as e:
            self.logger.error(f"分页查询LLM配置失败: {str(e)}")
            raise

    async def get_llm_config_by_provider_and_model(
        self, provider: str, model_name: str
    ) -> Optional[LLMConfigRead]:
        """
        根据供应商和模型名称获取LLM配置

        Args:
            provider: 供应商标识
            model_name: 模型名称

        Returns:
            LLM配置数据，如果不存在则返回 None
        """
        try:
            stmt = select(LLMConfig).where(
                and_(
                    LLMConfig.provider == provider,
                    LLMConfig.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, LLMConfig)

            result = await self.session.execute(stmt)
            llm_config = result.scalar_one_or_none()

            if llm_config:
                return LLMConfigRead.model_validate(llm_config)
            return None
        except Exception as e:
            self.logger.error(f"查询LLM配置失败: {str(e)}")
            raise

    async def create_llm_config(
        self, llm_config_data: LLMConfigCreate
    ) -> Dict[str, Any]:
        """
        创建新的LLM配置

        Args:
            llm_config_data: LLM配置创建数据

        Returns:
            包含创建结果和数据的字典
        """
        try:
            # 检查 (provider, model_name) 是否已存在
            stmt = select(LLMConfig).where(
                and_(
                    LLMConfig.provider == llm_config_data.provider,
                    LLMConfig.model_name == llm_config_data.model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, LLMConfig)

            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                return {
                    "success": False,
                    "message": f"LLM配置 '{llm_config_data.provider}/{llm_config_data.model_name}' 已存在",
                }

            # 创建新记录
            new_llm_config = LLMConfig(**llm_config_data.model_dump())
            self.session.add(new_llm_config)
            await self.session.commit()
            await self.session.refresh(new_llm_config)

            return {
                "success": True,
                "message": "LLM配置创建成功",
                "data": LLMConfigRead.model_validate(new_llm_config),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"创建LLM配置失败: {str(e)}")
            raise

    async def update_llm_config(
        self, provider: str, model_name: str, llm_config_data: LLMConfigUpdate
    ) -> Dict[str, Any]:
        """
        更新LLM配置

        Args:
            provider: 供应商标识（业务主键的一部分）
            model_name: 模型名称（业务主键的一部分）
            llm_config_data: LLM配置更新数据

        Returns:
            包含更新结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(LLMConfig).where(
                and_(
                    LLMConfig.provider == provider,
                    LLMConfig.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, LLMConfig)

            result = await self.session.execute(stmt)
            llm_config = result.scalar_one_or_none()

            if not llm_config:
                return {
                    "success": False,
                    "message": f"LLM配置 '{provider}/{model_name}' 不存在",
                }

            # 更新字段（只更新提供的字段，但排除 enable 字段和主键字段）
            update_data = llm_config_data.model_dump(exclude_unset=True)
            # 不允许通过更新接口修改启用/禁用状态
            update_data.pop("enable", None)
            # 不允许修改主键字段
            update_data.pop("provider", None)
            update_data.pop("model_name", None)
            for field, value in update_data.items():
                setattr(llm_config, field, value)

            await self.session.commit()
            await self.session.refresh(llm_config)

            # 配置变更后清空 ChatModel 缓存，避免 base_url/api_key_env/参数
            # 等字段编辑后旧实例继续被复用（每次编辑都会让 _cache_key 变化
            # 留下孤儿条目，长期导致 httpx 连接池泄漏）
            _clear_llm_chat_cache()

            return {
                "success": True,
                "message": "LLM配置更新成功",
                "data": LLMConfigRead.model_validate(llm_config),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"更新LLM配置失败: {str(e)}")
            raise

    async def toggle_enable_status(
        self, provider: str, model_name: str, enable: bool
    ) -> Dict[str, Any]:
        """
        启用或禁用LLM配置

        Args:
            provider: 供应商标识（业务主键的一部分）
            model_name: 模型名称（业务主键的一部分）
            enable: 是否启用，True表示启用，False表示禁用

        Returns:
            包含操作结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(LLMConfig).where(
                and_(
                    LLMConfig.provider == provider,
                    LLMConfig.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, LLMConfig)

            result = await self.session.execute(stmt)
            llm_config = result.scalar_one_or_none()

            if not llm_config:
                return {
                    "success": False,
                    "message": f"LLM配置 '{provider}/{model_name}' 不存在",
                }

            # 更新启用状态
            llm_config.is_enabled = enable
            await self.session.commit()
            await self.session.refresh(llm_config)

            # 禁用 → 调用方应停止使用；启用 → 上次缓存可能引用过期凭证
            _clear_llm_chat_cache()

            status_text = "启用" if enable else "禁用"
            return {
                "success": True,
                "message": f"LLM配置{status_text}成功",
                "data": LLMConfigRead.model_validate(llm_config),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(
                f"{'启用' if enable else '禁用'}LLM配置失败: {str(e)}"
            )
            raise

    async def delete_llm_config(
        self, provider: str, model_name: str
    ) -> Dict[str, Any]:
        """
        软删除LLM配置

        Args:
            provider: 供应商标识
            model_name: 模型名称

        Returns:
            包含操作结果的字典
        """
        try:
            # 查找要删除的记录
            stmt = select(LLMConfig).where(
                and_(
                    LLMConfig.provider == provider,
                    LLMConfig.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, LLMConfig)

            result = await self.session.execute(stmt)
            llm_config = result.scalar_one_or_none()

            if not llm_config:
                return {
                    "success": False,
                    "message": f"LLM配置 '{provider}/{model_name}' 不存在",
                }

            # 软删除
            await self.soft_delete(llm_config, self.session)

            # 删除后清空缓存，防止已删除配置的实例继续被引用
            _clear_llm_chat_cache()

            return {
                "success": True,
                "message": f"LLM配置 '{provider}/{model_name}' 已删除",
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"删除LLM配置失败: {str(e)}")
            raise

    async def restore_llm_config(
        self, provider: str, model_name: str
    ) -> Dict[str, Any]:
        """
        恢复已删除的LLM配置

        Args:
            provider: 供应商标识
            model_name: 模型名称

        Returns:
            包含操作结果和数据的字典
        """
        try:
            # 查找已删除的记录（不使用软删除过滤）
            stmt = select(LLMConfig).where(
                and_(
                    LLMConfig.provider == provider,
                    LLMConfig.model_name == model_name,
                    LLMConfig.deleted_flag == True,
                )
            )
            result = await self.session.execute(stmt)
            llm_config = result.scalar_one_or_none()

            if not llm_config:
                return {
                    "success": False,
                    "message": f"未找到已删除的LLM配置 '{provider}/{model_name}'",
                }

            # 恢复
            await self.restore(llm_config, self.session)

            return {
                "success": True,
                "message": f"LLM配置 '{provider}/{model_name}' 已恢复",
                "data": LLMConfigRead.model_validate(llm_config),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"恢复LLM配置失败: {str(e)}")
            raise


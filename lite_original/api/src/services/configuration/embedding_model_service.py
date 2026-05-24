"""
嵌入模型服务层
提供嵌入模型的业务逻辑处理
"""

import asyncio
from typing import Any, Dict, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.models.embedding_model import EmbeddingModel
from src.schemas.resource.req.embedding_model_req import EmbeddingModelCreate, EmbeddingModelUpdate
from src.schemas.resource.resp.embedding_model_resp import EmbeddingModelRead
from src.services.common.base_service import BaseService

logger = setup_logger(__name__)


class EmbeddingModelService(BaseService):
    """嵌入模型服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        super().__init__(session)

    async def get_embedding_models_paginated(
        self, page: int = 1, page_size: int = 20, provider: str = None
    ) -> Dict[str, Any]:
        """
        分页查询嵌入模型列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20
            provider: 供应商名称，用于筛选（可选）

        Returns:
            包含嵌入模型列表和分页信息的字典
        """
        try:
            # 计算偏移量
            offset = (page - 1) * page_size

            # 构建查询条件
            where_conditions = []
            if provider:
                where_conditions.append(EmbeddingModel.provider == provider)

            # 查询总数
            count_stmt = select(func.count()).select_from(EmbeddingModel)
            # 添加软删除过滤
            count_stmt = self.filter_not_deleted(count_stmt, EmbeddingModel)
            if where_conditions:
                count_stmt = count_stmt.where(and_(*where_conditions))
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            # 查询分页数据（按 id 排序）
            stmt = select(EmbeddingModel).order_by(EmbeddingModel.id)
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, EmbeddingModel)
            if where_conditions:
                stmt = stmt.where(and_(*where_conditions))
            stmt = stmt.offset(offset).limit(page_size)

            result = await self.session.execute(stmt)
            embedding_models = result.scalars().all()

            # 转换为响应模型
            items = [EmbeddingModelRead.model_validate(em) for em in embedding_models]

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
            self.logger.error(f"分页查询嵌入模型失败: {str(e)}")
            raise

    async def create_embedding_model(
        self, embedding_model_data: EmbeddingModelCreate
    ) -> Dict[str, Any]:
        """
        创建新的嵌入模型

        Args:
            embedding_model_data: 嵌入模型创建数据

        Returns:
            包含创建结果和数据的字典
        """
        try:
            # 检查 (provider, model_name) 是否已存在
            stmt = select(EmbeddingModel).where(
                and_(
                    EmbeddingModel.provider == embedding_model_data.provider,
                    EmbeddingModel.model_name == embedding_model_data.model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, EmbeddingModel)

            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                return {
                    "success": False,
                    "message": f"嵌入模型 '{embedding_model_data.provider}/{embedding_model_data.model_name}' 已存在",
                }

            # 创建新记录
            new_embedding_model = EmbeddingModel(**embedding_model_data.model_dump())
            self.session.add(new_embedding_model)
            await self.session.commit()
            await self.session.refresh(new_embedding_model)

            return {
                "success": True,
                "message": "嵌入模型创建成功",
                "data": EmbeddingModelRead.model_validate(new_embedding_model),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"创建嵌入模型失败: {str(e)}")
            raise

    async def update_embedding_model(
        self, provider: str, model_name: str, embedding_model_data: EmbeddingModelUpdate
    ) -> Dict[str, Any]:
        """
        更新嵌入模型

        Args:
            provider: 供应商标识（业务主键的一部分）
            model_name: 模型技术名称（业务主键的一部分）
            embedding_model_data: 嵌入模型更新数据

        Returns:
            包含更新结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(EmbeddingModel).where(
                and_(
                    EmbeddingModel.provider == provider,
                    EmbeddingModel.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, EmbeddingModel)

            result = await self.session.execute(stmt)
            embedding_model = result.scalar_one_or_none()

            if not embedding_model:
                return {
                    "success": False,
                    "message": f"嵌入模型 '{provider}/{model_name}' 不存在",
                }

            # 更新字段（只更新提供的字段，但排除 is_enabled 字段）
            update_data = embedding_model_data.model_dump(exclude_unset=True)
            # 不允许通过更新接口修改启用/禁用状态
            update_data.pop("is_enabled", None)
            for field, value in update_data.items():
                setattr(embedding_model, field, value)

            await self.session.commit()
            await self.session.refresh(embedding_model)

            return {
                "success": True,
                "message": "嵌入模型更新成功",
                "data": EmbeddingModelRead.model_validate(embedding_model),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"更新嵌入模型失败: {str(e)}")
            raise

    async def toggle_enable_status(
        self, provider: str, model_name: str, is_enabled: bool
    ) -> Dict[str, Any]:
        """
        启用或禁用嵌入模型

        Args:
            provider: 供应商标识（业务主键的一部分）
            model_name: 模型技术名称（业务主键的一部分）
            is_enabled: 是否启用，True表示启用，False表示禁用

        Returns:
            包含操作结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(EmbeddingModel).where(
                and_(
                    EmbeddingModel.provider == provider,
                    EmbeddingModel.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, EmbeddingModel)

            result = await self.session.execute(stmt)
            embedding_model = result.scalar_one_or_none()

            if not embedding_model:
                return {
                    "success": False,
                    "message": f"嵌入模型 '{provider}/{model_name}' 不存在",
                }

            # 更新启用状态
            embedding_model.is_enabled = is_enabled
            await self.session.commit()
            await self.session.refresh(embedding_model)

            status_text = "启用" if is_enabled else "禁用"
            return {
                "success": True,
                "message": f"嵌入模型{status_text}成功",
                "data": EmbeddingModelRead.model_validate(embedding_model),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(
                f"{'启用' if is_enabled else '禁用'}嵌入模型失败: {str(e)}"
            )
            raise

    async def get_embedding_model_by_model_name(
        self, model_name: str
    ) -> Optional[EmbeddingModelRead]:
        """
        根据 model_name 查询嵌入模型

        Args:
            model_name: 模型技术名称

        Returns:
            EmbeddingModelRead 或 None
        """
        try:
            # 查询启用且匹配 model_name 的模型
            stmt = select(EmbeddingModel).where(
                and_(
                    EmbeddingModel.model_name == model_name,
                    EmbeddingModel.is_enabled == True,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, EmbeddingModel)

            result = await self.session.execute(stmt)
            embedding_model = result.scalar_one_or_none()

            if embedding_model:
                return EmbeddingModelRead.model_validate(embedding_model)
            return None
        except Exception as e:
            self.logger.error(f"查询嵌入模型失败: {str(e)}")
            raise

    async def get_embedding_models_by_local(
        self, is_local: bool = True, page: int = 1, page_size: int = 100
    ) -> Dict[str, Any]:
        """
        查询本地/远程嵌入模型列表

        Args:
            is_local: 是否为本地模型，True 表示本地模型
            page: 页码，从1开始
            page_size: 每页数量

        Returns:
            包含嵌入模型列表和分页信息的字典
        """
        try:
            # 计算偏移量
            offset = (page - 1) * page_size

            # 构建查询条件
            where_conditions = [
                EmbeddingModel.is_local == is_local,
                EmbeddingModel.is_enabled == True,
            ]

            # 查询总数
            count_stmt = select(func.count()).select_from(EmbeddingModel).where(
                and_(*where_conditions)
            )
            # 添加软删除过滤
            count_stmt = self.filter_not_deleted(count_stmt, EmbeddingModel)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            # 查询分页数据（按 provider, model_name 排序）
            stmt = (
                select(EmbeddingModel)
                .order_by(EmbeddingModel.provider, EmbeddingModel.model_name)
                .where(and_(*where_conditions))
                .offset(offset)
                .limit(page_size)
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, EmbeddingModel)

            result = await self.session.execute(stmt)
            embedding_models = result.scalars().all()

            # 转换为响应模型
            items = [EmbeddingModelRead.model_validate(em) for em in embedding_models]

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
            self.logger.error(f"查询嵌入模型列表失败: {str(e)}")
            raise

    async def delete_embedding_model(
        self, provider: str, model_name: str
    ) -> Dict[str, Any]:
        """
        软删除嵌入模型

        Args:
            provider: 供应商标识
            model_name: 模型名称

        Returns:
            包含操作结果的字典
        """
        try:
            # 查找要删除的记录
            stmt = select(EmbeddingModel).where(
                and_(
                    EmbeddingModel.provider == provider,
                    EmbeddingModel.model_name == model_name,
                )
            )
            # 添加软删除过滤
            stmt = self.filter_not_deleted(stmt, EmbeddingModel)

            result = await self.session.execute(stmt)
            embedding_model = result.scalar_one_or_none()

            if not embedding_model:
                return {
                    "success": False,
                    "message": f"嵌入模型 '{provider}/{model_name}' 不存在",
                }

            # 软删除
            await self.soft_delete(embedding_model, self.session)

            return {
                "success": True,
                "message": f"嵌入模型 '{provider}/{model_name}' 已删除",
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"删除嵌入模型失败: {str(e)}")
            raise

    async def restore_embedding_model(
        self, provider: str, model_name: str
    ) -> Dict[str, Any]:
        """
        恢复已删除的嵌入模型

        Args:
            provider: 供应商标识
            model_name: 模型名称

        Returns:
            包含操作结果和数据的字典
        """
        try:
            # 查找已删除的记录（不使用软删除过滤）
            stmt = select(EmbeddingModel).where(
                and_(
                    EmbeddingModel.provider == provider,
                    EmbeddingModel.model_name == model_name,
                    EmbeddingModel.deleted_flag == True,
                )
            )
            result = await self.session.execute(stmt)
            embedding_model = result.scalar_one_or_none()

            if not embedding_model:
                return {
                    "success": False,
                    "message": f"未找到已删除的嵌入模型 '{provider}/{model_name}'",
                }

            # 恢复
            await self.restore(embedding_model, self.session)

            return {
                "success": True,
                "message": f"嵌入模型 '{provider}/{model_name}' 已恢复",
                "data": EmbeddingModelRead.model_validate(embedding_model),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"恢复嵌入模型失败: {str(e)}")
            raise


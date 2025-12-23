"""
文件类型服务层
提供文件类型的业务逻辑处理
"""

from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from src.models.file_type import FileType
from src.schemas.file_type import (
    FileTypeCreate,
    FileTypeUpdate,
    FileTypeRead,
)
from src.core.logger import setup_logger

logger = setup_logger(__name__)


class FileTypeService:
    """文件类型服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        self.session = session
        self.logger = logger

    async def get_file_types_paginated(
        self, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        """
        分页查询文件类型列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20

        Returns:
            包含文件类型列表和分页信息的字典
        """
        try:
            # 计算偏移量
            offset = (page - 1) * page_size

            # 查询总数
            count_stmt = select(func.count()).select_from(FileType)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            # 查询分页数据（按 sort_order 和 id 排序）
            stmt = (
                select(FileType)
                .order_by(FileType.sort_order, FileType.id)
                .offset(offset)
                .limit(page_size)
            )
            result = await self.session.execute(stmt)
            file_types = result.scalars().all()

            # 转换为响应模型
            items = [FileTypeRead.model_validate(ft) for ft in file_types]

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
            self.logger.error(f"分页查询文件类型失败: {str(e)}")
            raise

    async def create_file_type(self, file_type_data: FileTypeCreate) -> Dict[str, Any]:
        """
        创建新的文件类型

        Args:
            file_type_data: 文件类型创建数据

        Returns:
            包含创建结果和数据的字典
        """
        try:
            # 检查 type_code 是否已存在
            stmt = select(FileType).where(
                FileType.type_code == file_type_data.type_code
            )
            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                return {
                    "success": False,
                    "message": f"文件类型代码 '{file_type_data.type_code}' 已存在",
                }

            # 创建新记录
            new_file_type = FileType(**file_type_data.model_dump())
            self.session.add(new_file_type)
            await self.session.commit()
            await self.session.refresh(new_file_type)

            return {
                "success": True,
                "message": "文件类型创建成功",
                "data": FileTypeRead.model_validate(new_file_type),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"创建文件类型失败: {str(e)}")
            raise

    async def update_file_type(
        self, type_code: str, file_type_data: FileTypeUpdate
    ) -> Dict[str, Any]:
        """
        更新文件类型

        Args:
            type_code: 文件类型代码（业务主键）
            file_type_data: 文件类型更新数据

        Returns:
            包含更新结果和数据的字典
        """
        try:
            # 查找要更新的记录
            stmt = select(FileType).where(FileType.type_code == type_code)
            result = await self.session.execute(stmt)
            file_type = result.scalar_one_or_none()

            if not file_type:
                return {
                    "success": False,
                    "message": f"文件类型 '{type_code}' 不存在",
                }

            # 更新字段（只更新提供的字段）
            update_data = file_type_data.model_dump(exclude_unset=True)
            for field, value in update_data.items():
                setattr(file_type, field, value)

            await self.session.commit()
            await self.session.refresh(file_type)

            return {
                "success": True,
                "message": "文件类型更新成功",
                "data": FileTypeRead.model_validate(file_type),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"更新文件类型失败: {str(e)}")
            raise

    async def get_file_type_by_code(self, type_code: str) -> Optional[FileTypeRead]:
        """
        根据类型代码获取文件类型

        Args:
            type_code: 文件类型代码

        Returns:
            文件类型数据，如果不存在则返回 None
        """
        try:
            stmt = select(FileType).where(FileType.type_code == type_code)
            result = await self.session.execute(stmt)
            file_type = result.scalar_one_or_none()

            if file_type:
                return FileTypeRead.model_validate(file_type)
            return None
        except Exception as e:
            self.logger.error(f"查询文件类型失败: {str(e)}")
            raise

    async def get_file_type_by_extension(
        self, extension: str
    ) -> Optional[FileTypeRead]:
        """
        根据文件扩展名获取文件类型

        Args:
            extension: 文件扩展名（如 "txt", ".txt" 都可以）

        Returns:
            文件类型数据，如果不存在则返回 None
        """
        try:
            # 清理扩展名（去掉点号，转为小写）
            ext = extension.lstrip(".").lower()

            # 查询所有文件类型
            stmt = select(FileType)
            result = await self.session.execute(stmt)
            file_types = result.scalars().all()

            # 查找包含该扩展名的文件类型
            for file_type in file_types:
                if ext in [e.lstrip(".").lower() for e in file_type.extensions]:
                    return FileTypeRead.model_validate(file_type)

            return None
        except Exception as e:
            self.logger.error(f"根据扩展名查询文件类型失败: {str(e)}")
            raise

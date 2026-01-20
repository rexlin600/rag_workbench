"""
提示词模板管理服务层
提供提示词模板的查询、详情、新增、编辑、删除、启用/禁用等功能
"""

from typing import List, Optional, Dict, Any
from sqlalchemy import select, and_, or_, func, delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.prompt_template import PromptTemplate
from src.schemas.config.prompt_template import (
    PromptTemplateCreate,
    PromptTemplateUpdate,
    PromptTemplateQuery,
    PromptTemplateInfo,
    PromptTemplateListResponse,
    PromptTemplatePagination,
    TEMPLATE_TYPE_CHOICES,
    LANGUAGE_CHOICES
)
from src.core.logging import setup_logger

logger = setup_logger(__name__)


class PromptTemplateManageService:
    """提示词模板管理服务层"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_templates(
        self,
        page: int = 1,
        page_size: int = 20,
        query: Optional[PromptTemplateQuery] = None
    ) -> PromptTemplateListResponse:
        """
        分页查询提示词模板列表

        Args:
            page: 页码
            page_size: 每页数量
            query: 查询条件

        Returns:
            PromptTemplateListResponse: 模板列表响应
        """
        try:
            # 构建查询条件
            conditions = []

            if query:
                if query.template_code:
                    conditions.append(
                        PromptTemplate.template_code.like(f"%{query.template_code}%")
                    )
                if query.template_name:
                    conditions.append(
                        PromptTemplate.template_name.like(f"%{query.template_name}%")
                    )
                if query.template_type is not None:
                    conditions.append(PromptTemplate.template_type == query.template_type)
                if query.language is not None:
                    conditions.append(PromptTemplate.language == query.language)
                if query.is_enabled is not None:
                    conditions.append(PromptTemplate.is_enabled == query.is_enabled)
                if query.is_system is not None:
                    conditions.append(PromptTemplate.is_system == query.is_system)

            # 构建基础查询
            stmt = select(PromptTemplate)

            # 添加查询条件
            if conditions:
                stmt = stmt.where(and_(*conditions))

            # 处理排序参数
            if query and query.sort_by:
                # 验证排序字段（防止 SQL 注入）
                valid_sort_fields = {
                    'template_type': PromptTemplate.template_type,
                    'template_name': PromptTemplate.template_name,
                    'created_at': PromptTemplate.created_at,
                    'updated_at': PromptTemplate.updated_at,
                    'id': PromptTemplate.id,
                }

                if query.sort_by in valid_sort_fields:
                    sort_field = valid_sort_fields[query.sort_by]
                    # 默认升序，如果 sort_order 为 desc 则降序
                    if query.sort_order and query.sort_order.lower() == 'desc':
                        stmt = stmt.order_by(sort_field.desc())
                    else:
                        stmt = stmt.order_by(sort_field.asc())
                else:
                    # 无效的排序字段，使用默认排序
                    stmt = stmt.order_by(PromptTemplate.updated_at.desc())
            else:
                # 没有排序参数，使用默认排序（按更新时间降序）
                stmt = stmt.order_by(PromptTemplate.updated_at.desc())

            # 计算总数
            count_stmt = select(func.count()).select_from(stmt.subquery())
            total_result = await self.session.execute(count_stmt)
            total = total_result.scalar()

            # 计算总页数
            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            # 分页查询
            stmt = stmt.offset((page - 1) * page_size).limit(page_size)
            result = await self.session.execute(stmt)
            templates = result.scalars().all()

            # 转换为响应模型
            items = [self._to_info(template) for template in templates]

            # 构建分页信息
            pagination = PromptTemplatePagination(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages
            )

            return PromptTemplateListResponse(items=items, pagination=pagination)

        except Exception as e:
            logger.error(f"查询提示词模板列表失败: {str(e)}")
            raise

    async def get_template(self, template_id: int) -> Optional[PromptTemplateInfo]:
        """
        获取提示词模板详情

        Args:
            template_id: 模板ID

        Returns:
            PromptTemplateInfo: 模板信息，不存在时返回 None
        """
        try:
            stmt = select(PromptTemplate).where(PromptTemplate.id == template_id)
            result = await self.session.execute(stmt)
            template = result.scalar_one_or_none()

            if template:
                return self._to_info(template)
            return None

        except Exception as e:
            logger.error(f"获取提示词模板详情失败 (ID: {template_id}): {str(e)}")
            raise

    async def create_template(self, data: PromptTemplateCreate) -> PromptTemplateInfo:
        """
        创建提示词模板

        Args:
            data: 创建数据

        Returns:
            PromptTemplateInfo: 创建的模板信息

        Raises:
            ValueError: 当模板代码和版本组合已存在时
        """
        try:
            # 检查模板代码和版本组合是否已存在
            existing_stmt = select(PromptTemplate).where(
                and_(
                    PromptTemplate.template_code == data.template_code,
                    PromptTemplate.version == data.version
                )
            )
            existing_result = await self.session.execute(existing_stmt)
            existing = existing_result.scalar_one_or_none()

            if existing:
                raise ValueError(
                    f"模板代码 '{data.template_code}' 和版本 '{data.version}' 的组合已存在"
                )

            # 创建新模板
            template = PromptTemplate(**data.model_dump())
            self.session.add(template)
            await self.session.flush()
            await self.session.refresh(template)

            logger.info(f"创建提示词模板成功: {template.template_code} (版本: {template.version})")
            return self._to_info(template)

        except ValueError:
            raise
        except Exception as e:
            logger.error(f"创建提示词模板失败: {str(e)}")
            raise

    async def update_template(
        self,
        template_id: int,
        data: PromptTemplateUpdate
    ) -> Optional[PromptTemplateInfo]:
        """
        更新提示词模板

        Args:
            template_id: 模板ID
            data: 更新数据

        Returns:
            PromptTemplateInfo: 更新后的模板信息，不存在时返回 None

        Raises:
            ValueError: 当系统模板被修改关键字段或模板代码和版本组合已存在时
        """
        try:
            # 获取现有模板
            stmt = select(PromptTemplate).where(PromptTemplate.id == template_id)
            result = await self.session.execute(stmt)
            template = result.scalar_one_or_none()

            if not template:
                return None

            # 检查系统模板是否被修改了关键字段
            # 注意：template_code 不在 PromptTemplateUpdate schema 中，无需检查
            if template.is_system:
                if data.template_type is not None and data.template_type != template.template_type:
                    raise ValueError("系统模板不允许修改模板类型")

            # 检查版本号变更是否导致冲突（template_code 不可变，只需要检查版本）
            if data.version is not None and data.version != template.version:
                existing_stmt = select(PromptTemplate).where(
                    and_(
                        PromptTemplate.template_code == template.template_code,
                        PromptTemplate.version == data.version,
                        PromptTemplate.id != template_id
                    )
                )
                existing_result = await self.session.execute(existing_stmt)
                existing = existing_result.scalar_one_or_none()

                if existing:
                    raise ValueError(
                        f"模板代码 '{template.template_code}' 和版本 '{data.version}' 的组合已存在"
                    )

            # 更新字段
            update_data = data.model_dump(exclude_unset=True)
            for field, value in update_data.items():
                setattr(template, field, value)

            await self.session.flush()
            await self.session.refresh(template)

            logger.info(f"更新提示词模板成功: {template.template_code} (版本: {template.version})")
            return self._to_info(template)

        except ValueError:
            raise
        except Exception as e:
            logger.error(f"更新提示词模板失败 (ID: {template_id}): {str(e)}")
            raise

    async def delete_template(self, template_id: int) -> bool:
        """
        删除提示词模板

        Args:
            template_id: 模板ID

        Returns:
            bool: 删除成功返回 True，模板不存在返回 False

        Raises:
            ValueError: 当尝试删除系统模板时
        """
        try:
            # 获取模板
            stmt = select(PromptTemplate).where(PromptTemplate.id == template_id)
            result = await self.session.execute(stmt)
            template = result.scalar_one_or_none()

            if not template:
                return False

            # 系统模板不允许删除
            if template.is_system:
                raise ValueError("系统模板不允许删除")

            # 删除模板
            await self.session.delete(template)
            await self.session.flush()

            logger.info(f"删除提示词模板成功: {template.template_code} (版本: {template.version})")
            return True

        except ValueError:
            raise
        except Exception as e:
            logger.error(f"删除提示词模板失败 (ID: {template_id}): {str(e)}")
            raise

    async def toggle_template(self, template_id: int, is_enabled: bool) -> Optional[PromptTemplateInfo]:
        """
        启用/禁用提示词模板

        Args:
            template_id: 模板ID
            is_enabled: 是否启用

        Returns:
            PromptTemplateInfo: 更新后的模板信息，不存在时返回 None
        """
        try:
            # 获取模板
            stmt = select(PromptTemplate).where(PromptTemplate.id == template_id)
            result = await self.session.execute(stmt)
            template = result.scalar_one_or_none()

            if not template:
                return None

            # 更新启用状态
            template.is_enabled = is_enabled
            await self.session.flush()
            await self.session.refresh(template)

            logger.info(
                f"{'启用' if is_enabled else '禁用'}提示词模板成功: "
                f"{template.template_code} (版本: {template.version})"
            )
            return self._to_info(template)

        except Exception as e:
            logger.error(f"{'启用' if is_enabled else '禁用'}提示词模板失败 (ID: {template_id}): {str(e)}")
            raise

    async def batch_delete_templates(self, ids: List[int]) -> Dict[str, Any]:
        """
        批量删除提示词模板

        Args:
            ids: 模板ID列表

        Returns:
            dict: 包含成功和失败信息的字典
        """
        success_count = 0
        failed_ids = []
        system_template_ids = []

        try:
            # 查询所有要删除的模板
            stmt = select(PromptTemplate).where(PromptTemplate.id.in_(ids))
            result = await self.session.execute(stmt)
            templates = result.scalars().all()

            for template in templates:
                if template.is_system:
                    system_template_ids.append(template.id)
                else:
                    await self.session.delete(template)
                    success_count += 1

            await self.session.flush()

            result_info = {
                "success_count": success_count,
                "failed_count": len(system_template_ids),
                "failed_ids": system_template_ids,
                "message": f"成功删除 {success_count} 个模板"
            }

            if system_template_ids:
                result_info["message"] += f"，{len(system_template_ids)} 个系统模板不允许删除"

            logger.info(f"批量删除提示词模板完成: {result_info}")
            return result_info

        except Exception as e:
            logger.error(f"批量删除提示词模板失败: {str(e)}")
            raise

    async def batch_toggle_templates(self, ids: List[int], is_enabled: bool) -> Dict[str, Any]:
        """
        批量启用/禁用提示词模板

        Args:
            ids: 模板ID列表
            is_enabled: 是否启用

        Returns:
            dict: 包含更新数量的字典
        """
        try:
            # 批量更新
            stmt = (
                update(PromptTemplate)
                .where(PromptTemplate.id.in_(ids))
                .values(is_enabled=is_enabled)
            )
            result = await self.session.execute(stmt)
            updated_count = result.rowcount

            logger.info(
                f"批量{'启用' if is_enabled else '禁用'}提示词模板完成: "
                f"更新了 {updated_count} 个模板"
            )

            return {
                "updated_count": updated_count,
                "message": f"成功更新 {updated_count} 个模板"
            }

        except Exception as e:
            logger.error(f"批量{'启用' if is_enabled else '禁用'}提示词模板失败: {str(e)}")
            raise

    def _to_info(self, template: PromptTemplate) -> PromptTemplateInfo:
        """
        将 ORM 模型转换为响应模型

        Args:
            template: PromptTemplate ORM 模型

        Returns:
            PromptTemplateInfo: 响应模型
        """
        # 获取类型名称和语言名称
        template_type_name = TEMPLATE_TYPE_CHOICES.get(template.template_type)
        language_name = LANGUAGE_CHOICES.get(template.language)

        return PromptTemplateInfo(
            id=template.id,
            template_code=template.template_code,
            template_name=template.template_name,
            template_type=template.template_type,
            language=template.language,
            version=template.version,
            system_prompt=template.system_prompt,
            user_prompt_template=template.user_prompt_template,
            variables=template.variables,
            example_input=template.example_input,
            example_output=template.example_output,
            is_default=template.is_default,
            is_system=template.is_system,
            description=template.description,
            is_enabled=template.is_enabled,
            created_at=template.created_at,
            updated_at=template.updated_at,
            template_type_name=template_type_name,
            language_name=language_name
        )

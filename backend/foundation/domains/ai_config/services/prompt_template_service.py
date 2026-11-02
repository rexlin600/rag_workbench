"""
提示词模板管理服务层
提供提示词模板的查询、详情、新增、编辑、删除、启用/禁用等功能
"""

import logging
from typing import Any

from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.prompt_template import PromptTemplate
from foundation.domains.ai_config.schemas.dto.prompt_template_dto import (
    LANGUAGE_CHOICES,
    TEMPLATE_TYPE_CHOICES,
)
from foundation.domains.ai_config.schemas.req.prompt_template_req import (
    PromptTemplateCreate,
    PromptTemplateQuery,
    PromptTemplateUpdate,
)
from foundation.domains.ai_config.schemas.resp.prompt_template_resp import (
    PromptTemplateInfo,
    PromptTemplateListResponse,
    PromptTemplatePagination,
)
from foundation.domains.qa.services.qa_config_resolver import invalidate_qa_config_cache
from foundation.services.base_service import BaseService

logger = logging.getLogger(__name__)


class PromptTemplateManageService(BaseService):
    """提示词模板管理服务层"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    @staticmethod
    def _invalidate_runtime_caches() -> None:
        """问答运行时缓存了模板内容，变更后需失效，避免 TTL 内读到旧提示词。"""
        invalidate_qa_config_cache()

    async def list_templates(
        self,
        page: int = 1,
        page_size: int = 20,
        query: PromptTemplateQuery | None = None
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

            stmt = select(PromptTemplate)
            stmt = self.filter_not_deleted(stmt, PromptTemplate)

            if conditions:
                stmt = stmt.where(and_(*conditions))

            if query and query.sort_by:
                valid_sort_fields = {
                    'template_type': PromptTemplate.template_type,
                    'template_name': PromptTemplate.template_name,
                    'created_at': PromptTemplate.created_at,
                    'updated_at': PromptTemplate.updated_at,
                    'id': PromptTemplate.id,
                }

                if query.sort_by in valid_sort_fields:
                    sort_field = valid_sort_fields[query.sort_by]
                    if query.sort_order and query.sort_order.lower() == 'desc':
                        stmt = stmt.order_by(sort_field.desc())
                    else:
                        stmt = stmt.order_by(sort_field.asc())
                else:
                    stmt = stmt.order_by(PromptTemplate.updated_at.desc())
            else:
                stmt = stmt.order_by(PromptTemplate.updated_at.desc())

            count_stmt = select(func.count()).select_from(stmt.subquery())
            total_result = await self.session.execute(count_stmt)
            total = total_result.scalar()

            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            stmt = stmt.offset((page - 1) * page_size).limit(page_size)
            result = await self.session.execute(stmt)
            templates = result.scalars().all()

            items = [self._to_info(template) for template in templates]

            pagination = PromptTemplatePagination(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages
            )

            return PromptTemplateListResponse(items=items, pagination=pagination)

        except Exception as e:
            logger.error("[AI配置] 查询提示词模板列表失败 错误=%s", e)
            raise

    async def get_template(self, template_id: int) -> PromptTemplateInfo | None:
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
            logger.error("[AI配置] 获取提示词模板详情失败 ID=%s 错误=%s", template_id, e)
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

            template = PromptTemplate(**data.model_dump())
            self.session.add(template)
            await self.session.flush()
            await self.session.refresh(template)

            self._invalidate_runtime_caches()
            return self._to_info(template)

        except ValueError:
            raise
        except Exception as e:
            logger.error("[AI配置] 创建提示词模板失败 错误=%s", e)
            raise

    async def update_template(
        self,
        template_id: int,
        data: PromptTemplateUpdate
    ) -> PromptTemplateInfo | None:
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
            stmt = select(PromptTemplate).where(PromptTemplate.id == template_id)
            result = await self.session.execute(stmt)
            template = result.scalar_one_or_none()

            if not template:
                return None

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

            update_data = data.model_dump(exclude_unset=True)
            for field, value in update_data.items():
                setattr(template, field, value)

            await self.session.flush()
            await self.session.refresh(template)

            self._invalidate_runtime_caches()
            return self._to_info(template)

        except ValueError:
            raise
        except Exception as e:
            logger.error("[AI配置] 更新提示词模板失败 ID=%s 错误=%s", template_id, e)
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
            stmt = select(PromptTemplate).where(PromptTemplate.id == template_id)
            result = await self.session.execute(stmt)
            template = result.scalar_one_or_none()

            if not template:
                return False

            await self.session.delete(template)
            await self.session.flush()

            self._invalidate_runtime_caches()
            return True

        except ValueError:
            raise
        except Exception as e:
            logger.error("[AI配置] 删除提示词模板失败 ID=%s 错误=%s", template_id, e)
            raise

    async def toggle_template(self, template_id: int, is_enabled: bool) -> PromptTemplateInfo | None:
        """
        启用/禁用提示词模板

        Args:
            template_id: 模板ID
            is_enabled: 是否启用

        Returns:
            PromptTemplateInfo: 更新后的模板信息，不存在时返回 None
        """
        try:
            stmt = select(PromptTemplate).where(PromptTemplate.id == template_id)
            result = await self.session.execute(stmt)
            template = result.scalar_one_or_none()

            if not template:
                return None

            template.is_enabled = is_enabled
            await self.session.flush()
            await self.session.refresh(template)

            self._invalidate_runtime_caches()
            return self._to_info(template)

        except Exception as e:
            logger.error("[AI配置] %s提示词模板失败 ID=%s 错误=%s", '启用' if is_enabled else '禁用', template_id, e)
            raise

    async def batch_delete_templates(self, ids: list[int]) -> dict[str, Any]:
        """
        批量删除提示词模板

        Args:
            ids: 模板ID列表

        Returns:
            dict: 包含成功和失败信息的字典
        """
        success_count = 0

        try:
            stmt = select(PromptTemplate).where(PromptTemplate.id.in_(ids))
            result = await self.session.execute(stmt)
            templates = result.scalars().all()

            for template in templates:
                await self.session.delete(template)
                success_count += 1

            await self.session.flush()

            self._invalidate_runtime_caches()
            return {
                "success_count": success_count,
                "failed_count": 0,
                "failed_ids": [],
                "message": f"成功删除 {success_count} 个模板"
            }

        except Exception as e:
            logger.error("[AI配置] 批量删除提示词模板失败 错误=%s", e)
            raise

    async def batch_toggle_templates(self, ids: list[int], is_enabled: bool) -> dict[str, Any]:
        """
        批量启用/禁用提示词模板

        Args:
            ids: 模板ID列表
            is_enabled: 是否启用

        Returns:
            dict: 包含更新数量的字典
        """
        try:
            stmt = (
                update(PromptTemplate)
                .where(PromptTemplate.id.in_(ids))
                .values(is_enabled=is_enabled)
            )
            result = await self.session.execute(stmt)
            updated_count = result.rowcount

            self._invalidate_runtime_caches()
            return {
                "updated_count": updated_count,
                "message": f"成功更新 {updated_count} 个模板"
            }

        except Exception as e:
            logger.error("[AI配置] 批量%s提示词模板失败 错误=%s", '启用' if is_enabled else '禁用', e)
            raise

    def _to_info(self, template: PromptTemplate) -> PromptTemplateInfo:
        """
        将 ORM 模型转换为响应模型

        Args:
            template: PromptTemplate ORM 模型

        Returns:
            PromptTemplateInfo: 响应模型
        """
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
            description=template.description,
            is_enabled=template.is_enabled,
            created_at=template.created_at,
            updated_at=template.updated_at,
            template_type_name=template_type_name,
            language_name=language_name
        )

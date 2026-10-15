"""VectorDatabase CRUD 服务。

实体持久化委托给 ``VectorDatabaseRepository``。
"""

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.repository.vector_database import (
    VectorDatabaseRepository,
)
from foundation.domains.ai_config.services.credential_binding import (
    validate_credential_binding,
)
from foundation.domains.ai_config.vector_store_registry.catalog import (
    get_vector_store_catalog_service,
)

logger = logging.getLogger(__name__)


class SensitiveParameterError(ValueError):
    """parameters 携带敏感明文（账号/密码、API Key），拒绝保存（Web 层映射 4xx）。"""


def _reject_sensitive_parameters(data: dict[str, Any]) -> None:
    """敏感字段（账号/密码、API Key）不允许明文落 parameters，必须绑定凭据。

    类型目录 ``sensitive=true`` 的字段是唯一切分依据；命中即拒绝保存，
    提示口径与前端一致（先到凭据库建档，再回配置绑定）。
    """
    parameters = data.get("parameters")
    if not isinstance(parameters, list):
        return
    catalog = get_vector_store_catalog_service()
    entry = catalog.get_type(str(data.get("provider") or "")) or catalog.get_type(
        str(data.get("vector_db_name") or "")
    )
    if entry is None:
        return
    sensitive_names = catalog.sensitive_field_names(entry["type"])
    for param in parameters:
        if not isinstance(param, dict) or param.get("name") not in sensitive_names:
            continue
        if param.get("value") not in (None, ""):
            raise SensitiveParameterError(
                f"参数「{param.get('name')}」属于敏感信息，不允许明文保存："
                "请先到「凭据库」为该厂商建档（账号/密码成对录入），"
                "再在本配置中绑定该凭据"
            )


class VectorDatabaseCRUDService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = VectorDatabaseRepository(session)

    async def list_all(
        self, provider: str | None = None, page: int = 1, page_size: int = 20
    ) -> dict[str, Any]:
        return await self.repo.list_page(provider, page, page_size)

    async def get_by_id(self, db_id: int) -> VectorDatabase | None:
        return await self.repo.get_by_id(db_id)

    async def get_by_provider_and_name(
        self, provider: str, vector_db_name: str
    ) -> VectorDatabase | None:
        return await self.repo.get_by_provider_and_name(provider, vector_db_name)

    async def get_any_by_provider_and_name(
        self, provider: str, vector_db_name: str
    ) -> VectorDatabase | None:
        return await self.repo.get_any_by_provider_and_name(provider, vector_db_name)

    async def resurrect(self, db_id: int, data: dict[str, Any]) -> VectorDatabase:
        db = await self.repo.get_by_id(db_id, include_deleted=True)
        if db is None:
            raise ValueError(f"向量数据库配置不存在: id={db_id}")
        _reject_sensitive_parameters(data)
        await validate_credential_binding(
            self.session, "vector", data.get("credential_id"), data.get("provider")
        )
        return await self.repo.resurrect(db, data)

    async def create(self, data: dict[str, Any]) -> VectorDatabase:
        _reject_sensitive_parameters(data)
        await validate_credential_binding(
            self.session, "vector", data.get("credential_id"), data.get("provider")
        )
        return await self.repo.add(VectorDatabase(**data))

    async def update(self, db_id: int, data: dict[str, Any]) -> VectorDatabase | None:
        db = await self.repo.get_by_id(db_id)
        if not db:
            return None
        _reject_sensitive_parameters(data)
        await validate_credential_binding(
            self.session,
            "vector",
            data.get("credential_id", db.credential_id),
            data.get("provider", db.provider),
        )
        return await self.repo.update_fields(db, data)

    async def toggle_enable(self, db_id: int, enable: bool) -> VectorDatabase | None:
        db = await self.repo.get_by_id(db_id)
        if not db:
            return None
        db.enable = enable
        return await self.repo.save(db)

    async def soft_delete(self, db_id: int) -> bool:
        db = await self.repo.get_by_id(db_id)
        if not db:
            return False
        return await self.repo.soft_delete(db)

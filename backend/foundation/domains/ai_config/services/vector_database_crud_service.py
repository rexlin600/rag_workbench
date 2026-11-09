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


class ParameterSchemaError(ValueError):
    """parameters 与类型目录字段 schema 不符（类型不可解析/枚举外取值/数值越界），Web 层映射 4xx。"""


_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off", ""}


def _coerce_schema_value(name: str, field: dict[str, Any], value: Any) -> Any:
    """按字段 schema 归一并校验单个参数值（number 归一为数值、boolean 归一为布尔、enum 校验、min/max 边界）。

    前端表单以字符串收集，落库前统一归一为 schema 声明的类型；
    未声明 schema 的键（存量 role 等历史参数）原样透传，不做拦截。
    """
    if value is None or value == "":
        return value
    ftype = str(field.get("type") or "text")
    if ftype == "number":
        if isinstance(value, bool):
            raise ParameterSchemaError(f"参数「{name}」应为数值")
        if isinstance(value, (int, float)):
            num: int | float = value
        else:
            text = str(value).strip()
            try:
                num = int(text)
            except ValueError:
                try:
                    num = float(text)
                except ValueError:
                    raise ParameterSchemaError(
                        f"参数「{name}」应为数值，收到：{value!r}"
                    ) from None
        min_v, max_v = field.get("min"), field.get("max")
        if min_v is not None and num < min_v:
            raise ParameterSchemaError(f"参数「{name}」不能小于 {min_v}，收到：{num}")
        if max_v is not None and num > max_v:
            raise ParameterSchemaError(f"参数「{name}」不能大于 {max_v}，收到：{num}")
        value = num
    elif ftype == "boolean":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in _TRUTHY:
            return True
        if text in _FALSY:
            return False
        raise ParameterSchemaError(f"参数「{name}」应为布尔值，收到：{value!r}")
    enum = field.get("enum")
    if enum and str(value) not in {str(e) for e in enum}:
        raise ParameterSchemaError(
            f"参数「{name}」取值需为 {' / '.join(str(e) for e in enum)}，收到：{value!r}"
        )
    return value


def _normalize_parameters(data: dict[str, Any]) -> None:
    """按类型目录字段 schema 就地归一 parameters 值（类型归一 + 防御性校验）。

    目录 docstring 承诺的「防御性校验」落点：字段存在时按 type/enum/min/max
    校验并归一（字符串 "19530" → 19530、"true" → True）；required 不在此强校验，
    由前端表单把关（连接测试与建集合链路各自容忍缺省）。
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
    schema: dict[str, dict[str, Any]] = {}
    for group in ("connection_fields", "index_fields"):
        for field in entry.get(group) or []:
            if isinstance(field, dict) and field.get("name"):
                schema[str(field["name"])] = field
    for param in parameters:
        if not isinstance(param, dict) or "value" not in param:
            continue
        field = schema.get(str(param.get("name") or ""))
        if field is None:
            continue
        param["value"] = _coerce_schema_value(str(param.get("name")), field, param["value"])


def _synchronize_instance_metadata(data: dict[str, Any]) -> None:
    """从类型目录派生实例的运行时元数据。

    ``provider`` / ``vector_db_name`` 是旧接口中对外暴露的标识，不能再让
    ``engine_type`` 保留 ORM 的历史默认值。否则一个 PostgreSQL（pgvector）
    实例会被误当作 Milvus，监控页也会据此探测错误的服务。

    连接地址同样由实例记录保存；这里把非敏感连接字段投影到
    ``connection_config``，避免运行时回退到环境变量或表单展示字段。
    """
    catalog = get_vector_store_catalog_service()
    entry = catalog.get_type(str(data.get("provider") or "")) or catalog.get_type(
        str(data.get("vector_db_name") or "")
    )
    if entry is None:
        return

    data["engine_type"] = str(entry.get("engine") or entry["type"])
    data["enabled"] = bool(data.get("enable", data.get("enabled", True)))
    # hybrid_support 以类型目录声明为单一事实来源（KB 能力位与检索稀疏开关
    # 均读实例行；由客户端上报曾导致 Milvus 被登记为 none、问答侧 KB 被过滤）
    data["hybrid_support"] = str(entry.get("hybrid_support") or "none")

    parameters = data.get("parameters")
    if not isinstance(parameters, list):
        return
    connection_names = {
        str(field.get("name"))
        for field in entry.get("connection_fields") or []
        if isinstance(field, dict) and field.get("name")
    }
    data["connection_config"] = {
        str(item["name"]): item["value"]
        for item in parameters
        if isinstance(item, dict)
        and item.get("name") in connection_names
        and item.get("value") not in (None, "")
    }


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
        _normalize_parameters(data)
        _synchronize_instance_metadata(data)
        await validate_credential_binding(
            self.session, "vector", data.get("credential_id"), data.get("provider")
        )
        return await self.repo.resurrect(db, data)

    async def create(self, data: dict[str, Any]) -> VectorDatabase:
        _reject_sensitive_parameters(data)
        _normalize_parameters(data)
        _synchronize_instance_metadata(data)
        await validate_credential_binding(
            self.session, "vector", data.get("credential_id"), data.get("provider")
        )
        return await self.repo.add(VectorDatabase(**data))

    async def update(self, db_id: int, data: dict[str, Any]) -> VectorDatabase | None:
        db = await self.repo.get_by_id(db_id)
        if not db:
            return None
        _reject_sensitive_parameters(data)
        _normalize_parameters(data)
        _synchronize_instance_metadata(data)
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
        # ``enabled`` 是资源绑定与系统健康探测使用的状态字段；
        # 与旧接口的 ``enable`` 保持单一事实来源。
        db.enabled = enable
        return await self.repo.save(db)

    async def soft_delete(self, db_id: int) -> bool:
        db = await self.repo.get_by_id(db_id)
        if not db:
            return False
        return await self.repo.soft_delete(db)

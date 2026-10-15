"""文件存储实例 CRUD 服务（ai_file_storages · 数据与扩展/数据存储）。

敏感参数切分：connection_config 中出现类型目录标记 ``sensitive`` 的字段
（AccessKey/SecretKey/API Key）一律剥离，敏感参数经 ``credential_id``
托管到凭据库；内置本地磁盘实例不可删除。
"""

import logging
from typing import Any

from foundation.domains.ai_config.file_storage_registry.catalog import (
    get_file_storage_catalog_service,
)
from foundation.domains.ai_config.file_storage_registry.probes import (
    test_file_storage_connection,
)
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.repository.file_storage import (
    FileStorageRepository,
)

logger = logging.getLogger(__name__)


class FileStorageCRUDService:
    def __init__(self, session):
        self.session = session
        self.repo = FileStorageRepository(session)

    @staticmethod
    def _strip_sensitive(storage_type: str | None, connection_config: dict[str, Any]) -> dict[str, Any]:
        """防御性剥离目录标记 sensitive 的字段（敏感参数只准走凭据库）。"""
        sensitive = get_file_storage_catalog_service().sensitive_field_names(storage_type)
        return {k: v for k, v in (connection_config or {}).items() if k not in sensitive}

    async def list_all(self, storage_type: str | None = None) -> list[FileStorage]:
        return await self.repo.list_by_type(storage_type)

    async def get_by_id(self, storage_id: int) -> FileStorage | None:
        return await self.repo.get_by_id(storage_id)

    async def create(self, data: dict[str, Any]) -> FileStorage:
        catalog = get_file_storage_catalog_service()
        storage_type = (data.get("storage_type") or "").strip().lower()
        if catalog.get_type(storage_type) is None:
            raise ValueError(f"不支持的文件存储类型: {storage_type}，请从类型目录选择")
        data["storage_type"] = storage_type
        data["connection_config"] = self._strip_sensitive(
            storage_type, data.get("connection_config")
        )
        row = FileStorage(**data)
        return await self.repo.add(row)

    async def update(self, storage_id: int, data: dict[str, Any]) -> FileStorage | None:
        row = await self.repo.get_by_id(storage_id)
        if not row:
            return None
        if data.get("storage_type"):
            catalog = get_file_storage_catalog_service()
            storage_type = str(data["storage_type"]).strip().lower()
            if catalog.get_type(storage_type) is None:
                raise ValueError(f"不支持的文件存储类型: {storage_type}，请从类型目录选择")
            data["storage_type"] = storage_type
        if "connection_config" in data:
            data["connection_config"] = self._strip_sensitive(
                data.get("storage_type") or row.storage_type, data.get("connection_config")
            )
        if row.is_builtin:
            # 内置本地磁盘实例：类型/名称/内置标识不可改
            data.pop("storage_type", None)
            data.pop("storage_name", None)
            data.pop("is_builtin", None)
        for key, value in data.items():
            if value is not None and hasattr(row, key):
                setattr(row, key, value)
        return await self.repo.save(row)

    async def toggle_enable(self, storage_id: int, enabled: bool) -> FileStorage | None:
        row = await self.repo.get_by_id(storage_id)
        if not row:
            return None
        row.enabled = enabled
        return await self.repo.save(row)

    async def soft_delete(self, storage_id: int) -> bool:
        row = await self.repo.get_by_id(storage_id)
        if not row:
            return False
        if row.is_builtin:
            raise ValueError("内置文件存储实例（本地磁盘）不可删除")
        return await self.repo.soft_delete(row)

    async def test_connection(self, storage_id: int) -> dict[str, Any]:
        row = await self.repo.get_by_id(storage_id)
        if not row:
            return {"ok": False, "message": "存储实例不存在"}
        params = self._merged_probe_params(row)
        import time

        started = time.perf_counter()
        ok, message = test_file_storage_connection(row.storage_type, params)
        return {
            "ok": ok,
            "message": message,
            "latency_ms": int((time.perf_counter() - started) * 1000),
        }

    @staticmethod
    def _credential_params(credential_id: int | None) -> dict[str, Any]:
        """凭据库解析敏感参数（api_key/access_key/secret_key/username/password）。"""
        if not credential_id:
            return {}
        from foundation.engine.provider.credentials import resolve_runtime_credential

        cred = resolve_runtime_credential({"credential_id": credential_id}) or {}
        return {
            key: cred[key]
            for key in ("api_key", "access_key", "secret_key", "username", "password")
            if cred.get(key)
        }

    def _merged_probe_params(self, row: FileStorage) -> dict[str, Any]:
        """connection_config + 凭据库敏感参数合并（凭据优先，探针不落明文日志）。"""
        params: dict[str, Any] = dict(row.connection_config or {})
        params.update(self._credential_params(row.credential_id))
        return params

    def test_connection_params(
        self, storage_type: str, connection_config: dict[str, Any], credential_id: int | None
    ) -> dict[str, Any]:
        """表单未保存场景：请求参数剥离敏感键后 + 凭据库敏感参数合并探测。

        请求体不允许出现明文密钥（与 vector/stores connection-tests 同口径）；
        敏感参数只经 credential_id 由服务端解密注入，探针内存使用、不落日志。
        """
        merged = self._strip_sensitive(storage_type, connection_config)
        merged.update(self._credential_params(credential_id))
        return merged

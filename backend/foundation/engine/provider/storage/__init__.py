"""存储驱动注册表：``storage_type`` → ``StorageDriver`` 实现。

engine 层只认注册代码与连接配置；域层（pipeline 存储 facade）负责
按 ``ai_file_storages.storage_type`` 取驱动、合并凭据库解析出的敏感
参数后构造实例。未注册/未 runtime_ready 的类型（s3/oss/cos 后续
注册；kodo 已从支持范围剔除）在此直接报错，不做环境变量 fallback。
"""

from __future__ import annotations

from foundation.engine.provider.storage.base import (
    ObjectStat,
    StorageDriver,
    StorageKeyError,
    validate_object_key,
)
from foundation.engine.provider.storage.local_driver import LocalStorageDriver
from foundation.engine.provider.storage.minio_driver import MinioStorageDriver

_DRIVERS: dict[str, type[StorageDriver]] = {
    LocalStorageDriver.storage_type: LocalStorageDriver,
    MinioStorageDriver.storage_type: MinioStorageDriver,
}


def register_storage_driver(driver_cls: type[StorageDriver]) -> None:
    """注册驱动实现（OSS/S3/COS/Kodo 等后续经此扩展）。"""
    if not driver_cls.storage_type:
        raise ValueError("驱动必须声明非空 storage_type")
    _DRIVERS[driver_cls.storage_type] = driver_cls


def supported_storage_types() -> tuple[str, ...]:
    return tuple(sorted(_DRIVERS))


def build_storage_driver(
    storage_type: str, storage_instance_id: int, connection_config: dict | None = None
) -> StorageDriver:
    driver_cls = _DRIVERS.get(storage_type)
    if driver_cls is None:
        raise ValueError(
            f"存储类型未接入运行时驱动: {storage_type!r}（已支持: {', '.join(supported_storage_types())}）"
        )
    return driver_cls(storage_instance_id, connection_config)


__all__ = [
    "ObjectStat",
    "StorageDriver",
    "StorageKeyError",
    "validate_object_key",
    "LocalStorageDriver",
    "MinioStorageDriver",
    "register_storage_driver",
    "supported_storage_types",
    "build_storage_driver",
]

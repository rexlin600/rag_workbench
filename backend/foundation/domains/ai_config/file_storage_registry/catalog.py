"""文件存储类型目录。

与 ``vector_store_registry`` 同构：每个存储类型带 ``connection_fields``
字段 schema（name/type/required/sensitive/default/description），
前端据此动态渲染注册表单，后端用作防御性校验。

敏感字段口径：``sensitive=true`` 的字段（AccessKey/SecretKey/API Key）不
落 ``ai_file_storages.connection_config``，统一经 ``credential_id`` 托管到
凭据库（AES-GCM 加密）；endpoint/bucket/root_path 等为部署配置，保持明文。

同一类型可注册多个实例（多桶 / 本地盘 + 对象存储并存），
实例级唯一性由 ``ai_file_storages`` 的部分唯一索引保证。
"""

from __future__ import annotations

import threading
from typing import Any

# 内置默认文件存储的保留标识（ai_file_storages 的 storage_type / storage_name）
# 方案 §2：安装时幂等创建 local-default 实例（名称「本地存储」），用于新 KB 预填
BUILTIN_LOCAL_TYPE = "local"
BUILTIN_LOCAL_NAME = "local-default"
# 历史内置实例名（存量行迁移来源，仅用于识别与改名，不用于新建）
LEGACY_BUILTIN_LOCAL_NAME = "本地磁盘"

_FIELD_DEFAULTS = {
    "type": "string",
    "required": False,
    "sensitive": False,
}


def _field(name: str, **kw: Any) -> dict[str, Any]:
    """字段 schema 与缺省值定义。"""
    field = {"name": name, **_FIELD_DEFAULTS}
    field.update(kw)
    return field


def _registry_types() -> list[dict[str, Any]]:
    return [
        {
            "type": "local",
            "display_name": "本地磁盘",
            "builtin": True,
            "runtime_ready": True,
            "description": "本机文件系统存储（默认实例指向服务运行数据目录，"
                           "上传的原文档/图片直接落盘，无需外部依赖）。",
            "connection_fields": [
                _field("root_path", required=False,
                       description="存储根目录（留空使用服务运行数据目录）"),
            ],
        },
        {
            "type": "minio",
            "display_name": "MinIO",
            "builtin": False,
            "runtime_ready": True,
            "description": "MinIO / S3 兼容对象存储（自建文档/图片桶的常用选择）。",
            "connection_fields": [
                _field("endpoint", required=True, default="http://127.0.0.1:9000",
                       description="服务接入点地址"),
                _field("bucket", required=True, description="桶名"),
                _field("access_key", required=False, sensitive=True,
                       description="AccessKey（托管凭据库）"),
                _field("secret_key", required=False, sensitive=True,
                       description="SecretKey（托管凭据库）"),
                _field("secure", type="boolean", required=False, default=True,
                       description="是否使用 TLS"),
                _field("region", required=False, description="区域（S3 兼容网关可留空）"),
            ],
        },
        {
            "type": "s3",
            "display_name": "Amazon S3",
            "builtin": False,
            "runtime_ready": False,
            "description": "AWS S3 对象存储。",
            "connection_fields": [
                _field("endpoint", required=False,
                       description="接入点（留空使用 AWS 默认端点）"),
                _field("bucket", required=True, description="桶名"),
                _field("region", required=False, default="us-east-1", description="区域"),
                _field("access_key", required=False, sensitive=True,
                       description="AccessKey ID（托管凭据库）"),
                _field("secret_key", required=False, sensitive=True,
                       description="Secret Access Key（托管凭据库）"),
            ],
        },
        {
            "type": "oss",
            "display_name": "阿里云 OSS",
            "builtin": False,
            "runtime_ready": False,
            "description": "阿里云对象存储 OSS。",
            "connection_fields": [
                _field("endpoint", required=True,
                       default="https://oss-cn-hangzhou.aliyuncs.com",
                       description="Endpoint"),
                _field("bucket", required=True, description="Bucket"),
                _field("access_key", required=False, sensitive=True,
                       description="AccessKey ID（托管凭据库）"),
                _field("secret_key", required=False, sensitive=True,
                       description="AccessKey Secret（托管凭据库）"),
            ],
        },
        {
            "type": "cos",
            "display_name": "腾讯云 COS",
            "builtin": False,
            "runtime_ready": False,
            "description": "腾讯云对象存储 COS。",
            "connection_fields": [
                _field("region", required=True, default="ap-guangzhou",
                       description="地域（如 ap-guangzhou）"),
                _field("bucket", required=True, description="存储桶名称"),
                _field("access_key", required=False, sensitive=True,
                       description="SecretId（托管凭据库）"),
                _field("secret_key", required=False, sensitive=True,
                       description="SecretKey（托管凭据库）"),
            ],
        },
        {
            "type": "kodo",
            "display_name": "七牛云 Kodo",
            "builtin": False,
            "runtime_ready": False,
            "description": "七牛云对象存储 Kodo。",
            "connection_fields": [
                _field("bucket", required=True, description="存储空间名称"),
                _field("endpoint", required=False,
                       default="https://upload.qiniup.com",
                       description="上传接入点"),
                _field("access_key", required=False, sensitive=True,
                       description="AccessKey（托管凭据库）"),
                _field("secret_key", required=False, sensitive=True,
                       description="SecretKey（托管凭据库）"),
            ],
        },
    ]


class FileStorageCatalogService:
    """文件存储类型目录（进程内单例，数据为常量）。"""

    def __init__(self) -> None:
        self._types: list[dict[str, Any]] = _registry_types()
        self._by_type: dict[str, dict[str, Any]] = {t["type"]: t for t in self._types}

    def list_types(self) -> list[dict[str, Any]]:
        """类型清单（内置本地磁盘在前）。"""
        return [dict(t) for t in self._types]

    def get_type(self, type_name: str | None) -> dict[str, Any] | None:
        if not type_name:
            return None
        return self._by_type.get(type_name.strip().lower())

    def is_builtin_identity(self, storage_type: str, storage_name: str) -> bool:
        """是否内置本地存储的保留标识（不可删除）。"""
        return (
            (storage_type or "").strip().lower() == BUILTIN_LOCAL_TYPE
            and (storage_name or "").strip() == BUILTIN_LOCAL_NAME
        )

    def sensitive_field_names(self, type_name: str | None) -> set[str]:
        """该类型标记 ``sensitive`` 的字段名集合。

        敏感字段（AccessKey/SecretKey/API Key）不允许明文落
        ``connection_config``，只准经 ``credential_id`` 托管到凭据库。
        """
        entry = self.get_type(type_name)
        if not entry:
            return set()
        return {
            str(field["name"])
            for field in entry.get("connection_fields") or []
            if isinstance(field, dict) and field.get("sensitive") and field.get("name")
        }


_SERVICE: FileStorageCatalogService | None = None
_LOCK = threading.Lock()


def get_file_storage_catalog_service() -> FileStorageCatalogService:
    global _SERVICE
    with _LOCK:
        if _SERVICE is None:
            _SERVICE = FileStorageCatalogService()
        return _SERVICE

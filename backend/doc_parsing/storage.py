"""解析文档对象存储客户端（档 B：storage_key ↔ MinIO）。

档 A（本机/共享卷）不启用——download_to_temp 在未配置 MinIO 时抛错，
gRPC 层转 INVALID_ARGUMENT。

连接配置主源是「数据与扩展 → 数据存储 → 文件存储」注册表
（ai_file_storages，storage_type=minio）：endpoint/bucket/secure 为部署
配置存 connection_config，AccessKey/SecretKey 经 credential_id 托管凭据库
运行时解密——与厂商 API Key 同一口径，env 不承载存储连接。档 B 的
storage_key 契约未携带实例归属，要求启用的 minio 实例恰好一个；桶按需
自动创建。
"""

from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_UPLOAD_CHUNK = 1024 * 1024


class StorageNotConfigured(RuntimeError):
    """对象存储未配置（无可用 MinIO 注册实例，或档 A 部署形态）。"""


def _resolve_minio_target() -> dict:
    """注册表解析唯一启用的 minio 实例 → 连接配置（含凭据库敏感参数合并）。"""
    from sqlalchemy import select

    from foundation.domains.ai_config.models.file_storage import FileStorage
    from foundation.infra.database import get_sync_db

    session = get_sync_db()
    try:
        rows = (
            session.scalars(
                select(FileStorage).where(
                    FileStorage.storage_type == "minio",
                    FileStorage.enabled.is_(True),
                    FileStorage.deleted_flag.is_(False),
                )
            )
            .all()
        )
    finally:
        session.close()

    if not rows:
        raise StorageNotConfigured(
            "未注册启用的 MinIO 文件存储实例：请在「数据与扩展 → 数据存储 → "
            "文件存储」注册（档 B storage_key 的唯一来源）"
        )
    if len(rows) > 1:
        names = "、".join(sorted(row.storage_name for row in rows))
        raise StorageNotConfigured(
            f"启用的 MinIO 实例不唯一（{names}）：档 B storage_key 未携带实例"
            "归属，请仅保留一个启用实例"
        )

    row = rows[0]
    config = dict(row.connection_config or {})
    if not str(config.get("bucket") or "").strip():
        raise StorageNotConfigured(f"MinIO 实例 {row.storage_name!r} 未配置 bucket")
    if row.credential_id:
        from foundation.engine.provider.credentials import resolve_runtime_credential

        cred = resolve_runtime_credential(row) or {}
        for key in ("access_key", "secret_key", "api_key", "username", "password"):
            if cred.get(key):
                config[key] = cred[key]
    return config


def _minio_cls():
    try:
        from minio import Minio
    except ImportError as exc:  # 档 A 可不装 minio
        raise StorageNotConfigured("minio SDK 未安装（档 A 形态不支持 storage_key）") from exc
    return Minio


def _build_client(config: dict):
    endpoint = str(config.get("endpoint") or "").strip()
    parsed = urlparse(endpoint if "://" in endpoint else f"//{endpoint}")
    # 注册表 secure 字段优先；未声明时按 endpoint scheme 推导（本地 MinIO 常为 http）
    secure = (
        bool(config["secure"]) if "secure" in config
        else parsed.scheme == "https"
    )
    return _minio_cls()(
        parsed.netloc,
        access_key=str(config.get("access_key") or ""),
        secret_key=str(config.get("secret_key") or ""),
        secure=secure,
    )


def _ensure_bucket(client, bucket: str) -> str:
    """桶不存在时自动创建（注册实例未预建桶时的兜底）。"""
    if not client.bucket_exists(bucket):
        logger.info("[storage] 桶不存在，自动创建 bucket=%s", bucket)
        client.make_bucket(bucket)
    return bucket


def download_to_temp(storage_key: str) -> str:
    """对象存储键 → 本地临时文件路径（调用方用毕自清理）。"""
    if not storage_key:
        raise ValueError("storage_key 不能为空")
    config = _resolve_minio_target()
    client = _build_client(config)
    bucket = _ensure_bucket(client, str(config.get("bucket") or ""))
    target = Path(tempfile.gettempdir()) / f"doc_parsing_{abs(hash(storage_key))}_{Path(storage_key).name}"
    logger.info("[storage] 下载对象 bucket=%s key=%s → %s", bucket, storage_key, target)
    client.fget_object(bucket, storage_key, str(target))
    return str(target)


def upload_file(local_path: str, storage_key: str | None = None) -> str:
    """本地文件 → 对象存储（解析产物归档用），返回 storage_key。"""
    config = _resolve_minio_target()
    client = _build_client(config)
    bucket = _ensure_bucket(client, str(config.get("bucket") or ""))
    key = storage_key or Path(local_path).name
    client.fput_object(bucket, key, local_path)
    return key

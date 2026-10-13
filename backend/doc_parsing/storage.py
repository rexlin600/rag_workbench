"""解析文档对象存储客户端（档 B：storage_key ↔ MinIO）。

档 A（本机/共享卷）不启用——download_to_temp 在未配置 MinIO 时抛错，
gRPC 层转 INVALID_ARGUMENT。连接参数来自环境变量（Wave2 settings.parsing
段就绪后切换），桶按需自动创建。
"""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_ENDPOINT = "http://127.0.0.1:9000"
DEFAULT_BUCKET = "ragwb-documents"


class StorageNotConfigured(RuntimeError):
    """对象存储未配置（档 A 部署形态，storage_key 来源不可用）。"""


def _minio_client():
    endpoint = os.getenv("PARSING__STORAGE_ENDPOINT", DEFAULT_ENDPOINT)
    access_key = os.getenv("PARSING__STORAGE_ACCESS_KEY", "minioadmin")
    secret_key = os.getenv("PARSING__STORAGE_SECRET_KEY", "minioadmin")
    try:
        from minio import Minio
    except ImportError as exc:  # 档 A 可不装 minio
        raise StorageNotConfigured("minio SDK 未安装（档 A 形态不支持 storage_key）") from exc
    return Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=False)


def download_to_temp(storage_key: str) -> str:
    """对象存储键 → 本地临时文件路径（调用方用毕自清理）。"""
    if not storage_key:
        raise ValueError("storage_key 不能为空")
    bucket = os.getenv("PARSING__STORAGE_BUCKET", DEFAULT_BUCKET)
    client = _minio_client()
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
    target = Path(tempfile.gettempdir()) / f"doc_parsing_{abs(hash(storage_key))}_{Path(storage_key).name}"
    logger.info("[storage] 下载对象 bucket=%s key=%s → %s", bucket, storage_key, target)
    client.fget_object(bucket, storage_key, str(target))
    return str(target)


def upload_file(local_path: str, storage_key: str | None = None) -> str:
    """本地文件 → 对象存储（解析产物归档用），返回 storage_key。"""
    bucket = os.getenv("PARSING__STORAGE_BUCKET", DEFAULT_BUCKET)
    client = _minio_client()
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
    key = storage_key or Path(local_path).name
    client.fput_object(bucket, key, local_path)
    return key

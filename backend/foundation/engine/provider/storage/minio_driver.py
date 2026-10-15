"""MinIO / S3 兼容对象存储驱动（storage_type=minio，runtime_ready）。

客户端用 boto3（与 file_storage_registry 探针同一技术栈）。敏感参数
（access_key/secret_key）不落 ``ai_file_storages.connection_config``：
域层注册表在构造驱动前按 ``credential_id`` 从凭据库解析并合并进
connection_config；本驱动只消费已解析的最终配置。
"""

from __future__ import annotations

import asyncio
import io
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import urlparse

from foundation.engine.provider.storage.base import (
    ObjectStat,
    StorageDriver,
    validate_object_key,
)

_CHUNK = 1024 * 1024


def _build_client(config: dict[str, Any]):
    try:
        import boto3
        from botocore.config import Config as BotoConfig
    except ImportError as e:  # pragma: no cover - 部署缺件由安装脚本保证
        raise RuntimeError("boto3 未安装，无法使用 MinIO/S3 存储驱动") from e

    endpoint = str(config.get("endpoint") or "").strip()
    kwargs: dict[str, Any] = {
        "config": BotoConfig(connect_timeout=5, read_timeout=60, retries={"max_attempts": 2}),
    }
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    if config.get("region"):
        kwargs["region_name"] = str(config["region"])
    access_key = config.get("access_key") or None
    secret_key = config.get("secret_key") or None
    if access_key and secret_key:
        kwargs["aws_access_key_id"] = str(access_key)
        kwargs["aws_secret_access_key"] = str(secret_key)
    return boto3.client("s3", **kwargs)


class MinioStorageDriver(StorageDriver):
    storage_type = "minio"
    capabilities = {"stream": True, "copy": True, "delete": True, "presign": True}

    def __init__(self, storage_instance_id: int, connection_config: dict | None = None):
        super().__init__(storage_instance_id, connection_config)
        self.bucket = str(self.connection_config.get("bucket") or "").strip()
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = _build_client(self.connection_config)
        return self._client

    async def put_stream(self, key: str, stream: AsyncIterator[bytes], *, length: int | None = None) -> ObjectStat:
        key = validate_object_key(key)
        buffer = io.BytesIO()
        written = 0
        async for chunk in stream:
            buffer.write(chunk)
            written += len(chunk)
        if length is not None and written != length:
            raise ValueError(f"对象写入长度不符: 期望 {length} 字节，实际 {written}")
        buffer.seek(0)
        await asyncio.to_thread(
            self.client.upload_fileobj, buffer, self.bucket, key
        )
        return ObjectStat(key=key, bytes=written)

    async def open_stream(self, key: str) -> AsyncIterator[bytes]:
        key = validate_object_key(key)

        def _download() -> bytes:
            obj = self.client.get_object(Bucket=self.bucket, Key=key)
            return obj["Body"].read()

        data = await asyncio.to_thread(_download)
        for i in range(0, len(data), _CHUNK):
            yield data[i : i + _CHUNK]

    async def stat(self, key: str) -> ObjectStat | None:
        key = validate_object_key(key)

        def _head() -> int | None:
            try:
                head = self.client.head_object(Bucket=self.bucket, Key=key)
                return int(head["ContentLength"])
            except Exception:
                return None

        size = await asyncio.to_thread(_head)
        if size is None:
            return None
        return ObjectStat(key=key, bytes=size)

    async def delete(self, key: str) -> None:
        key = validate_object_key(key)

        def _delete() -> None:
            self.client.delete_object(Bucket=self.bucket, Key=key)

        await asyncio.to_thread(_delete)

    async def exists(self, key: str) -> bool:
        return await self.stat(key) is not None

    async def copy(self, source_key: str, target_key: str) -> ObjectStat:
        source_key = validate_object_key(source_key)
        target_key = validate_object_key(target_key)
        stat = await self.stat(source_key)
        if stat is None:
            raise FileNotFoundError(f"对象不存在: {source_key!r}")

        def _copy() -> None:
            self.client.copy_object(
                Bucket=self.bucket,
                Key=target_key,
                CopySource={"Bucket": self.bucket, "Key": source_key},
            )

        await asyncio.to_thread(_copy)
        return ObjectStat(key=target_key, bytes=stat.bytes)

    async def presign_get(self, key: str, *, expires_in_seconds: int = 3600) -> str | None:
        key = validate_object_key(key)

        def _presign() -> str:
            return self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=expires_in_seconds,
            )

        return await asyncio.to_thread(_presign)

    def validate_config(self) -> list[str]:
        errors: list[str] = []
        if not self.bucket:
            errors.append("缺少 bucket 配置")
        endpoint = str(self.connection_config.get("endpoint") or "").strip()
        if endpoint:
            parsed = urlparse(endpoint)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                errors.append(f"endpoint 非法: {endpoint!r}")
        if (self.connection_config.get("access_key") is None) != (
            self.connection_config.get("secret_key") is None
        ):
            errors.append("access_key 与 secret_key 必须成对配置")
        return errors

    async def health_check(self) -> dict[str, Any]:
        errors = self.validate_config()
        if errors:
            return {"ok": False, "errors": errors}

        def _probe() -> list[str]:
            try:
                self.client.head_bucket(Bucket=self.bucket)
                return []
            except Exception as e:  # noqa: BLE001 - 探测错误全部上抛为文本
                return [f"桶不可访问（{self.bucket}）: {e}"]

        errors.extend(await asyncio.to_thread(_probe))
        return {"ok": not errors, "errors": errors}

"""文件存储驱动 SPI（Weknora 直配模式 · 方案 §4「存储驱动与切换」）。

``storage_type`` 是驱动注册代码而不是业务判断条件。驱动只接收
``storage_instance_id + object_key + connection_config``，绝不接触 KB
配置 JSON 或环境变量 fallback。本期实现 ``local`` 与 ``minio``；
OSS/S3/COS/Kodo 通过同一 SPI 后续注册。

对象 key 使用逻辑相对路径（``knowledge-bases/{kb_id}/documents/
{document_version_id}/{role}/{sha256}``），``resolve`` 后必须仍在根路径
内：拒绝 ``..`` 段、绝对路径与符号链接逃逸。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any


class StorageKeyError(ValueError):
    """object key 非法（绝对路径/越界/符号链接逃逸）。"""


@dataclass(slots=True)
class ObjectStat:
    """对象元信息（字节与校验和由写入方登记，驱动按需回填）。"""

    key: str
    bytes: int


def validate_object_key(key: str) -> str:
    """校验逻辑相对 object key：非空、无 ``..`` 段、非绝对路径、无盘符。

    返回规整化后的 POSIX 风格 key；非法时抛 ``StorageKeyError``。
    """
    if not key or not key.strip():
        raise StorageKeyError("object key 不能为空")
    key = key.strip()
    if key.startswith("/") or key.startswith("\\"):
        raise StorageKeyError(f"object key 必须是相对路径: {key!r}")
    if key[0] in "~" or ":" in key.split("/")[0]:
        raise StorageKeyError(f"object key 含绝对路径/盘符片段: {key!r}")
    parts = [p for p in key.replace("\\", "/").split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise StorageKeyError(f"object key 不允许 .. 越界段: {key!r}")
    normalized = "/".join(parts)
    if not normalized:
        raise StorageKeyError("object key 规整后为空")
    return normalized


class StorageDriver(ABC):
    """文件存储驱动接口：实例 ID + object key 定位对象。"""

    storage_type: str = ""
    #: 能力声明（回填 ai_file_storages.capabilities）
    capabilities: dict[str, Any] = {}

    def __init__(self, storage_instance_id: int, connection_config: dict[str, Any] | None = None):
        self.storage_instance_id = storage_instance_id
        self.connection_config: dict[str, Any] = dict(connection_config or {})

    # ---- 必选操作 ----
    @abstractmethod
    async def put_stream(self, key: str, stream: AsyncIterator[bytes], *, length: int | None = None) -> ObjectStat:
        """写入对象（覆盖同 key 已有内容；调用方负责 checksum 登记）。"""

    @abstractmethod
    async def open_stream(self, key: str) -> AsyncIterator[bytes]:
        """按块读取对象内容。"""

    @abstractmethod
    async def stat(self, key: str) -> ObjectStat | None:
        """对象不存在时返回 None。"""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """删除对象（幂等：不存在不报错）。"""

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """对象是否存在。"""

    @abstractmethod
    def validate_config(self) -> list[str]:
        """静态校验连接配置，返回错误消息列表（空列表=通过）。"""

    # ---- 可选操作 ----
    async def copy(self, source_key: str, target_key: str) -> ObjectStat:
        """同实例内复制对象。默认实现经 open_stream 透传。"""
        source_key = validate_object_key(source_key)
        target_key = validate_object_key(target_key)
        return await self.put_stream(target_key, self.open_stream(source_key))

    async def presign_get(self, key: str, *, expires_in_seconds: int = 3600) -> str | None:
        """预签名下载 URL；不支持预签名的驱动返回 None。"""
        return None

    async def health_check(self) -> dict[str, Any]:
        """可用性探测：可写、可用空间与父目录权限（启动和写入前调用）。"""
        errors = self.validate_config()
        if errors:
            return {"ok": False, "errors": errors}
        return {"ok": True, "errors": []}

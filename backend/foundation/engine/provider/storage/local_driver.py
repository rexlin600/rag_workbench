"""本地磁盘存储驱动（storage_type=local）。

内置 ``local`` 实例 ``connection_config.root_path`` 为空时固定解析为
``RAGWB_DATA_DIR/storage``（平台默认目录规则同 runtime_paths_util）。
服务只接受相对 object key，``resolve()`` 后必须仍在根路径内：拒绝
``..``、符号链接逃逸与外部绝对路径；写入前确保父目录存在且可写。
"""

from __future__ import annotations

import asyncio
import shutil
import stat
from collections.abc import AsyncIterator
from pathlib import Path

from foundation.engine.provider.storage.base import (
    ObjectStat,
    StorageDriver,
    StorageKeyError,
    validate_object_key,
)
from foundation.utils.runtime_paths_util import RUNTIME_DATA_ROOT

#: 可用空间下限（本地写入前探测；不足视为不可写）
_MIN_FREE_BYTES = 64 * 1024 * 1024


def default_local_root() -> Path:
    """local 实例默认根目录：RAGWB_DATA_DIR/storage。"""
    return RUNTIME_DATA_ROOT / "storage"


class LocalStorageDriver(StorageDriver):
    storage_type = "local"
    capabilities = {"stream": True, "copy": True, "delete": True, "presign": False}

    def __init__(self, storage_instance_id: int, connection_config: dict | None = None):
        super().__init__(storage_instance_id, connection_config)
        raw_root = str(self.connection_config.get("root_path") or "").strip()
        self.root = Path(raw_root).expanduser().resolve() if raw_root else default_local_root().resolve()

    # ---- key 解析与安全 ----
    def resolve(self, key: str) -> Path:
        """把相对 object key 解析为根内绝对路径，拒绝越界与符号链接逃逸。"""
        normalized = validate_object_key(key)
        candidate = (self.root / normalized).resolve()
        root_resolved = self.root.resolve()
        try:
            candidate.relative_to(root_resolved)
        except ValueError as e:
            raise StorageKeyError(f"object key 解析越出存储根目录: {key!r}") from e
        # 符号链接逃逸：candidate 已 resolve，若指向根外已被上面拦截；
        # 再防中间目录为符号链接指向根外的情况（resolve 已消除，无需重复）。
        return candidate

    # ---- SPI 实现 ----
    async def put_stream(self, key: str, stream: AsyncIterator[bytes], *, length: int | None = None) -> ObjectStat:
        path = self.resolve(key)
        await asyncio.to_thread(self._ensure_parent_writable, path)
        written = 0

        def _append(chunk: bytes, first: bool) -> None:
            nonlocal written
            mode = "wb" if first else "ab"
            with open(path, mode) as fh:
                fh.write(chunk)
            written += len(chunk)

        first = True
        async for chunk in stream:
            if not chunk:
                continue
            await asyncio.to_thread(_append, chunk, first)
            first = False
        if length is not None and written != length:
            # 长度不符时删除半成品，避免留脏对象
            await asyncio.to_thread(self._safe_unlink, path)
            raise ValueError(f"对象写入长度不符: 期望 {length} 字节，实际 {written}")
        return ObjectStat(key=validate_object_key(key), bytes=written)

    async def open_stream(self, key: str) -> AsyncIterator[bytes]:
        path = self.resolve(key)
        if not await asyncio.to_thread(self._is_file, path):
            raise FileNotFoundError(f"对象不存在: {key!r}")

        def _read() -> bytes:
            with open(path, "rb") as fh:
                return fh.read()

        # 中小对象整读即可（文档/图片/产物量级）；超大对象分块读
        data = await asyncio.to_thread(_read)
        for i in range(0, len(data), 1024 * 1024):
            yield data[i : i + 1024 * 1024]

    async def stat(self, key: str) -> ObjectStat | None:
        path = self.resolve(key)

        def _stat() -> int | None:
            try:
                return path.stat().st_size
            except FileNotFoundError:
                return None

        size = await asyncio.to_thread(_stat)
        if size is None:
            return None
        return ObjectStat(key=validate_object_key(key), bytes=size)

    async def delete(self, key: str) -> None:
        path = self.resolve(key)
        await asyncio.to_thread(self._safe_unlink, path)

    async def exists(self, key: str) -> bool:
        path = self.resolve(key)
        return await asyncio.to_thread(self._is_file, path)

    async def copy(self, source_key: str, target_key: str) -> ObjectStat:
        source = self.resolve(source_key)
        target = self.resolve(target_key)
        if not await asyncio.to_thread(self._is_file, source):
            raise FileNotFoundError(f"对象不存在: {source_key!r}")
        await asyncio.to_thread(self._ensure_parent_writable, target)

        def _copy() -> int:
            shutil.copyfile(source, target)
            return target.stat().st_size

        size = await asyncio.to_thread(_copy)
        return ObjectStat(key=validate_object_key(target_key), bytes=size)

    def validate_config(self) -> list[str]:
        errors: list[str] = []
        root = self.root
        try:
            root.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return [f"根目录不可创建/不可写: {root} ({e})"]
        if not root.is_dir():
            return [f"根路径不是目录: {root}"]
        mode = root.stat().st_mode
        if not (mode & stat.S_IRUSR and mode & stat.S_IWUSR and mode & stat.S_IXUSR):
            errors.append(f"根目录缺少属主读/写/执行权限: {root}")
        try:
            free = shutil.disk_usage(root).free
            if free < _MIN_FREE_BYTES:
                errors.append(f"可用空间不足: {free} 字节（下限 {_MIN_FREE_BYTES}）")
        except OSError as e:
            errors.append(f"磁盘空间探测失败: {e}")
        return errors

    # ---- 内部工具 ----
    def _ensure_parent_writable(self, path: Path) -> None:
        parent = path.parent
        parent.mkdir(parents=True, exist_ok=True)
        probe = parent / ".ragwb_write_probe"
        try:
            probe.write_text("")
            probe.unlink()
        except OSError as e:
            raise PermissionError(f"对象父目录不可写: {parent} ({e})") from e

    def _safe_unlink(self, path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            # 幂等删除：忽略无法删除的残留（清理任务兜底）
            pass

    def _is_file(self, path: Path) -> bool:
        try:
            return path.is_file()
        except OSError:
            return False

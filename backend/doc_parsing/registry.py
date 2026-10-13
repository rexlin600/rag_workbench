"""解析能力视图（Capabilities）：engine loader 注册表 → LoaderCatalog。

只读复用 foundation.engine.processing.loader 的注册表（Wave1-A 新路径，
旧路径 foundation.engine.loader 延迟回退）；loader 目录 = 注册表内全部
loader_id + 各自支持的扩展名。PARSING__MODE=inproc（默认）时由进程内
parsing 端口消费同一视图，gRPC 仅是其远端形态。
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# 引擎新布局 → 旧布局回退（Wave1-A 施工期的双兼容）
_LOADER_FACTORY_PATHS = (
    "foundation.engine.processing.loader.factory",
    "foundation.engine.loader.factory",
)


def _loader_factory():
    for module_path in _LOADER_FACTORY_PATHS:
        try:
            return __import__(module_path, fromlist=["LoaderFactory"]).LoaderFactory
        except ImportError:
            continue
    raise ImportError("engine LoaderFactory 不可用（新旧路径均未找到）")


def loader_catalog() -> list[dict[str, Any]]:
    """loader 目录：[{loader_id, name, extensions}]（extensions 无点小写）。"""
    factory = _loader_factory()
    catalog: list[dict[str, Any]] = []
    for loader_id in factory.list_loaders():
        loader_cls = factory.get_loader_class(loader_id)
        if loader_cls is None:
            continue
        try:
            extensions = [
                str(ext).lower().lstrip(".")
                for ext in (loader_cls.file_types() or [])
            ]
        except Exception:
            logger.debug("[registry] loader 扩展名读取失败 id=%s", loader_id, exc_info=True)
            extensions = []
        catalog.append({
            "loader_id": loader_id,
            "name": getattr(loader_cls, "loader_name", None) or loader_cls.__name__,
            "extensions": sorted(set(extensions)),
        })
    catalog.sort(key=lambda item: item["loader_id"])
    return catalog


def is_registered(loader_id: str) -> bool:
    try:
        return _loader_factory().is_registered(loader_id)
    except ImportError:
        return False

"""图数据库类型目录。

与 ``vector_store_registry`` 同构：每个图数据库类型带 ``connection_fields``
字段 schema，前端据此动态渲染注册表单，后端用作防御性校验。

``runtime_ready`` 标记构图/查询引擎（GraphStorageFactory 适配器）是否已适配：
``neo4j`` 已就绪。Memgraph / FalkorDB / NebulaGraph 已从支持范围剔除
（``REMOVED_TYPES``，2026-10 收紧保留口径），目录不展示、列表过滤、
创建拒绝，存量行仅可删除。

密码字段口径：连接密码为敏感字段，AES-GCM 密文落
``ai_graph_stores.password_cipher``（不走凭据库 credential_id，与
历史口径一致——图库自带密码列）。
"""

from __future__ import annotations

import threading
from typing import Any

# 已从支持范围剔除的引擎类型：目录不展示、列表过滤、创建拒绝
REMOVED_TYPES = {"memgraph", "falkordb", "nebula"}

_FIELD_DEFAULTS = {
    "type": "string",
    "required": False,
    "sensitive": False,
}


def _field(name: str, **kw: Any) -> dict[str, Any]:
    field = {"name": name, **_FIELD_DEFAULTS}
    field.update(kw)
    return field


def _registry_types() -> list[dict[str, Any]]:
    return [
        {
            "type": "neo4j",
            "display_name": "Neo4j",
            "builtin": True,
            "runtime_ready": True,
            "description": "Neo4j 图数据库（Bolt 协议，已适配构图/查询引擎）。",
            "connection_fields": [
                _field("uri", required=True, default="bolt://localhost:7687",
                       description="Bolt 连接地址"),
                _field("user", required=False, default="neo4j", description="用户名"),
                _field("password", required=True, sensitive=True,
                       description="密码（AES-GCM 密文存储）"),
                _field("database", required=False, default="neo4j", description="数据库名"),
            ],
        },
    ]


class GraphStoreCatalogService:
    """图数据库类型目录（进程内单例，数据为常量）。"""

    def __init__(self) -> None:
        self._types: list[dict[str, Any]] = _registry_types()
        self._by_type: dict[str, dict[str, Any]] = {t["type"]: t for t in self._types}

    def list_types(self) -> list[dict[str, Any]]:
        """类型清单（内置 neo4j 在前）。"""
        return [dict(t) for t in self._types]

    def get_type(self, type_name: str | None) -> dict[str, Any] | None:
        if not type_name:
            return None
        return self._by_type.get(type_name.strip().lower())

    def is_registered_engine(self, type_name: str | None) -> bool:
        """是否目录内的合法引擎类型。"""
        return self.get_type(type_name) is not None

    def is_removed_type(self, type_name: str | None) -> bool:
        """是否已从支持范围剔除（存量行列表过滤、创建拒绝）。"""
        return (type_name or "").strip().lower() in REMOVED_TYPES

    def is_runtime_ready(self, type_name: str | None) -> bool:
        entry = self.get_type(type_name)
        return bool(entry and entry.get("runtime_ready"))


_SERVICE: GraphStoreCatalogService | None = None
_LOCK = threading.Lock()


def get_graph_store_catalog_service() -> GraphStoreCatalogService:
    global _SERVICE
    with _LOCK:
        if _SERVICE is None:
            _SERVICE = GraphStoreCatalogService()
        return _SERVICE

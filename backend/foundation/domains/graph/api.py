"""graph 域门面（跨域与 server 访问本域的唯一入口）。

架构约定（tests/architecture 强制）：域间互引与 server 只准 import
``foundation.domains.graph.api`` + ``foundation.contracts``；本模块聚合：

- 公开操作：服务公开方法的一行委托门面（``graph_api.xxx(...)``，签名等价）；
- 图存储访问：engine GraphStorageFactory / Entity / Relation 经这里转出
  （server 不准直接 import foundation.engine）；
- 契约视图：server 路由签名所需的 schema / 模型 / 常量再导出；
- 事件接线：``register_event_handlers(bus)``（订阅关系见 ``graph.events``）。

本域 services 的既有实现不变；新增跨域操作先在这里挂门面再使用。
"""

from __future__ import annotations

from typing import Any

from foundation.domains.graph.events import register_event_handlers  # noqa: F401
from foundation.domains.graph.models.graph_schema_type import (  # noqa: F401
    GraphSchemaType,
)
from foundation.domains.graph.schemas import (  # noqa: F401
    EntityEditReq,
    EntityMergeReq,
    GraphBuildState,
    GraphBuildStatePage,
    GraphCleanupRequest,
    GraphCleanupResult,
    GraphEntity,
    GraphEntityPage,
    GraphMergeResult,
    GraphRelation,
    GraphSchemaTypeUpsert,
    GraphStatus,
    GraphSubgraph,
    GraphVocabularyItem,
    VocabularyStatusPatch,
)
from foundation.domains.graph.services.ontology.loader import load_ontology_terms
from foundation.domains.graph.services.ontology.schema_service import (
    list_schema_types,
    promote_schema_type,
    soft_delete_schema_type,
    to_public,
    upsert_schema_type,
)
from foundation.domains.graph.services.state.build_state import (
    get_all_build_states,
    get_build_states,
)
from foundation.domains.graph.services.status_service import list_graph_build_states
from foundation.domains.graph.services.vector_index import GraphVectorIndex
from foundation.engine.provider.graph.factory import GraphStorageFactory
from foundation.engine.provider.graph.models import Entity, Relation  # noqa: F401

# ─── 图存储访问（engine 经门面转出）──────────────────────────────────────────


def get_adapter(graph_store: str = "neo4j", config: dict[str, Any] | None = None) -> Any:
    """图存储适配器（engine GraphStorageFactory 转出）。"""
    return GraphStorageFactory.get_adapter(graph_store or "neo4j", config or {})


def get_storage(graph_store: str = "neo4j", config: dict[str, Any] | None = None) -> Any:
    """图存储后端（engine GraphStorageFactory 转出；graph_stats/snapshot 直用）。"""
    return GraphStorageFactory.get_storage(graph_store or "neo4j", config or {})


def graph_vector_index(
    vector_db_name: str = "Milvus",
    embed_fn: Any = None,
    dimension: int = 1024,
) -> GraphVectorIndex:
    """图检索向量索引（纠偏联动 / 构建期写入）。"""
    return GraphVectorIndex(
        vector_db_name=vector_db_name or "Milvus",
        embed_fn=embed_fn,
        dimension=dimension,
    )


# ─── 构建状态台账（PG graph_build_state）────────────────────────────────────


def all_build_states() -> dict[str, dict[str, dict[str, Any]]]:
    """全部构建状态（graph_id → doc_id → 状态行）。"""
    return get_all_build_states()


def build_states(graph_id: str) -> dict[str, dict[str, Any]]:
    """单库构建状态（graph_id → doc_id → 状态行）。"""
    return get_build_states(graph_id)


def graph_build_states_page() -> dict[str, Any]:
    """构建状态明细投影（valid 台账 / 脏数据分档，status_service 口径）。"""
    return list_graph_build_states()


# ─── 词表（ontology 预设 + schema CRUD）─────────────────────────────────────


def ontology_terms() -> dict[str, list[dict[str, Any]]]:
    """默认词表（ontology 预设实体类型 / 关系引导词）。"""
    return load_ontology_terms()


def schema_types(
    db: Any, collection_name: str | None = None, kind: str | None = None
) -> list[GraphSchemaType]:
    """词表项查询（全局预设 + 各库覆盖）。"""
    return list_schema_types(db, collection_name=collection_name, kind=kind)


def schema_type_public(row: GraphSchemaType) -> dict[str, Any]:
    """词表行 → 公开视图 dict（状态投影由调用方补 status 字段）。"""
    return to_public(row)


def upsert_schema(db: Any, **payload: Any) -> GraphSchemaType:
    """新增/更新词表项（逻辑删除行 revive）。"""
    return upsert_schema_type(db, **payload)


def soft_delete_schema(db: Any, type_id: int) -> bool:
    """删除词表项（逻辑删除；预设必填词条禁删）。"""
    return soft_delete_schema_type(db, type_id)


def promote_schema(db: Any, type_id: int) -> GraphSchemaType | None:
    """提升词表项状态（observed → promoted）。"""
    return promote_schema_type(db, type_id)


def get_schema_type(db: Any, type_id: int) -> GraphSchemaType | None:
    """按 id 取词表行（软删行原样返回，调用方按不存在处理）。"""
    return db.get(GraphSchemaType, int(type_id))


# 门面对象：模块自身（消费方 ``graph_api.xxx`` 属性访问与模块函数同源，避免重复维护清单）
import sys as _sys

graph_api = _sys.modules[__name__]

"""图谱构建状态存储（PostgreSQL graph_build_state 表）。

原实现把 :BuildState 节点写进图——元数据混进业务图，Browser 里是一类
「看不见用途」的节点，清图/对账还要小心误删。图构建关闭后外置：
- 事实源不变：图数据本身仍是「建过没有」的事实源（doc_presence），
  本表只承载增量计划需要的簿记（内容哈希/schema 版本/计数快照）；
- 读写走同步 session（调用方在 async 上下文用 asyncio.to_thread 包裹）。
"""
from __future__ import annotations

import logging
from typing import Any, Dict

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from foundation.infra.database import get_sync_db
from foundation.domains.graph.models.graph_build_state import GraphBuildState

logger = logging.getLogger(__name__)

# 旧 :BuildState 节点属性里与表列同名的字段（extra 兜底容器装剩余键）
_KNOWN_FIELDS = (
    "graph_id", "doc_id", "doc_key", "artifact_id", "file_path", "content_hash",
    "schema_version", "windows_total", "entity_count", "relation_count",
    "prompt_template_id", "built_at",
)


class GraphBuildStateService:
    """表级 CRUD（session 由调用方注入，便于测试与事务编排）。"""

    def __init__(self, session):
        self.session = session

    def upsert(self, graph_id: str, doc_id: str, props: Dict[str, Any]) -> None:
        """写入/更新一份文档的构建状态。props 兼容旧 :BuildState 节点属性形状。"""
        gid = (graph_id or "").strip()
        key = (doc_id or "").strip()
        if not gid or not key:
            raise ValueError("graph_id / doc_id 不能为空")
        data = {k: v for k, v in dict(props or {}).items() if v is not None}
        extra = {k: v for k, v in data.items() if k not in _KNOWN_FIELDS}
        row = self.session.execute(
            select(GraphBuildState).where(
                GraphBuildState.graph_id == gid, GraphBuildState.doc_id == key
            )
        ).scalars().first()
        if row is None:
            row = GraphBuildState(graph_id=gid, doc_id=key)
            self.session.add(row)
        for field in _KNOWN_FIELDS:
            if field in ("graph_id", "doc_id"):
                continue
            if field in data:
                setattr(row, field, data[field])
        row.extra = extra or None
        self.session.commit()

    def get_states(self, graph_id: str) -> Dict[str, Dict[str, Any]]:
        """按作用域取全部构建状态：{doc_id: props}（形状与旧图内节点一致）。"""
        gid = (graph_id or "").strip()
        rows = self.session.execute(
            select(GraphBuildState).where(GraphBuildState.graph_id == gid)
        ).scalars().all()
        out: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            out[row.doc_id] = self._to_props(row)
        return out

    def get_all_states(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        """取全部构建状态：{doc_id: {graph_id: props}}（构建页跨库对账用）。"""
        rows = self.session.execute(select(GraphBuildState)).scalars().all()
        out: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for row in rows:
            out.setdefault(row.doc_id, {})[row.graph_id] = self._to_props(row)
        return out

    def delete(self, graph_id: str, doc_id: str) -> None:
        gid = (graph_id or "").strip()
        key = (doc_id or "").strip()
        row = self.session.execute(
            select(GraphBuildState).where(
                GraphBuildState.graph_id == gid, GraphBuildState.doc_id == key
            )
        ).scalars().first()
        if row is not None:
            self.session.delete(row)
            self.session.commit()

    @staticmethod
    def _to_props(row: GraphBuildState) -> Dict[str, Any]:
        props = {field: getattr(row, field) for field in _KNOWN_FIELDS}
        props.update(dict(row.extra or {}))
        return {k: v for k, v in props.items() if v is not None}


def _with_session(fn) -> Any:
    session = get_sync_db()
    try:
        return fn(GraphBuildStateService(session))
    except SQLAlchemyError:
        session.rollback()
        raise
    finally:
        session.close()


def upsert_build_state(graph_id: str, doc_id: str, props: Dict[str, Any]) -> None:
    _with_session(lambda svc: svc.upsert(graph_id, doc_id, props))


def get_build_states(graph_id: str) -> Dict[str, Dict[str, Any]]:
    return _with_session(lambda svc: svc.get_states(graph_id))


def get_all_build_states() -> Dict[str, Dict[str, Dict[str, Any]]]:
    return _with_session(lambda svc: svc.get_all_states())


def delete_build_state(graph_id: str, doc_id: str) -> None:
    _with_session(lambda svc: svc.delete(graph_id, doc_id))

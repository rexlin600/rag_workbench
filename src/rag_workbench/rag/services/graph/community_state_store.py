"""社区构建状态存储（PostgreSQL graph_community_state 表，一图一行）。

与 build_state_store 同款同步会话风格（构建线程/状态页共用）。
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from rag_workbench.rag.models.graph_community_state import GraphCommunityState

logger = logging.getLogger(__name__)


class GraphCommunityStateService:
    def __init__(self, session):
        self.session = session

    def upsert(self, graph_id: str, props: Dict[str, Any]) -> None:
        """按 graph_id 幂等 upsert 一行状态快照（重建覆盖旧快照）。"""
        row = self.session.execute(
            select(GraphCommunityState).where(GraphCommunityState.graph_id == graph_id)
        ).scalar_one_or_none()
        if row is None:
            row = GraphCommunityState(graph_id=graph_id)
            self.session.add(row)
        for key in (
            "artifact_id", "file_path", "content_hash", "schema_version",
            "entity_count", "relation_count", "communities", "summarized",
            "merged_descriptions", "levels", "vector_collection", "vector_rows",
            "prompt_template_id", "built_at", "duration_seconds", "extra",
        ):
            if key in props:
                setattr(row, key, props[key])
        self.session.commit()

    def get(self, graph_id: str) -> Optional[Dict[str, Any]]:
        row = self.session.execute(
            select(GraphCommunityState).where(GraphCommunityState.graph_id == graph_id)
        ).scalar_one_or_none()
        return self._to_props(row) if row else None

    def get_all(self) -> Dict[str, Dict[str, Any]]:
        rows = self.session.execute(select(GraphCommunityState)).scalars().all()
        return {row.graph_id: self._to_props(row) for row in rows}

    def delete(self, graph_id: str) -> None:
        row = self.session.execute(
            select(GraphCommunityState).where(GraphCommunityState.graph_id == graph_id)
        ).scalar_one_or_none()
        if row is not None:
            self.session.delete(row)
            self.session.commit()

    @staticmethod
    def _to_props(row: GraphCommunityState) -> Dict[str, Any]:
        levels = row.levels
        if isinstance(levels, str):
            try:
                levels = json.loads(levels)
            except json.JSONDecodeError:
                levels = None
        return {
            "graph_id": row.graph_id,
            "artifact_id": row.artifact_id,
            "file_path": row.file_path,
            "content_hash": row.content_hash,
            "schema_version": row.schema_version,
            "entity_count": row.entity_count,
            "relation_count": row.relation_count,
            "communities": row.communities,
            "summarized": row.summarized,
            "merged_descriptions": row.merged_descriptions,
            "levels": levels or {},
            "vector_collection": row.vector_collection,
            "vector_rows": row.vector_rows,
            "prompt_template_id": row.prompt_template_id,
            "built_at": row.built_at,
            "duration_seconds": row.duration_seconds,
        }


def community_artifact_exists(state: Optional[Dict[str, Any]]) -> bool:
    """产物文件存在性（None 状态视为不存在）。"""
    if not state or not state.get("file_path"):
        return False
    try:
        return Path(str(state["file_path"])).exists()
    except OSError:
        return False

"""图数据库连接仓库。"""
from __future__ import annotations

from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.repository.base import BaseRepository


class GraphStoreRepository(BaseRepository[GraphStore]):
    model = GraphStore

"""通用图存储协议与能力矩阵（G0 修订）。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass
class GraphStorageCapability:
    """图存储能力声明（对齐 VectorDBCapability 风格）。"""

    find_by_name: str = "none"  # native | none
    local_expand: str = "none"  # edges | none（经 get_node_edges BFS）
    community: str = "none"  # native | none；G0 固定 none
    cypher_raw: str = "forbidden"  # 永远 forbidden
    scoped: str = "required"  # 必须 graph_id


@dataclass
class EdgeRef:
    """无向邻接的一条边引用。"""

    edge_id: str
    neighbor_id: str
    data: Dict[str, Any]
    source_id: str
    target_id: str


def require_graph_id(graph_id: str) -> str:
    gid = (graph_id or "").strip()
    if not gid:
        raise ValueError("graph_id 不能为空：GraphStorage 读写必须带作用域以隔离知识库")
    return gid


class BaseGraphStorage(ABC):
    """通用图存储：业务不得依赖具体图数据库驱动。

    节点/边 ``data`` 为自由 dict（name/type/aliases/props/sources 等由上层约定）。
    """

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}

    @abstractmethod
    def get_capabilities(self) -> GraphStorageCapability:
        raise NotImplementedError

    @abstractmethod
    def upsert_node(self, graph_id: str, node_id: str, data: Dict[str, Any]) -> None:
        raise NotImplementedError

    @abstractmethod
    def upsert_edge(
        self,
        graph_id: str,
        edge_id: str,
        source_id: str,
        target_id: str,
        data: Dict[str, Any],
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def has_node(self, graph_id: str, node_id: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def get_node(self, graph_id: str, node_id: str) -> Optional[Dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_nodes_batch(
        self, graph_id: str, node_ids: Sequence[str]
    ) -> Dict[str, Dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_node_edges(self, graph_id: str, node_id: str) -> List[EdgeRef]:
        raise NotImplementedError

    @abstractmethod
    def find_nodes(self, graph_id: str, names: Sequence[str]) -> List[Tuple[str, Dict[str, Any]]]:
        """按 name / aliases 大小写不敏感匹配，返回 (node_id, data)。"""
        raise NotImplementedError

    @abstractmethod
    def remove_node(self, graph_id: str, node_id: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def remove_edge(self, graph_id: str, edge_id: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def delete_by_doc_id(self, graph_id: str, doc_id: str) -> None:
        """删除 sources 中含该 doc_id 的节点/边（运维接口）。"""
        raise NotImplementedError

    def clear_graph(self, graph_id: str) -> None:
        """清空作用域内全部节点与边（运维接口：重建前调用）。

        默认未实现——后端按能力提供（Neo4j 已实现，测试假实现按需覆盖）。
        """
        raise NotImplementedError(f"{type(self).__name__} 未实现 clear_graph")

    def graph_stats(self, graph_id: str) -> Dict[str, int]:
        """图谱规模统计 {entities, relations, chunks, docs}（构建页状态栏）。

        默认未实现——后端按能力提供。
        """
        raise NotImplementedError(f"{type(self).__name__} 未实现 graph_stats")

    def doc_entity_counts(self, graph_id: str) -> Dict[str, int]:
        """按 doc_id 统计实体数（台账三方对账）。默认未实现——后端按能力提供。"""
        raise NotImplementedError(f"{type(self).__name__} 未实现 doc_entity_counts")

    def doc_presence(
        self, doc_ids: Sequence[str]
    ) -> Dict[str, Dict[str, Dict[str, int]]]:
        """按 doc_id 反查图内落点：{doc_id: {graph_id: {chunks, entities}}}。

        图事实源查询：不依赖台账即可回答「这份文档落在哪些图、有多少贡献」。
        默认未实现——后端按能力提供。
        """
        raise NotImplementedError(f"{type(self).__name__} 未实现 doc_presence")

    def graph_doc_ids(self, graph_id: str) -> List[str]:
        """列出图内出现过的 doc_id（反向对账：图里有、产物/状态无 → 图谱残留）。

        默认未实现——后端按能力提供。
        """
        raise NotImplementedError(f"{type(self).__name__} 未实现 graph_doc_ids")

    # ── 图内构建状态（:BuildState）：增量缓存/报告，事实源仍是图数据本身 ──
    def upsert_build_state(self, graph_id: str, doc_id: str, data: Dict[str, Any]) -> None:
        """写入/更新一份文档的构建状态（内容哈希/schema 版本等），键 = doc_id。"""
        raise NotImplementedError(f"{type(self).__name__} 未实现 upsert_build_state")

    def get_build_states(self, graph_id: str) -> Dict[str, Dict[str, Any]]:
        """按作用域取全部构建状态：{doc_id: props}。"""
        raise NotImplementedError(f"{type(self).__name__} 未实现 get_build_states")

    def get_all_build_states(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        """取全部构建状态：{doc_id: {graph_id: props}}（构建页跨库对账用）。"""
        raise NotImplementedError(f"{type(self).__name__} 未实现 get_all_build_states")

    def delete_build_state(self, graph_id: str, doc_id: str) -> None:
        """删除一份文档的构建状态（键 = doc_id）。"""
        raise NotImplementedError(f"{type(self).__name__} 未实现 delete_build_state")


# 兼容旧名
GraphStoreCapability = GraphStorageCapability
BaseGraphStore = BaseGraphStorage

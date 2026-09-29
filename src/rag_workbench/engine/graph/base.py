"""通用图存储协议与能力矩阵（G0 修订）。"""
from __future__ import annotations

import re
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


# 动态语义边类型（MS GraphRAG 风格）：抽取出的关系名即 Neo4j 关系类型。
# 只保留「文字/数字/下划线/CJK」，其余连续字符折叠为 _；upper 对 CJK 为恒等；
# Neo4j 类型字符集内安全（无反引号/注入面），经 apoc 参数化写入无拼接。
_INVALID_EDGE_TYPE_CHARS = re.compile(r"[^\w]+", re.UNICODE)


def sanitize_relation_edge_type(rel_type: Any) -> str:
    """把业务关系名转成合法的 Neo4j 关系类型（UPPER_SNAKE 风格，CJK 保留）。

    例：'位于' → '位于'；'works at' → 'WORKS_AT'；'' / None → 'RELATED'。
    业务原名仍存于边的 type 属性，检索过滤与展示不受影响。
    """
    cleaned = _INVALID_EDGE_TYPE_CHARS.sub("_", str(rel_type or "").strip())
    cleaned = cleaned.strip("_").upper()
    return (cleaned or "RELATED")[:128]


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

    def upsert_nodes(
        self, graph_id: str, nodes: Sequence[Tuple[str, Dict[str, Any]]]
    ) -> None:
        """批量写实体：[(node_id, data)]。后端可覆写为单次批量提交；
        默认逐条退化调用 upsert_node（语义一致，仅慢）。"""
        for node_id, data in nodes or []:
            self.upsert_node(graph_id, node_id, data)

    def upsert_edges(
        self,
        graph_id: str,
        edges: Sequence[Tuple[str, str, str, Dict[str, Any]]],
    ) -> None:
        """批量写关系：[(edge_id, source_id, target_id, data)]。默认逐条退化。"""
        for edge_id, source_id, target_id, data in edges or []:
            self.upsert_edge(graph_id, edge_id, source_id, target_id, data)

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


# 兼容旧名
GraphStoreCapability = GraphStorageCapability
BaseGraphStore = BaseGraphStorage

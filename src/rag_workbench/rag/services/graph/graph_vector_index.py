"""图谱摘要向量索引（G3）：实体描述 + 社区摘要双向量化入库。

独立向量集合 ``{graph_id}_graphrag``（复用现有向量库引擎，Milvus 生产口径）：
- 实体行：``ref_type=entity``，content = 合并后的实体描述（无描述回退
  「名称（类型）」）——孤立实体（无关系、进不了社区）由此获得检索入口；
- 社区行：``ref_type=community``，content = 标题 + 综合摘要，携带
  level / parent_id 供 global 路径自顶向下下钻。

重建策略：集合删了重建（图谱构建幂等语义），不做增量合并。
"""
from __future__ import annotations

import logging
import re
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence

from rag_workbench.engine.graph.models import Community, Entity

logger = logging.getLogger(__name__)

# 嵌入批大小（阿里 text-embedding-v4 单批 10，服务端已做并发与背压，
# 这里控制的是一次组装的行数）
_EMBED_BATCH = 64
_INSERT_BATCH = 200

# 集合自定义字段（与 CollectionCreate.schema_fields / insert metadata.schema.fields 对齐）
GRAPH_SCHEMA_FIELDS: List[Dict[str, Any]] = [
    {"name": "ref_type", "type": "varchar", "nullable": False},   # entity | community
    {"name": "ref_id", "type": "varchar", "nullable": False},     # 实体 id / 社区 id
    {"name": "graph_id", "type": "varchar", "nullable": False},
    {"name": "level", "type": "int64", "nullable": True},         # 仅社区行
    {"name": "parent_id", "type": "varchar", "nullable": True},   # 仅社区行（顶层为空串）
    {"name": "title", "type": "varchar", "nullable": True},       # 社区标题 / 实体名
    {"name": "entity_type", "type": "varchar", "nullable": True}, # 仅实体行
]

_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]+$")

# 图谱摘要向量集合命名后缀（{graph_id}_graphrag）：知识库选择场景按此排除
GRAPHRAG_COLLECTION_SUFFIX = "_graphrag"


def graph_vector_collection_name(graph_id: str) -> str:
    """图谱摘要向量集合名：``{graph_id}_graphrag``（受集合名 3~32 位约束）。"""
    gid = (graph_id or "").strip()
    name = f"{gid}{GRAPHRAG_COLLECTION_SUFFIX}"
    if not (3 <= len(name) <= 32) or not _NAME_RE.match(name):
        raise ValueError(f"非法图谱摘要集合名: {name!r}（graph_id 需为 3~25 位字母数字_-）")
    return name


def is_graph_derived_collection(name: str) -> bool:
    """判定是否图谱流程自动创建的摘要向量集合（graph_vector_collection_name 的逆判断）。

    这类集合只存实体描述与社区摘要（供图路径检索），不是文档知识库；
    知识库选择场景（问答编排 / 评测发起）应排除，避免用户把摘要集合
    当普通知识库选入。
    """
    return (name or "").strip().lower().endswith(GRAPHRAG_COLLECTION_SUFFIX)


def entity_vector_content(entity: Entity) -> str:
    desc = str((entity.props or {}).get("description") or "").strip()
    if desc:
        return f"{entity.name}（{entity.type or '未知'}）：{desc}"
    return f"{entity.name}（{entity.type or '未知'}）"


def community_vector_content(community: Community) -> str:
    title = community.title or f"第{community.level}层社区"
    return f"{title}\n{community.summary}" if community.summary else title


def build_index_rows(
    graph_id: str,
    entities: Sequence[Entity],
    communities: Sequence[Community],
) -> List[Dict[str, Any]]:
    """组装向量行（未嵌入）：content + 自定义字段。"""
    rows: List[Dict[str, Any]] = []
    for ent in entities:
        rows.append({
            "content": entity_vector_content(ent),
            "fields": {
                "ref_type": "entity",
                "ref_id": ent.id,
                "graph_id": graph_id,
                "level": None,
                "parent_id": "",
                "title": ent.name,
                "entity_type": ent.type or "",
            },
        })
    for com in communities:
        if not com.summary:
            continue
        rows.append({
            "content": community_vector_content(com),
            "fields": {
                "ref_type": "community",
                "ref_id": com.id,
                "graph_id": graph_id,
                "level": int(com.level),
                "parent_id": com.parent_id or "",
                "title": com.title or "",
                "entity_type": "",
            },
        })
    return rows


class GraphVectorIndex:
    """重建图谱摘要向量集合（构建期调用一次）。"""

    def __init__(
        self,
        vector_db_name: str = "Milvus",
        embed_fn: Optional[Callable[[List[str]], Awaitable[List[List[float]]]]] = None,
        dimension: int = 1024,
        collection_strategy: Any = None,
        store_strategy: Any = None,
    ):
        self.vector_db_name = vector_db_name
        self.embed_fn = embed_fn
        self.dimension = int(dimension)
        self._collection_strategy = collection_strategy
        self._store_strategy = store_strategy

    def _collection(self) -> Any:
        if self._collection_strategy is None:
            from rag_workbench.engine.vector.collection.factory import (
                CollectionStrategyFactory,
            )

            self._collection_strategy = CollectionStrategyFactory.get_strategy(
                self.vector_db_name, {}
            )
        return self._collection_strategy

    def _store(self) -> Any:
        if self._store_strategy is None:
            from rag_workbench.engine.vector.store.factory import (
                VectorStoreStrategyFactory,
            )

            self._store_strategy = VectorStoreStrategyFactory.get_strategy(
                self.vector_db_name, {}
            )
        return self._store_strategy

    async def rebuild(
        self,
        graph_id: str,
        entities: Sequence[Entity],
        communities: Sequence[Community],
        *,
        progress: Optional[Callable[[int, int, str], None]] = None,
    ) -> Dict[str, Any]:
        """删旧建新 + 全量嵌入写入；返回统计 {rows, entities, communities, collection}。"""
        if self.embed_fn is None:
            raise ValueError("embed_fn 未配置：图谱摘要向量化需要嵌入通道")
        collection = graph_vector_collection_name(graph_id)
        rows = build_index_rows(graph_id, entities, communities)
        total = len(rows)
        logger.info("[图谱向量化] 开始 graph=%s 集合=%s 行数=%d", graph_id, collection, total)

        # 幂等重建：存在则删（忽略不存在）
        coll = self._collection()
        try:
            coll.delete_collection(collection)
        except Exception as e:
            logger.warning("[图谱向量化] 删旧集合失败（继续建新）: %s", e)
        from rag_workbench.schemas.configuration.req.collection_req import CollectionCreate

        coll.create_collection(CollectionCreate(
            name=collection,
            description=f"GraphRAG 摘要向量（实体描述+社区摘要，graph_id={graph_id}）",
            dimension=self.dimension,
            schema_fields=[dict(f) for f in GRAPH_SCHEMA_FIELDS],
        ))

        store = self._store()
        done = 0
        for start in range(0, total, _EMBED_BATCH):
            batch = rows[start : start + _EMBED_BATCH]
            vectors = await self.embed_fn([r["content"] for r in batch])
            items = []
            for row, vector in zip(batch, vectors):
                fields = row["fields"]
                # Milvus 写入条目是顶层平铺结构（batch_insert_vectors 直接
                # 消费 item 顶层键；metadata.schema.fields 嵌套形式会被丢弃）
                items.append({
                    "content": row["content"],
                    "vector": vector,
                    "embedding_id": f"{fields['ref_type']}:{fields['ref_id']}",
                    "word_count": len(row["content"]),
                    "dimension": self.dimension,
                    **fields,
                })
            for i in range(0, len(items), _INSERT_BATCH):
                store.batch_insert_vectors(
                    collection, items[i : i + _INSERT_BATCH], self.dimension,
                    enable_hybrid_search=False,
                )
            done += len(batch)
            if progress:
                progress(done, total, f"向量入库 {done}/{total}")
        store.flush(collection)
        logger.info("[图谱向量化] 完成 集合=%s 行数=%d", collection, total)
        return {
            "collection": collection,
            "rows": total,
            "entities": len(entities),
            "communities_with_summary": sum(1 for c in communities if c.summary),
        }

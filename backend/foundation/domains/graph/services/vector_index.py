"""图检索索引向量：实体描述 + 关系描述双向量化入库。

独立向量集合 ``{graph_id}_graphrag``（复用现有向量库引擎，Milvus 生产口径）：
- 实体行：``ref_type=entity``，content = 实体描述（无描述回退「名称（类型）」）
  ——孤立实体（无关系展不开）由此获得检索入口；
- 关系行：``ref_type=relation``，content = 「头实体 -[类型]-> 尾实体：依据摘要」
  ——全局/主题类问题的主召回面（社区摘要退位后的替代）。

更新策略：``rebuild`` 集合删了重建（全量幂等）；``apply_delta`` 增量对齐——
diff 活图快照与集合现存行（行 id = ``ref_type:ref_id`` 确定键 + content 比对），
只嵌入新增/变更行、删除消亡行，实体/关系向量随图谱增量同步。
"""
from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from foundation.engine.provider.graph.models import Entity, Relation

logger = logging.getLogger(__name__)

# 嵌入批大小（阿里 text-embedding-v4 单批 10，服务端已做并发与背压，
# 这里控制的是一次组装的行数）
_EMBED_BATCH = 64
_INSERT_BATCH = 200

# 关系行依据摘要：多源 quote 拼接的字符上限（防长关系行膨胀嵌入输入）
_MAX_RELATION_QUOTES_CHARS = 240

# 集合自定义字段（与 CollectionCreate.schema_fields / insert metadata.schema.fields 对齐）
GRAPH_SCHEMA_FIELDS: list[dict[str, Any]] = [
    {"name": "ref_type", "type": "varchar", "nullable": False},   # entity | relation
    {"name": "ref_id", "type": "varchar", "nullable": False},     # 实体 id / 关系 id
    {"name": "graph_id", "type": "varchar", "nullable": False},
    {"name": "title", "type": "varchar", "nullable": True},       # 实体名 / 关系类型
    {"name": "entity_type", "type": "varchar", "nullable": True}, # 仅实体行
    {"name": "from_id", "type": "varchar", "nullable": True},     # 仅关系行（头实体 id）
    {"name": "to_id", "type": "varchar", "nullable": True},       # 仅关系行（尾实体 id）
]

_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]+$")

# 图检索索引向量集合命名后缀（{graph_id}_graphrag）：知识库选择场景按此排除
GRAPHRAG_COLLECTION_SUFFIX = "_graphrag"


def graph_vector_collection_name(graph_id: str) -> str:
    """图检索索引向量集合名：``{graph_id}_graphrag``（受集合名 3~32 位约束）。"""
    gid = (graph_id or "").strip()
    name = f"{gid}{GRAPHRAG_COLLECTION_SUFFIX}"
    if not gid or not (3 <= len(name) <= 32) or not _NAME_RE.match(name):
        raise ValueError(f"非法图检索索引集合名: {name!r}（graph_id 不能为空，需为 3~25 位字母数字_-）")
    return name


def is_graph_derived_collection(name: str) -> bool:
    """判定是否图谱流程自动创建的索引向量集合（graph_vector_collection_name 的逆判断）。

    这类集合只存图检索索引行（供图路径检索），不是文档知识库；
    知识库选择场景（问答编排 / 评测发起）应排除，避免用户把索引集合
    当普通知识库选入。
    """
    return (name or "").strip().lower().endswith(GRAPHRAG_COLLECTION_SUFFIX)


def entity_vector_content(entity: Entity) -> str:
    """实体行正文：描述（无描述回退名称+类型，保底可嵌入）。"""
    desc = str((entity.props or {}).get("description") or "").strip()
    if desc:
        return f"{entity.name}（{entity.type or '未知'}）：{desc}"
    return f"{entity.name}（{entity.type or '未知'}）"


def relation_vector_content(
    relation: Relation, entity_names: dict[str, str]
) -> str:
    """关系行正文：头 -[类型]-> 尾 + 依据摘要（多源 quote 拼接，字符截断）。

    quote 是向量信号的主要来源；无 quote 的关系退化为三元组骨架，仍可被
    hl 关键词的语义近邻命中（常用兜底）。
    """
    frm = entity_names.get(relation.from_entity_id) or relation.from_entity_id
    to = entity_names.get(relation.to_entity_id) or relation.to_entity_id
    head = f"{frm} -[{relation.type or '关联'}]-> {to}"
    quotes = [str(s.quote).strip() for s in relation.sources or [] if s and s.quote]
    quotes = [q for q in quotes if q]
    if not quotes:
        return head
    joined = "；".join(quotes)
    if len(joined) > _MAX_RELATION_QUOTES_CHARS:
        joined = joined[:_MAX_RELATION_QUOTES_CHARS] + "…"
    return f"{head}：{joined}"


def build_index_rows(
    graph_id: str,
    entities: Sequence[Entity],
    relations: Sequence[Relation],
) -> list[dict[str, Any]]:
    """组装向量行：实体全量 + 关系全量（幂等：行 id = ref_type:ref_id）。"""
    entity_names = {e.id: e.name for e in entities}
    rows: list[dict[str, Any]] = []
    for ent in entities:
        rows.append({
            "content": entity_vector_content(ent),
            "fields": {
                "ref_type": "entity",
                "ref_id": ent.id,
                "graph_id": graph_id,
                "title": ent.name,
                "entity_type": ent.type or "",
                "from_id": "",
                "to_id": "",
            },
        })
    for rel in relations:
        rows.append({
            "content": relation_vector_content(rel, entity_names),
            "fields": {
                "ref_type": "relation",
                "ref_id": rel.id,
                "graph_id": graph_id,
                "title": rel.type or "关联",
                "entity_type": "",
                "from_id": rel.from_entity_id,
                "to_id": rel.to_entity_id,
            },
        })
    return rows


class GraphVectorIndex:
    """集合删旧建新 + 全量嵌入写入（构建期调用；嵌入通道由调用方装配）。"""

    def __init__(
        self,
        engine_type: str = "milvus",
        embed_fn: Awaitable | None = None,
        dimension: int = 1024,
        collection_strategy: Any = None,
        store_strategy: Any = None,
        provider_config: dict[str, Any] | None = None,
    ):
        """engine_type 为引擎 slug（milvus|pgvector|dashvector）；持有实例行的
        调用方应传入 build_vector_config 结果，避免策略回退环境变量。"""
        self.engine_type = engine_type
        self.embed_fn = embed_fn
        self.dimension = int(dimension)
        self._collection_strategy = collection_strategy
        self._store_strategy = store_strategy
        self._provider_config = provider_config or {}

    def _collection(self) -> Any:
        if self._collection_strategy is None:
            from foundation.engine.provider.vector.collection.factory import (
                CollectionStrategyFactory,
            )

            self._collection_strategy = CollectionStrategyFactory.get_strategy(
                self.engine_type, self._provider_config
            )
        return self._collection_strategy

    def _store(self) -> Any:
        if self._store_strategy is None:
            from foundation.engine.provider.vector.factory import (
                VectorStoreStrategyFactory,
            )

            self._store_strategy = VectorStoreStrategyFactory.get_strategy(
                self.engine_type, self._provider_config
            )
        return self._store_strategy

    async def rebuild(
        self,
        graph_id: str,
        entities: Sequence[Entity],
        relations: Sequence[Relation],
        *,
        progress: Callable[[int, int, str], None] | None = None,
    ) -> dict[str, Any]:
        """删旧建新 + 全量嵌入写入；返回统计 {rows, entities, relations, collection}。"""
        if self.embed_fn is None:
            raise ValueError("embed_fn 未配置：图检索索引向量化需要嵌入通道")
        collection = graph_vector_collection_name(graph_id)
        rows = build_index_rows(graph_id, entities, relations)
        total = len(rows)
        logger.info("[图检索索引] 开始 graph=%s 集合=%s 行数=%d", graph_id, collection, total)

        # 幂等重建：存在则删（忽略不存在）
        coll = self._collection()
        try:
            coll.delete_collection(collection)
        except Exception as e:
            logger.warning("[图检索索引] 删旧集合失败（继续建新）: %s", e)
        from foundation.domains.pipeline.schemas.req.collection_req import (
            CollectionCreate,
        )

        coll.create_collection(CollectionCreate(
            name=collection,
            description=f"图检索索引向量（实体+关系，graph_id={graph_id}）",
            dimension=self.dimension,
            schema_fields=[dict(f) for f in GRAPH_SCHEMA_FIELDS],
        ))

        store = self._store()
        done = 0
        for start in range(0, total, _EMBED_BATCH):
            batch = rows[start : start + _EMBED_BATCH]
            vectors = await self.embed_fn([r["content"] for r in batch])
            items = []
            for row, vector in zip(batch, vectors, strict=False):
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
        logger.info("[图检索索引] 完成 集合=%s 行数=%d", collection, total)
        return {
            "collection": collection,
            "rows": total,
            "entities": len(entities),
            "relations": len(relations),
        }

    # ── 增量更新：实体/关系向量随图谱增量同步 ─────────────────────

    _EXIST_PAGE_SIZE = 1000

    def _row_key(self, fields: dict[str, Any]) -> str:
        """向量行确定键：与 rebuild 的 embedding_id 同构（ref_type:ref_id）。"""
        return f"{fields['ref_type']}:{fields['ref_id']}"

    def _load_existing_rows(self, collection: str, graph_id: str) -> dict[str, Any] | None:
        """分页拉取集合内本图的现存行：{row_key: (主键id, content)}。

        集合不存在（索引从未构建）返回 None——调用方据此跳过增量或回退全量。
        """
        store = self._store()
        existing: dict[str, Any] = {}
        page = 1
        try:
            while True:
                resp = store.query_vectors(
                    collection,
                    page=page,
                    page_size=self._EXIST_PAGE_SIZE,
                    expr=f'graph_id == "{graph_id}"',
                    output_fields=["embedding_id", "content"],
                )
                for item in resp.items:
                    key = str((item.custom_fields or {}).get("embedding_id") or "")
                    if key:
                        existing[key] = (item.id, item.content)
                if page >= max(int(getattr(resp, "total_pages", 1) or 1), 1):
                    break
                page += 1
            return existing
        except Exception as e:
            message = str(e)
            if "not exist" in message.lower() or "can't find collection" in message.lower() or "不存在" in message:
                return None
            raise

    async def apply_delta(
        self,
        graph_id: str,
        entities: Sequence[Entity],
        relations: Sequence[Relation],
        *,
        progress: Callable[[int, int, str], None] | None = None,
    ) -> dict[str, Any]:
        """增量对齐活图快照与集合现存行：新增/变更行重嵌入，消亡行删除。

        与 rebuild 的语义差异：不动未变化行（不重嵌入、不重建集合）；
        集合缺失时抛 ValueError 由调用方决策（自动维护链路跳过、手动触发回退全量）。
        返回 {mode, collection, rows, upserts, deletes, entities, relations}。
        """
        if self.embed_fn is None:
            raise ValueError("embed_fn 未配置：图检索索引向量化需要嵌入通道")
        collection = graph_vector_collection_name(graph_id)
        rows = build_index_rows(graph_id, entities, relations)
        desired = {self._row_key(r["fields"]): r for r in rows}
        existing = self._load_existing_rows(collection, graph_id)
        if existing is None:
            raise ValueError(
                f"图检索索引集合 {collection} 不存在：请先执行一次全量构建再增量同步"
            )

        to_delete_ids = [
            primary_id for key, (primary_id, _) in existing.items() if key not in desired
        ]
        to_upsert = [
            row for key, row in desired.items()
            if key not in existing or existing[key][1] != row["content"]
        ]
        if to_delete_ids:
            for i in range(0, len(to_delete_ids), _INSERT_BATCH):
                self._store().delete_vectors(collection, to_delete_ids[i : i + _INSERT_BATCH])
        done = 0
        for start in range(0, len(to_upsert), _EMBED_BATCH):
            batch = to_upsert[start : start + _EMBED_BATCH]
            vectors = await self.embed_fn([r["content"] for r in batch])
            items = []
            for row, vector in zip(batch, vectors, strict=False):
                fields = row["fields"]
                items.append({
                    "content": row["content"],
                    "vector": vector,
                    "embedding_id": f"{fields['ref_type']}:{fields['ref_id']}",
                    "word_count": len(row["content"]),
                    "dimension": self.dimension,
                    **fields,
                })
            for i in range(0, len(items), _INSERT_BATCH):
                self._store().batch_insert_vectors(
                    collection, items[i : i + _INSERT_BATCH], self.dimension,
                    enable_hybrid_search=False,
                )
            done += len(batch)
            if progress:
                progress(done, len(to_upsert), f"增量向量入库 {done}/{len(to_upsert)}")
        if to_delete_ids or to_upsert:
            self._store().flush(collection)
        logger.info(
            "[图检索索引] 增量完成 集合=%s 快照行=%d 新增/变更=%d 删除=%d",
            collection, len(rows), len(to_upsert), len(to_delete_ids),
        )
        return {
            "mode": "delta",
            "collection": collection,
            "rows": len(rows),
            "upserts": len(to_upsert),
            "deletes": len(to_delete_ids),
            "entities": len(entities),
            "relations": len(relations),
        }

    # ── 人工纠偏联动：单实体/关系级别 targeted 同步 ───────────────

    def _primary_ids_by_ref(self, collection: str, ref_ids: list[str]) -> list[str]:
        """按业务 ref_id 查向量行主键（ref_id 是 varchar 标量字段，主键是自增 id）。"""
        if not ref_ids:
            return []
        store = self._store()
        primary: list[str] = []
        for i in range(0, len(ref_ids), 50):
            part = ref_ids[i : i + 50]
            id_list = ", ".join(f'"{r}"' for r in part)
            try:
                resp = store.query_vectors(
                    collection, page=1, page_size=len(part),
                    expr=f"ref_id in [{id_list}]",
                    output_fields=["ref_id"],
                )
            except Exception as e:
                if "not exist" in str(e).lower() or "can't find collection" in str(e).lower():
                    return []  # 索引未构建，无需同步
                raise
            primary.extend(item.id for item in resp.items)
        return primary

    def remove_vector_rows(self, graph_id: str, ref_ids: list[str]) -> int:
        """纠偏删除联动：按实体/关系 id 删索引向量行；索引未构建时静默跳过。"""
        if not ref_ids:
            return 0
        collection = graph_vector_collection_name(graph_id)
        primary = self._primary_ids_by_ref(collection, ref_ids)
        if not primary:
            return 0
        deleted = self._store().delete_vectors(collection, primary)
        self._store().flush(collection)
        logger.info("[图检索索引] 纠偏删除同步 graph=%s 行数=%d", graph_id, deleted)
        return deleted

    async def upsert_vector_rows(
        self, graph_id: str,
        entities: Sequence[Entity], relations: Sequence[Relation],
    ) -> int:
        """纠偏编辑联动：重嵌入并覆盖指定实体/关系的索引向量行。

        行 id（embedding_id = ref_type:ref_id）不变，先删旧行再插入新行
        （Milvus 主键自增，无按业务键 upsert 语义）。索引未构建时静默跳过。
        """
        rows = build_index_rows(graph_id, entities, relations)
        if not rows or self.embed_fn is None:
            return 0
        collection = graph_vector_collection_name(graph_id)
        ref_ids = [r["fields"]["ref_id"] for r in rows]
        primary = self._primary_ids_by_ref(collection, ref_ids)
        if not primary and not self._collection_exists(collection):
            return 0  # 索引未构建：纠偏编辑无需同步
        if primary:
            self._store().delete_vectors(collection, primary)
        vectors = await self.embed_fn([r["content"] for r in rows])
        items = []
        for row, vector in zip(rows, vectors, strict=False):
            fields = row["fields"]
            items.append({
                "content": row["content"],
                "vector": vector,
                "embedding_id": f"{fields['ref_type']}:{fields['ref_id']}",
                "word_count": len(row["content"]),
                "dimension": self.dimension,
                **fields,
            })
        self._store().batch_insert_vectors(
            collection, items, self.dimension, enable_hybrid_search=False,
        )
        self._store().flush(collection)
        logger.info("[图检索索引] 纠偏编辑同步 graph=%s 行数=%d", graph_id, len(items))
        return len(items)

    def _collection_exists(self, collection: str) -> bool:
        try:
            self._store().query_vectors(
                collection, page=1, page_size=1, output_fields=["embedding_id"],
            )
            return True
        except Exception:
            return False

"""图谱文档级同步编排（ 增量三件套的执行层）。

职责：对一份知识库（graph_id=collection_name）的切块产物做文档级同步——
skip / 新增 / 更新（扣旧账→失效缓存→重抽）/ 对账清理（产物已消失）。

增量簿记（内容哈希 + schema 版本 + 计数快照）承载于该 KB 最新
``knowledge_operations(graph_build)`` 批次的 ``progress.document_ledger``
（阶段 5：graph_build_state 表退役，见 build/ledger.py）。图数据本身是
事实源，台账只是"是否需要重抽"的增量缓存与报告。

粒度决策（docs/g1b-complete-plan.md §6）：文档级重抽是主流做法
（MS GraphRAG update 等主流方案均文档级）；
「全篇重抽」只是逻辑边界——缓存键含块原文，未变块自动命中 0 token。

执行顺序（更新路径的正确性关键）：扣旧账（精确删除旧 doc_id 贡献）→
失效该文档缓存 → 全篇重抽 → 并集 upsert → 更新台账。
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# 哈希计算缓存：(path, mtime_ns, size) → hash。状态接口轮询时避免重复读全文件。
_hash_cache: dict[tuple, str] = {}


def content_hash_of_chunk_artifact(file_path: str | Path) -> str:
    """sha256(全部 document 行 content 序列)[:32]。

    只哈希切块内容、不含 metadata 行——metadata 里的时间戳/产物 id 变化
    不应触发重抽（flexible-graphrag 的"时间戳变内容同则跳过"语义）。
    """
    path = Path(file_path)
    try:
        stat = path.stat()
        cache_key = (str(path), stat.st_mtime_ns, stat.st_size)
        cached = _hash_cache.get(cache_key)
        if cached:
            return cached
    except OSError:
        return ""
    h = hashlib.sha256()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("type") == "document":
                h.update(str(row.get("content") or "").encode("utf-8"))
                h.update(b"\x00")
    digest = h.hexdigest()[:32]
    _hash_cache[cache_key] = digest
    return digest


@dataclass
class BuildState:
    """文档级构建状态视图（graph_build 批次 document_ledger 条目的内存形状）。

    只承载"图里没有、又必须记住"的字段：内容哈希、schema/提示词版本与计数快照。
    图里有没有这份文档的贡献一律以图数据为准（doc_presence / SOURCED_FROM）。
    """

    graph_id: str
    doc_key: str
    doc_id: str = ""
    artifact_id: str = ""
    file_path: str = ""
    content_hash: str = ""
    schema_version: str = ""
    windows_total: int = 0
    entity_count: int = 0
    relation_count: int = 0
    prompt_template_id: int = 0
    built_at: str = ""

    @property
    def collection_name(self) -> str:
        """兼容旧字段名（作用域 = graph_id）。"""
        return self.graph_id

    @staticmethod
    def from_props(graph_id: str, props: dict[str, Any]) -> BuildState:
        p = dict(props or {})
        return BuildState(
            graph_id=str(p.get("graph_id") or graph_id or ""),
            doc_key=str(p.get("doc_key") or ""),
            doc_id=str(p.get("doc_id") or ""),
            artifact_id=str(p.get("artifact_id") or ""),
            file_path=str(p.get("file_path") or ""),
            content_hash=str(p.get("content_hash") or ""),
            schema_version=str(p.get("schema_version") or ""),
            windows_total=int(p.get("windows_total") or 0),
            entity_count=int(p.get("entity_count") or p.get("node_count") or 0),
            relation_count=int(p.get("relation_count") or 0),
            prompt_template_id=int(p.get("prompt_template_id") or 0),
            built_at=str(p.get("built_at") or ""),
        )

    @staticmethod
    def from_ledger(graph_id: str, doc_id: str, entry: dict[str, Any]) -> BuildState:
        """document_ledger 条目 → BuildState（补 graph_id/doc_id 键）。"""
        return BuildState.from_props(
            graph_id, {**(entry or {}), "graph_id": graph_id, "doc_id": doc_id}
        )

    def to_props(self) -> dict[str, Any]:
        return {
            "graph_id": self.graph_id,
            "doc_key": self.doc_key,
            "doc_id": self.doc_id,
            "artifact_id": self.artifact_id,
            "file_path": self.file_path,
            "content_hash": self.content_hash,
            "schema_version": self.schema_version,
            "windows_total": self.windows_total,
            "entity_count": self.entity_count,
            "relation_count": self.relation_count,
            "prompt_template_id": self.prompt_template_id,
            "built_at": self.built_at,
        }

    def to_ledger_entry(self) -> dict[str, Any]:
        """→ document_ledger 条目（node_count 口径，阶段 5 台账形状）。"""
        return {
            "content_hash": self.content_hash,
            "schema_version": self.schema_version,
            "node_count": self.entity_count,
            "relation_count": self.relation_count,
            "doc_key": self.doc_key,
            "artifact_id": self.artifact_id,
            "file_path": self.file_path,
            "built_at": self.built_at,
        }


def load_build_states(
    collection_name: str, *, kb_id: int | None = None
) -> dict[str, BuildState]:
    """加载该作用域的增量簿记：KB 最新 graph_build 批次的 document_ledger。

    kb_id 优先（任务参数直携）；缺省按集合名反查归属 KB（激活修订
    collection_manifest）。无归属 KB / 无批次 → 空（全部按新文档构建）。
    """
    from foundation.domains.graph.services.build.ledger import (
        collection_to_kb_id,
        load_document_ledger,
    )
    from foundation.infra.database import get_sync_db

    db = get_sync_db()
    try:
        if not kb_id:
            kb_id = collection_to_kb_id(db, collection_name)
        ledger = load_document_ledger(db, kb_id) if kb_id else {}
    finally:
        db.close()
    return {
        doc_id: BuildState.from_ledger(collection_name, doc_id, entry)
        for doc_id, entry in ledger.items()
    }


@dataclass
class SyncItem:
    """单个文档的同步计划项。"""

    artifact_id: str
    doc_key: str
    doc_id: str = ""
    file_path: str = ""
    action: str = "build"  # build | rebuild | skip | cleanup
    reason: str = ""
    content_hash: str = ""
    state_doc_id: str = ""  # cleanup/rebuild 时旧贡献的 doc_id


@dataclass
class SyncResult:
    items: list[dict[str, Any]] = field(default_factory=list)
    entities: int = 0
    relations: int = 0
    llm_tokens: int = 0
    cache_hits: int = 0
    windows_total: int = 0
    skipped: int = 0
    cleaned: int = 0
    failed: int = 0
    dry_run: bool = False
    artifact_paths: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def plan_sync(
    states: dict[str, BuildState],
    artifacts: list[dict[str, Any]],
    schema_version: str,
    mode: str = "incremental",
    hash_fn=content_hash_of_chunk_artifact,
) -> list[SyncItem]:
    """生成同步计划。

    artifacts: [{artifact_id, doc_name, doc_id, file_path}]（切块产物登记行投影）
    mode: incremental（哈希一致跳过）/ rebuild（全部重抽）
    对账：state 有行而产物列表无此 doc_key 且产物文件已消失 → cleanup。
    """
    items: list[SyncItem] = []
    seen_ids = set()
    for art in artifacts:
        doc_id = str(art.get("doc_id") or "")
        if not doc_id or doc_id in seen_ids:
            continue  # 同文档多产物取最新一条（列表已按 id 倒序）
        seen_ids.add(doc_id)
        state = states.get(doc_id)
        item = SyncItem(
            artifact_id=str(art.get("artifact_id") or ""),
            doc_key=str(art.get("doc_name") or ""),
            doc_id=doc_id,
            file_path=str(art.get("file_path") or ""),
        )
        h = hash_fn(item.file_path)
        item.content_hash = h
        if mode == "rebuild":
            item.action = "rebuild" if state else "build"
            item.reason = "清空重建" if state else "新文档"
            item.state_doc_id = state.doc_id if state else ""
        elif state is None:
            item.action = "build"
            item.reason = "新文档"
        elif state.content_hash == h and state.schema_version == schema_version:
            item.action = "skip"
            item.reason = "内容与 schema 均未变"
        else:
            item.action = "rebuild"
            item.state_doc_id = state.doc_id
            if state.content_hash != h:
                item.reason = "内容已变更"
            else:
                item.reason = "schema/提示词版本变化"
        items.append(item)
    # 对账：state 有行、本轮产物里没有且文件确实不在了 → 清理图谱贡献
    for doc_id, state in states.items():
        if doc_id in seen_ids:
            continue
        if state.artifact_id and Path(state.file_path or "").exists():
            continue  # 文件还在（可能是分页没取到），不动
        items.append(SyncItem(
            artifact_id=state.artifact_id or "",
            doc_key=state.doc_key or doc_id,
            doc_id=state.doc_id or doc_id,
            action="cleanup",
            reason="切块产物已消失",
            state_doc_id=state.doc_id or doc_id,
        ))
    return items


class GraphSyncService:
    """文档级同步执行器：消费 SyncItem 计划，驱动抽取/删除/台账更新。"""

    def __init__(
        self,
        *,
        extract_service,  # GraphExtractService（已装配 adapter/cache/参数）
        storage,          # BaseGraphStorage（delete_by_doc_id / clear_graph）
        cache,            # LlmResponseCache | None
        schema_version: str,
        template_id: int | None = None,
        ledger_operation_id: int | None = None,  # 簿记写入目标批次（None=跳过）
    ):
        self.service = extract_service
        self.storage = storage
        self.cache = cache
        self.schema_version = schema_version
        self.template_id = int(template_id or 0)
        self.ledger_operation_id = (
            int(ledger_operation_id) if ledger_operation_id else None
        )

    async def run(
        self,
        collection_name: str,
        items: list[SyncItem],
        progress=None,
    ) -> SyncResult:

        result = SyncResult(dry_run=self.service.dry_run)
        total = len([i for i in items if i.action != "skip"])
        done = 0

        async def _notify(done_count: int, msg: str) -> None:
            if progress is None:
                return
            try:
                progressed = progress(done_count, max(total, 1), msg)
                if hasattr(progressed, "__await__"):
                    await progressed
            except Exception:
                pass

        for item in items:
            label = f"{item.doc_key}（{item.reason}）"
            if item.action == "skip":
                result.skipped += 1
                result.items.append({"doc": item.doc_key, "action": "skip"})
                continue
            try:
                if item.action == "cleanup":
                    await self._cleanup(collection_name, item)
                    result.cleaned += 1
                    result.items.append({"doc": item.doc_key, "action": "cleanup"})
                else:
                    if item.action == "rebuild" and item.state_doc_id:
                        # 更新路径先扣旧账：精确删除旧贡献 + 失效旧缓存
                        await self._cleanup(collection_name, item, keep_state=True)
                    res = await self.service.run(item.file_path, collection_name)
                    result.entities += int(res.get("entities", 0))
                    result.relations += int(res.get("relations", 0))
                    result.llm_tokens += int(res.get("llm_tokens", 0))
                    result.cache_hits += int(res.get("cache_hits", 0))
                    result.windows_total += int(res.get("windows_total", 0))
                    result.artifact_paths.append(str(res.get("artifact_path") or ""))
                    if not self.service.dry_run:
                        await self._upsert_state(collection_name, item, res)
                    result.items.append({
                        "doc": item.doc_key,
                        "action": item.action,
                        "entities": res.get("entities", 0),
                        "relations": res.get("relations", 0),
                        "llm_tokens": res.get("llm_tokens", 0),
                        "cache_hits": res.get("cache_hits", 0),
                        "counts": res.get("counts") or {},
                    })
            except Exception as e:
                result.failed += 1
                result.items.append({
                    "doc": item.doc_key, "action": item.action, "error": str(e)[:300],
                })
                logger.warning("[图谱同步] 文档失败 doc=%s 错误=%s", item.doc_key, e)
            finally:
                done += 1
                await _notify(done, f"{label} 完成（{done}/{max(total, 1)}）")
        return result

    async def _cleanup(
        self, collection_name: str, item: SyncItem, keep_state: bool = False
    ) -> None:
        """扣减文档图谱贡献 + 失效其缓存；keep_state=True 时保留台账（随后重写）。"""
        doc_id = item.state_doc_id or item.doc_id
        if not self.service.dry_run:
            await self._run_storage_delete(collection_name, doc_id)
        # 缓存只在「文档删除/清理」时失效；更新路径（keep_state=True）保留缓存，
        # 未变块继续命中 → 只对变更块计费（收口 P0-2）
        if not keep_state and not self.service.dry_run and self.cache is not None and doc_id:
            await self.cache.invalidate_by_docs([doc_id])
        if not keep_state and not self.service.dry_run:
            import asyncio

            if self.ledger_operation_id:
                from foundation.domains.graph.services.build.ledger import (
                    remove_document_entry,
                )

                await asyncio.to_thread(
                    remove_document_entry, self.ledger_operation_id, item.doc_id
                )

    async def _run_storage_delete(self, collection_name: str, doc_id: str) -> None:
        import asyncio

        await asyncio.to_thread(
            self.storage.delete_by_doc_id, collection_name, doc_id
        )

    async def _upsert_state(
        self, collection_name: str, item: SyncItem, res: dict[str, Any]
    ) -> None:
        """文档成功后更新批次台账条目（progress.document_ledger 整体赋新 dict）。"""
        import asyncio

        if not self.ledger_operation_id:
            logger.debug(
                "[图谱同步] 无台账批次可写 doc=%s（跳过簿记，不影响构建）",
                item.doc_key,
            )
            return
        state = BuildState(
            graph_id=collection_name,
            doc_key=item.doc_key,
            doc_id=item.doc_id,
            artifact_id=item.artifact_id,
            file_path=item.file_path,
            content_hash=item.content_hash,
            schema_version=self.schema_version,
            windows_total=int(res.get("windows_total", 0) or 0),
            entity_count=int(res.get("entities", 0) or 0),
            relation_count=int(res.get("relations", 0) or 0),
            prompt_template_id=self.template_id or 0,
            built_at=datetime.now().isoformat(timespec="seconds"),
        )
        from foundation.domains.graph.services.build.ledger import (
            update_document_entry,
        )

        await asyncio.to_thread(
            update_document_entry,
            self.ledger_operation_id,
            item.doc_id,
            state.to_ledger_entry(),
        )

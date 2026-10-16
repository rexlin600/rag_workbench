"""文档级图谱增量簿记（阶段 5：graph_build_state 表退役）。

台账事实源迁移：``knowledge_operations``（operation_type='graph_build'）的
``progress.document_ledger``——不再有独立状态表，也不写图内节点：

::

    {doc_id: {content_hash, schema_version, node_count, relation_count,
              doc_key, artifact_id, file_path, built_at}}

- doc_id 与阶段 3 chunk_artifact_lookup 同键（切块 JSONL metadata.doc_id），
  增量计划 / 图内扣账 / 缓存失效都以该 ID 为键；
- content_hash/schema_version 为增量判定四件套之二，node_count/relation_count
  是入图计数快照（对账兜底）；doc_key/artifact_id/file_path/built_at 供
  对账豁免（产物文件还在则不 cleanup）与展示；
- 读取：该 KB 最新一条 succeeded/partial/running 批次（按 id 倒序取第一条）；
- 写入：批次执行期逐文档更新（progress JSONB 整体赋新 dict 保证 ORM 感知）；
  批次创建时从上一条终态批次种子全量 ledger，保证跨批次增量判定不空转。

读写走同步 session（async 调用方用 asyncio.to_thread 包裹）；写入用
独立短事务（get_sync_db），不与构建会话共享事务。
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from foundation.infra.database import get_sync_db

logger = logging.getLogger(__name__)

#: progress 中的台账键
LEDGER_KEY = "document_ledger"

#: 增量计划可读的批次状态（running 批次的台账已被种子/逐文档写入）
READABLE_STATUSES = ("succeeded", "partial", "running")
#: 可承接写入的批次状态（queued/running/verifying 的 progress 可继续更新）
WRITABLE_STATUSES = ("queued", "running", "verifying")
#: 批次创建时的种子来源（终态批次）
SEED_STATUSES = ("succeeded", "partial")


def _latest_operation(session, kb_id: int, statuses: tuple[str, ...]):
    """该 KB 最新一条指定状态的 graph_build 批次（id 倒序取第一条）。"""
    from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation

    if not kb_id:
        return None
    return (
        session.execute(
            select(KnowledgeOperation)
            .where(
                KnowledgeOperation.knowledge_base_id == int(kb_id),
                KnowledgeOperation.operation_type == "graph_build",
                KnowledgeOperation.status.in_(statuses),
            )
            .order_by(KnowledgeOperation.id.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )


async def _latest_operation_async(session, kb_id: int, statuses: tuple[str, ...]):
    """异步版（AsyncSession 由调用方注入）。"""
    from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation

    if not kb_id:
        return None
    rows = (
        await session.execute(
            select(KnowledgeOperation)
            .where(
                KnowledgeOperation.knowledge_base_id == int(kb_id),
                KnowledgeOperation.operation_type == "graph_build",
                KnowledgeOperation.status.in_(statuses),
            )
            .order_by(KnowledgeOperation.id.desc())
            .limit(1)
        )
    ).scalars()
    return rows.first()


def ledger_of(operation) -> dict[str, dict[str, Any]]:
    """批次行 → document_ledger（缺省/损坏回退空 dict）。"""
    if operation is None:
        return {}
    raw = ((operation.progress or {}).get(LEDGER_KEY)) or {}
    return {
        str(doc_id): dict(entry)
        for doc_id, entry in raw.items()
        if isinstance(entry, dict)
    }


# ─── 读取 ───────────────────────────────────────────────────────────────────


def load_document_ledger(session, kb_id: int | None) -> dict[str, dict[str, Any]]:
    """KB → 最新可读批次的 document_ledger（同步 session 由调用方注入）。"""
    op = _latest_operation(session, kb_id, READABLE_STATUSES)
    return ledger_of(op)


async def load_document_ledger_async(session, kb_id: int | None) -> dict[str, dict[str, Any]]:
    """异步版（async session 由调用方注入）。"""
    op = await _latest_operation_async(session, kb_id, READABLE_STATUSES)
    return ledger_of(op)


def seed_ledger(session, kb_id: int) -> dict[str, dict[str, Any]]:
    """上一条终态批次的 ledger（start_build 种子用；无历史返回空）。"""
    op = _latest_operation(session, kb_id, SEED_STATUSES)
    return ledger_of(op)


async def seed_ledger_async(session, kb_id: int) -> dict[str, dict[str, Any]]:
    """种子读取异步版（AsyncSession 由调用方注入）。"""
    op = await _latest_operation_async(session, kb_id, SEED_STATUSES)
    return ledger_of(op)


# ─── 写入（独立短事务，progress JSONB 整体赋新 dict）────────────────────────


def update_document_entry(operation_id: int, doc_id: str, entry: dict[str, Any]) -> bool:
    """更新批次台账的单文档条目；批次不存在返回 False。"""
    from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation

    session = get_sync_db()
    try:
        op = session.get(KnowledgeOperation, int(operation_id))
        if op is None or op.operation_type != "graph_build":
            logger.warning("[图谱台账] 写入目标批次不存在 operation=%s", operation_id)
            return False
        ledger = ledger_of(op)
        ledger[str(doc_id)] = dict(entry or {})
        progress = dict(op.progress or {})
        progress[LEDGER_KEY] = ledger
        op.progress = progress
        session.commit()
        return True
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def remove_document_entry(operation_id: int, doc_id: str) -> bool:
    """删除批次台账的单文档条目（cleanup / 产物消失对账）；无条目返回 False。"""
    from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation

    session = get_sync_db()
    try:
        op = session.get(KnowledgeOperation, int(operation_id))
        if op is None or op.operation_type != "graph_build":
            return False
        ledger = ledger_of(op)
        if str(doc_id) not in ledger:
            return False
        del ledger[str(doc_id)]
        progress = dict(op.progress or {})
        progress[LEDGER_KEY] = ledger
        op.progress = progress
        session.commit()
        return True
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def resolve_write_target(
    kb_id: int | None, prefer_operation_id: int | None = None
) -> int | None:
    """台账写入目标批次：优先显式批次 ID（build_id）；否则该 KB 最新可写批次。

    DAG 富化路径不带 build_id——若恰有在跑批次则并入该批次台账；
    无可写批次返回 None（调用方跳过台账写入，仅损失增量记忆不损失正确性：
    并集 upsert 按确定性 ID 合并，缺账只多花一次抽取成本）。
    """
    if prefer_operation_id:
        return int(prefer_operation_id)
    if not kb_id:
        return None
    session = get_sync_db()
    try:
        op = _latest_operation(session, kb_id, WRITABLE_STATUSES)
        return int(op.id) if op is not None else None
    finally:
        session.close()


# ─── 作用域发现（kb 域：knowledge_operations → kb_id → 集合作用域）──────────


def collection_to_kb_id(session, collection_name: str | None) -> int | None:
    """集合名 → 归属 KB（激活修订 collection_manifest 的 name 匹配）。

    与 graph_route_resolver / graph_orchestrator 的反查口径一致。
    """
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    name = str(collection_name or "").strip()
    if not name:
        return None
    rows = session.execute(
        select(KnowledgeBase.id, KnowledgeIndexRevision.collection_manifest)
        .join(
            KnowledgeIndexRevision,
            KnowledgeIndexRevision.id == KnowledgeBase.active_index_revision_id,
        )
        .where(KnowledgeBase.deleted_flag.is_(False))
    ).all()
    for kb_id, manifest in rows:
        if any(
            isinstance(m, dict) and m.get("name") == name for m in (manifest or [])
        ):
            return int(kb_id)
    return None


def kb_graph_scope(session, kb_id: int) -> str | None:
    """KB → 图谱作用域（激活修订 manifest 的 primary 集合名；缺省回退
    kb 配置的 graph_namespace，再缺省回退 kb_{id}）。"""
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    kb = session.get(KnowledgeBase, int(kb_id))
    if kb is None or not kb.active_index_revision_id:
        return None
    manifest = (
        session.get(KnowledgeIndexRevision, kb.active_index_revision_id)
    ).collection_manifest or []
    primary = next(
        (
            str(m.get("name"))
            for m in manifest
            if isinstance(m, dict) and m.get("role") == "primary" and m.get("name")
        ),
        None,
    )
    if primary:
        return primary
    cfg = (
        session.execute(
            select(KnowledgeBaseConfig.graph_namespace).where(
                KnowledgeBaseConfig.knowledge_base_id == int(kb_id)
            )
        )
    ).scalar_one_or_none()
    return str(cfg) if cfg else f"kb_{int(kb_id)}"


def _kb_ids_with_operations(session) -> list[int]:
    from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation

    rows = session.execute(
        select(KnowledgeOperation.knowledge_base_id)
        .where(
            KnowledgeOperation.operation_type == "graph_build",
            KnowledgeOperation.status.in_(READABLE_STATUSES),
        )
        .distinct()
    ).all()
    return sorted({int(r[0]) for r in rows})


def ledger_scopes(session) -> list[str]:
    """台账已知作用域（有可读 graph_build 批次的 KB → primary 集合名）。"""
    out: set[str] = set()
    for kb_id in _kb_ids_with_operations(session):
        scope = kb_graph_scope(session, kb_id)
        if scope:
            out.add(scope)
    return sorted(out)


def ledger_by_scope(session) -> dict[str, dict[str, dict[str, Any]]]:
    """全部台账按作用域分组：{scope: {doc_id: entry}}（一文档可建入多库）。"""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for kb_id in _kb_ids_with_operations(session):
        scope = kb_graph_scope(session, kb_id)
        if not scope:
            continue
        ledger = load_document_ledger(session, kb_id)
        if ledger:
            out[scope] = ledger
    return out


def collection_ledger(session, collection_name: str) -> dict[str, dict[str, Any]]:
    """单作用域台账：{doc_id: entry}（集合名反查 KB 后读最新批次）。"""
    kb_id = collection_to_kb_id(session, collection_name)
    if not kb_id:
        return {}
    return load_document_ledger(session, kb_id)

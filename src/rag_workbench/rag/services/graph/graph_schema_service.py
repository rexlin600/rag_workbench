"""图谱词表解析与 CRUD（G1 收口 P0-10）。

解析优先级（§4.4）：本库覆盖行 > 全局预设 > ontology.yaml 兜底。
- 全局预设（collection_name=''）：required=true 或 enabled=true 的词条直接生效；
- 本库覆盖（collection_name=<库>）：按 (kind,label) 覆盖 enabled/deleted/描述，或新增本库独有词条；
- request：本次构建表单临时新增（含所选 pack），最后并入。
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import select

from rag_workbench.rag.models.graph_schema_type import GraphSchemaType

logger = logging.getLogger(__name__)

KINDS = ("entity", "relation")


def to_public(row: GraphSchemaType) -> Dict[str, Any]:
    return {
        "id": row.id,
        "collection_name": row.collection_name,
        "kind": row.kind,
        "label": row.label,
        "description": row.description,
        "examples": list(row.examples or []),
        "source_hint": list(row.source_hint or []),
        "target_hint": list(row.target_hint or []),
        "origin": row.origin,
        "enabled": bool(row.enabled),
        "deleted_flag": bool(row.deleted_flag),
        "pack": row.pack,
        "required": bool(row.required),
        "sort_order": int(row.sort_order or 0),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _term(row: GraphSchemaType) -> Dict[str, Any]:
    term: Dict[str, Any] = {"label": row.label}
    for k in ("description", "examples", "source_hint", "target_hint", "pack"):
        v = getattr(row, k, None)
        if v:
            term[k] = list(v) if isinstance(v, list) else v
    return term


def _merge_request(
    base: List[Dict[str, Any]],
    request,
    lookup: Optional[Dict[Any, GraphSchemaType]] = None,
    kind: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """request 临时词条并入 base；命中词表行时带回完整描述/示例（构建弹窗勾选领域包场景）。"""
    out = list(base)
    seen = {str(t.get("label") or "").lower() for t in out if t.get("label")}
    for item in request or []:
        if isinstance(item, dict):
            label = str(item.get("label") or item.get("type") or "").strip()
        else:
            label = str(item).strip()
        key = label.lower()
        if not label or key in seen:
            continue
        seen.add(key)
        row = lookup.get((kind, key)) if lookup is not None and kind else None
        if row is not None:
            out.append(_term(row))
        else:
            out.append(dict(item) if isinstance(item, dict) else {"label": label})
    return out


def _ontology_terms() -> Dict[str, List[Dict[str, Any]]]:
    from rag_workbench.rag.services.graph.ontology_loader import load_ontology_terms

    return load_ontology_terms()


def list_schema_types(
    db,
    collection_name: Optional[str] = None,
    *,
    kind: Optional[str] = None,
    include_deleted: bool = False,
) -> List[GraphSchemaType]:
    stmt = select(GraphSchemaType)
    if not include_deleted:
        stmt = stmt.where(GraphSchemaType.deleted_flag == False)  # noqa: E712
    if collection_name is not None:
        stmt = stmt.where(GraphSchemaType.collection_name == collection_name)
    if kind:
        stmt = stmt.where(GraphSchemaType.kind == kind)
    stmt = stmt.order_by(GraphSchemaType.kind, GraphSchemaType.sort_order, GraphSchemaType.label)
    return list(db.execute(stmt).scalars().all())


def resolve_vocabulary(
    db,
    collection_name: str,
    *,
    request_entity_types=None,
    request_relation_types=None,
) -> Dict[str, List[Dict[str, Any]]]:
    """解析构建用词表（冻结快照由 GraphExtractService 完成）。"""
    scope = collection_name or ""
    try:
        rows = list(
            db.execute(
                select(GraphSchemaType).where(
                    GraphSchemaType.deleted_flag == False,  # noqa: E712
                    GraphSchemaType.collection_name.in_(["", scope]),
                )
            ).scalars().all()
        )
    except Exception as e:  # 表不存在/DB 不可用 → 回退 ontology
        logger.warning("[词表] 读取 graph_schema_type 失败，回退 ontology：%s", e)
        terms = _ontology_terms()
        return {
            "entity_types": _merge_request(terms["entity_types"], request_entity_types),
            "relation_types": _merge_request(terms["relation_types"], request_relation_types),
        }

    globals_ = [r for r in rows if (r.collection_name or "") == ""]
    overrides = {
        (r.kind, (r.label or "").lower()): r
        for r in rows
        if scope and (r.collection_name or "") == scope
    }
    # 全部未删行按 (kind, label) 索引：request 勾选的停用词条也能带回完整元数据
    lookup = {(r.kind, (r.label or "").lower()): r for r in rows if (r.label or "").strip()}

    def _resolve(kind: str, request) -> List[Dict[str, Any]]:
        chosen: Dict[str, GraphSchemaType] = {}
        for r in globals_:
            if r.kind == kind and (r.required or r.enabled):
                chosen[(r.label or "").lower()] = r
        for (k, key), r in overrides.items():
            if k != kind:
                continue
            if r.enabled:
                chosen[key] = r
            else:
                chosen.pop(key, None)
        chosen_sorted = sorted(chosen.values(), key=lambda r: (r.sort_order or 0, r.label or ""))
        return _merge_request([_term(r) for r in chosen_sorted], request, lookup, kind)

    ent = _resolve("entity", request_entity_types)
    rel = _resolve("relation", request_relation_types)
    if not ent and not rel:
        terms = _ontology_terms()
        return {
            "entity_types": _merge_request(terms["entity_types"], request_entity_types),
            "relation_types": _merge_request(terms["relation_types"], request_relation_types),
        }
    return {"entity_types": ent, "relation_types": rel}


def upsert_schema_type(
    db,
    *,
    collection_name: str = "",
    kind: str,
    label: str,
    description: Optional[str] = None,
    examples: Optional[List[str]] = None,
    source_hint: Optional[List[str]] = None,
    target_hint: Optional[List[str]] = None,
    origin: str = "user",
    enabled: bool = True,
    pack: str = "base",
    required: bool = False,
    sort_order: int = 0,
) -> GraphSchemaType:
    if kind not in KINDS:
        raise ValueError(f"kind 必须是 {KINDS}")
    label = str(label or "").strip()
    if not label:
        raise ValueError("label 不能为空")
    scope = collection_name or ""
    row = db.execute(
        select(GraphSchemaType).where(
            GraphSchemaType.collection_name == scope,
            GraphSchemaType.kind == kind,
            GraphSchemaType.label == label,
        )
    ).scalars().first()
    if row is not None and row.required and not enabled:
        raise ValueError("预设必填词条不可停用（required=true）")
    if row is None:
        row = GraphSchemaType(collection_name=scope, kind=kind, label=label)
        db.add(row)
    row.description = description
    row.examples = list(examples or [])
    row.source_hint = list(source_hint or [])
    row.target_hint = list(target_hint or [])
    row.origin = origin or "user"
    row.enabled = bool(enabled)
    row.deleted_flag = False  # upsert 命中软删行 → revive
    row.pack = pack or "base"
    row.required = bool(required)
    row.sort_order = int(sort_order or 0)
    db.commit()
    db.refresh(row)
    return row


def soft_delete_schema_type(db, type_id: int) -> bool:
    row = db.get(GraphSchemaType, int(type_id))
    if row is None:
        return False
    if row.required:
        raise ValueError("预设必填词条不可删除（required=true）")
    row.deleted_flag = True
    row.enabled = False
    db.commit()
    return True


def promote_schema_type(db, type_id: int) -> Optional[GraphSchemaType]:
    row = db.get(GraphSchemaType, int(type_id))
    if row is None:
        return None
    row.origin = "promoted"
    row.enabled = True
    row.deleted_flag = False
    db.commit()
    db.refresh(row)
    return row

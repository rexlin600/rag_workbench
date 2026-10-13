"""图谱词表解析与 CRUD。

解析优先级（§4.4）：本库覆盖行 > 全局预设 > ontology.yaml 兜底。
- 全局预设（collection_name=''）：required=true 或 enabled=true 的词条直接生效；
- 本库覆盖（collection_name=<库>）：按 (kind,label) 覆盖 enabled/deleted/描述，或新增本库独有词条；
- request：本次构建表单临时新增（含所选 pack），最后并入。
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from foundation.domains.graph.models.graph_schema_type import GraphSchemaType

logger = logging.getLogger(__name__)

KINDS = ("entity", "relation")


def to_public(row: GraphSchemaType) -> dict[str, Any]:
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
        "display_config": dict(row.display_config) if row.display_config else None,
        "sort_order": int(row.sort_order or 0),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _term(row: GraphSchemaType) -> dict[str, Any]:
    term: dict[str, Any] = {"label": row.label}
    for k in ("description", "examples", "source_hint", "target_hint", "pack"):
        v = getattr(row, k, None)
        if v:
            term[k] = list(v) if isinstance(v, list) else v
    return term


def _merge_request(
    base: list[dict[str, Any]],
    request,
    lookup: dict[Any, GraphSchemaType] | None = None,
    kind: str | None = None,
) -> list[dict[str, Any]]:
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


def _ontology_terms() -> dict[str, list[dict[str, Any]]]:
    from foundation.domains.graph.services.ontology.loader import load_ontology_terms

    return load_ontology_terms()


def list_schema_types(
    db,
    collection_name: str | None = None,
    *,
    kind: str | None = None,
    include_deleted: bool = False,
) -> list[GraphSchemaType]:
    stmt = select(GraphSchemaType)
    if not include_deleted:
        stmt = stmt.where(GraphSchemaType.deleted_flag == False)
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
) -> dict[str, list[dict[str, Any]]]:
    """解析构建用词表（冻结快照由 GraphExtractService 完成）。"""
    scope = collection_name or ""
    try:
        rows = list(
            db.execute(
                select(GraphSchemaType).where(
                    GraphSchemaType.deleted_flag == False,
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

    def _resolve(kind: str, request) -> list[dict[str, Any]]:
        chosen: dict[str, GraphSchemaType] = {}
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
    description: str | None = None,
    examples: list[str] | None = None,
    source_hint: list[str] | None = None,
    target_hint: list[str] | None = None,
    origin: str = "user",
    enabled: bool = True,
    pack: str = "base",
    required: bool = False,
    sort_order: int = 0,
    display_config: dict[str, Any] | None = None,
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
    # display_config：显式传 None 视为未设置（保留原值）；传 {} 清空
    if display_config is not None:
        row.display_config = dict(display_config) or None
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


def promote_schema_type(db, type_id: int) -> GraphSchemaType | None:
    row = db.get(GraphSchemaType, int(type_id))
    if row is None:
        return None
    row.origin = "promoted"
    row.enabled = True
    row.deleted_flag = False
    db.commit()
    db.refresh(row)
    return row


# ── 管理页分页视图（合并视图 + 过滤 + 排序）──────────────────

VIEW_ORIGIN_ORDER = {"preset": 0, "user": 1, "promoted": 2, "observed": 3}
VIEW_PACK_ORDER = ["base", "news", "policy", "legal", "novel", "corporate", "tech", "intro"]


def _schema_view(
    g: GraphSchemaType | None,
    o: GraphSchemaType | None,
    *,
    owned: bool,
    eff: bool,
    overridden: bool,
    required: bool,
) -> dict[str, Any]:
    row = o if o is not None else g
    return {
        "global": to_public(g) if g is not None else None,
        "override": to_public(o) if o is not None else None,
        "row": to_public(row),
        "owned": owned,
        "eff_enabled": bool(eff),
        "overridden": bool(overridden),
        "required": bool(required),
    }


def list_schema_views(
    db,
    scope: str = "",
    *,
    kind: str | None = None,
    pack: str | None = None,
    origin: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """管理页分页查询，按 (来源, 领域包, 词条) 排序。

    - scope=""：仅全局预设行；
    - scope=<库>：合并视图（本库覆盖行 ⊕ 未覆盖的全局行，全局行可写该库覆盖）；
    - scope="__all__"：全部平铺（全局预设行 + 各库覆盖行各占一行）。
    """
    globals_ = list_schema_types(db, collection_name="", kind=kind)

    views: list[dict[str, Any]] = []
    if scope == "__all__":
        lib_rows = [
            r
            for r in list_schema_types(db, collection_name=None, kind=kind)
            if (r.collection_name or "") != ""
        ]
        by_key = {(g.kind, g.label): g for g in globals_}
        for g in globals_:
            views.append(
                _schema_view(g, None, owned=True, eff=g.required or g.enabled, overridden=False, required=g.required)
            )
        for o in lib_rows:
            g = by_key.get((o.kind, o.label))
            views.append(
                _schema_view(g, o, owned=True, eff=o.enabled, overridden=g is not None, required=False)
            )
        overrides = lib_rows
    else:
        overrides = list_schema_types(db, collection_name=scope, kind=kind) if scope else []
        if scope:
            by_key = {(g.kind, g.label): g for g in globals_}
            covered = set()
            for o in overrides:
                covered.add((o.kind, o.label))
                g = by_key.get((o.kind, o.label))
                views.append(
                    _schema_view(g, o, owned=True, eff=o.enabled, overridden=g is not None, required=False)
                )
            for g in globals_:
                if (g.kind, g.label) in covered:
                    continue
                views.append(
                    _schema_view(
                        g, None, owned=False, eff=g.required or g.enabled, overridden=False, required=g.required
                    )
                )
        else:
            for g in globals_:
                views.append(
                    _schema_view(g, None, owned=True, eff=g.required or g.enabled, overridden=False, required=g.required)
                )

    # 统计口径：当前作用域 + 类型（不含 pack/来源/关键字过滤）
    stats = {
        "total": len(views),
        "enabled": sum(1 for v in views if v["eff_enabled"]),
        "required": sum(1 for v in views if v["required"]),
        "overrides": len(overrides),
    }

    kw = (search or "").strip().lower()

    def _match(v: dict[str, Any]) -> bool:
        r = v["row"]
        if pack and r["pack"] != pack:
            return False
        if origin and r["origin"] != origin:
            return False
        if kw:
            hay = " ".join([r["label"] or "", r["description"] or "", *[str(e) for e in r["examples"] or []]])
            if kw not in hay.lower():
                return False
        return True

    filtered = [v for v in views if _match(v)]

    def _sort_key(v: dict[str, Any]) -> tuple:
        r = v["row"]
        origin_rank = VIEW_ORIGIN_ORDER.get(r["origin"], len(VIEW_ORIGIN_ORDER))
        pack_rank = VIEW_PACK_ORDER.index(r["pack"]) if r["pack"] in VIEW_PACK_ORDER else len(VIEW_PACK_ORDER)
        return (origin_rank, pack_rank, r["label"] or "")

    filtered.sort(key=_sort_key)

    total = len(filtered)
    current = max(page, 1)
    items = filtered[(current - 1) * page_size : current * page_size]

    scope_rows = db.execute(
        select(GraphSchemaType.collection_name)
        .where(
            GraphSchemaType.deleted_flag == False,
            GraphSchemaType.collection_name != "",
        )
        .distinct()
        .order_by(GraphSchemaType.collection_name)
    ).scalars().all()

    return {
        "items": items,
        "total": total,
        "page": current,
        "page_size": page_size,
        "stats": stats,
        "scopes": list(scope_rows),
    }

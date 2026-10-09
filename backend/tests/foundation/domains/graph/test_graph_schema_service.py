"""图谱词表解析与 CRUD（P0-10）：优先级 / revive / 软删 / 提升 / ontology 兜底。"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from foundation.domains.graph.models.graph_schema_type import GraphSchemaType
from foundation.domains.graph.services.ontology.schema_service import (
    list_schema_types,
    list_schema_views,
    promote_schema_type,
    resolve_vocabulary,
    soft_delete_schema_type,
    upsert_schema_type,
)


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'schema.db'}")
    SQLModel.metadata.create_all(engine, tables=[GraphSchemaType.__table__])
    factory = sessionmaker(bind=engine)
    with factory() as s:
        yield s
    engine.dispose()


def _seed_globals(db):
    upsert_schema_type(db, collection_name="", kind="entity", label="人物", description="自然人", required=True, pack="base", sort_order=1)
    upsert_schema_type(db, collection_name="", kind="entity", label="组织", description="公司/机构", enabled=True, pack="base", sort_order=2)
    upsert_schema_type(db, collection_name="", kind="entity", label="丹药", description="丹药", enabled=False, pack="novel", sort_order=3)
    upsert_schema_type(db, collection_name="", kind="relation", label="任职", description="人物在组织任职", required=True, source_hint=["人物"], target_hint=["组织"], sort_order=1)


def test_resolve_global_override_and_request(db):
    _seed_globals(db)
    # 全局：required 人物 + enabled 组织；enabled=False 的丹药不进
    v = resolve_vocabulary(db, "kb")
    labels = [t["label"] for t in v["entity_types"]]
    assert {"人物", "组织"} <= set(labels) and "丹药" not in labels
    assert any(t.get("description") for t in v["entity_types"])
    assert any(t.get("source_hint") for t in v["relation_types"])

    # 本库稀疏覆盖：禁用组织 / 启用丹药 / 新增法宝
    upsert_schema_type(db, collection_name="kb", kind="entity", label="组织", enabled=False)
    upsert_schema_type(db, collection_name="kb", kind="entity", label="丹药", enabled=True)
    upsert_schema_type(db, collection_name="kb", kind="entity", label="法宝", enabled=True)
    labels = [t["label"] for t in resolve_vocabulary(db, "kb")["entity_types"]]
    assert "组织" not in labels and {"丹药", "法宝", "人物"} <= set(labels)

    # request 追加（本次构建临时新增）
    labels = [t["label"] for t in resolve_vocabulary(db, "kb", request_entity_types=["自定义类型"])["entity_types"]]
    assert "自定义类型" in labels


def test_upsert_revive_soft_delete_promote(db):
    row = upsert_schema_type(db, collection_name="", kind="entity", label="丹药", enabled=False, origin="observed")
    assert soft_delete_schema_type(db, row.id) is True
    assert list_schema_types(db, collection_name="", include_deleted=False) == []

    # upsert 命中软删行 → revive，不新增
    row2 = upsert_schema_type(db, collection_name="", kind="entity", label="丹药", enabled=True, origin="user")
    assert row2.id == row.id and row2.deleted_flag is False

    promoted = promote_schema_type(db, row.id)
    assert promoted.origin == "promoted" and promoted.enabled is True


def test_resolve_falls_back_to_ontology_when_empty(db):
    v = resolve_vocabulary(db, "kb")
    assert any(t["label"] == "人物" for t in v["entity_types"])
    assert any(t["label"] == "位于" for t in v["relation_types"])


def test_request_label_matches_disabled_row_keeps_metadata(db):
    """构建弹窗勾选停用的领域包词条：并入词表时带回完整描述/示例（不带裸 label）。"""
    _seed_globals(db)
    v = resolve_vocabulary(db, "kb", request_entity_types=["丹药"])
    dan = next(t for t in v["entity_types"] if t["label"] == "丹药")
    assert dan.get("description") == "丹药" and dan.get("pack") == "novel"

    # 未入库的自定义词条保持裸 label
    v2 = resolve_vocabulary(db, "kb", request_entity_types=["自定义类型"])
    custom = next(t for t in v2["entity_types"] if t["label"] == "自定义类型")
    assert "description" not in custom


def test_required_row_protected_from_delete_and_disable(db):
    row = upsert_schema_type(
        db, collection_name="", kind="relation", label="位于",
        description="防孤儿", required=True, sort_order=1,
    )
    with pytest.raises(ValueError):
        soft_delete_schema_type(db, row.id)
    with pytest.raises(ValueError):
        upsert_schema_type(db, collection_name="", kind="relation", label="位于", enabled=False, required=True)


def test_list_schema_views_order_and_pagination(db):
    upsert_schema_type(db, collection_name="", kind="entity", label="丙词条", origin="observed", enabled=False, pack="news", sort_order=1)
    upsert_schema_type(db, collection_name="", kind="entity", label="乙词条", origin="user", enabled=True, pack="news", sort_order=2)
    upsert_schema_type(db, collection_name="", kind="entity", label="甲词条", origin="preset", required=True, pack="base", sort_order=3)
    upsert_schema_type(db, collection_name="", kind="relation", label="任职", required=True, pack="base", sort_order=1)

    res = list_schema_views(db, "", kind="entity", page=1, page_size=2)
    # 排序：来源（preset < user < observed）→ 领域包（base < news）→ 词条
    assert [v["row"]["label"] for v in res["items"]] == ["甲词条", "乙词条"]
    assert res["total"] == 3 and res["stats"]["total"] == 3 and res["stats"]["required"] == 1
    assert list_schema_views(db, "", kind="entity", page=2, page_size=2)["items"][0]["row"]["label"] == "丙词条"
    assert res["scopes"] == []

    # 关键字过滤命中描述
    hit = list_schema_views(db, "", kind="entity", search="乙")
    assert [v["row"]["label"] for v in hit["items"]] == ["乙词条"]


def test_list_schema_views_library_merge(db):
    upsert_schema_type(db, collection_name="", kind="entity", label="人物", required=True, pack="base", sort_order=1)
    upsert_schema_type(db, collection_name="", kind="entity", label="丹药", enabled=False, pack="novel", sort_order=2)
    upsert_schema_type(db, collection_name="kb", kind="entity", label="丹药", enabled=True, pack="novel", origin="user")
    upsert_schema_type(db, collection_name="kb", kind="entity", label="法宝", enabled=True, pack="novel", origin="user")

    res = list_schema_views(db, "kb", kind="entity", page=1, page_size=10)
    views = {v["row"]["label"]: v for v in res["items"]}
    assert views["丹药"]["owned"] and views["丹药"]["overridden"] and views["丹药"]["eff_enabled"]
    assert views["人物"]["owned"] is False and views["人物"]["eff_enabled"] and views["人物"]["required"]
    assert views["法宝"]["owned"] and not views["法宝"]["overridden"]
    assert res["stats"] == {"total": 3, "enabled": 3, "required": 1, "overrides": 2}
    assert res["scopes"] == ["kb"]


def test_list_schema_views_all_scopes_flat(db):
    upsert_schema_type(db, collection_name="", kind="entity", label="人物", required=True, pack="base", sort_order=1)
    upsert_schema_type(db, collection_name="", kind="entity", label="丹药", enabled=False, pack="novel", sort_order=2)
    upsert_schema_type(db, collection_name="kb", kind="entity", label="丹药", enabled=True, pack="novel", origin="user")
    upsert_schema_type(db, collection_name="kb", kind="entity", label="法宝", enabled=True, pack="novel", origin="user")

    res = list_schema_views(db, "__all__", kind="entity", page=1, page_size=10)
    # 平铺：丹药全局行与 kb 覆盖行各占一行
    dan = [v for v in res["items"] if v["row"]["label"] == "丹药"]
    assert len(dan) == 2
    g_dan = next(v for v in dan if (v["row"]["collection_name"] or "") == "")
    assert g_dan["owned"] and not g_dan["eff_enabled"] and not g_dan["overridden"]
    kb_dan = next(v for v in dan if v["row"]["collection_name"] == "kb")
    assert kb_dan["owned"] and kb_dan["eff_enabled"] and kb_dan["overridden"]
    assert res["stats"] == {"total": 4, "enabled": 3, "required": 1, "overrides": 2}
    assert res["scopes"] == ["kb"]

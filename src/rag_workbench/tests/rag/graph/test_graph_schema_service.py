"""图谱词表解析与 CRUD（P0-10）：优先级 / revive / 软删 / 提升 / ontology 兜底。"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from rag_workbench.rag.models.graph_schema_type import GraphSchemaType
from rag_workbench.rag.services.graph.graph_schema_service import (
    list_schema_types,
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

"""逻辑知识库与物理 Collection 绑定的持久化契约。"""

from sqlmodel import Session, create_engine, select

from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCollection,
)
from foundation.domains.pipeline.services.knowledge_base_service import (
    SyncKnowledgeBaseBindingService,
    is_derived_collection,
)


def _session() -> Session:
    engine = create_engine("sqlite://")
    # 测试仅建本领域三张表；全局 metadata 包含 PostgreSQL 专用 JSONB 表，
    # 不能直接在 sqlite 上 create_all。
    CollectionMetadata.__table__.create(engine)
    KnowledgeBase.__table__.create(engine)
    KnowledgeBaseCollection.__table__.create(engine)
    return Session(engine)


def test_sync_binding_creates_one_logical_kb_for_one_primary_collection():
    with _session() as session:
        collection = CollectionMetadata(
            provider="Milvus",
            vector_db_name="default",
            collection_name="product_docs",
            dimension=1024,
        )
        session.add(collection)
        session.commit()
        session.refresh(collection)

        service = SyncKnowledgeBaseBindingService(session)
        knowledge_base = service.ensure_for_collection(collection)
        assert knowledge_base is not None
        assert knowledge_base.name == "product_docs"
        assert knowledge_base.settings["source"] == "collection_metadata_backfill"

        # 幂等：再次确保绑定不新增知识库或映射。
        assert service.ensure_for_collection(collection).id == knowledge_base.id
        session.commit()

        assert len(session.exec(select(KnowledgeBase)).all()) == 1
        bindings = session.exec(select(KnowledgeBaseCollection)).all()
        assert len(bindings) == 1
        assert bindings[0].knowledge_base_id == knowledge_base.id
        assert bindings[0].collection_metadata_id == collection.id
        assert bindings[0].is_primary is True

        service.detach_collection(collection.id)
        session.commit()
        assert session.exec(select(KnowledgeBaseCollection)).all() == []
        assert session.get(KnowledgeBase, knowledge_base.id).deleted_flag is True


def test_graph_derived_collection_is_not_a_logical_knowledge_base():
    assert is_derived_collection("product_docs_graphrag") is True
    assert is_derived_collection("product_docs") is False

    with _session() as session:
        collection = CollectionMetadata(
            provider="Milvus",
            vector_db_name="default",
            collection_name="product_docs_graphrag",
            dimension=1024,
        )
        session.add(collection)
        session.commit()
        session.refresh(collection)

        assert SyncKnowledgeBaseBindingService(session).ensure_for_collection(collection) is None
        assert session.exec(select(KnowledgeBase)).all() == []

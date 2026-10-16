"""逻辑知识库绑定服务（Phase 1 桩化）的行为契约。

原「Collection 自动回填知识库」桥接已随 knowledge_base_collections 退役
（服务现为 no-op 桩，Phase 4 随 kb_collection_metadata 整体移除）；
此处保留派生集合名判定的纯函数契约与桩语义。
"""

from foundation.domains.pipeline.services.knowledge_base_service import (
    SyncKnowledgeBaseBindingService,
    is_derived_collection,
)


def test_graphrag_and_direct_physical_names_are_derived():
    assert is_derived_collection("product_docs_graphrag") is True
    assert is_derived_collection("kb_12_r3_primary") is True
    assert is_derived_collection("product_docs") is False
    assert is_derived_collection("") is False


def test_binding_service_is_a_noop_stub():
    service = SyncKnowledgeBaseBindingService(session=None)
    assert service.ensure_for_collection(None) is None
    # detach 不再抛错（无映射表可解绑）
    service.detach_collection(1)

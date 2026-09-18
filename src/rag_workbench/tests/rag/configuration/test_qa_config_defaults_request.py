from rag_workbench.schemas.configuration.req.qa_config_defaults_req import (
    QAConfigDefaultsUpdate,
)


def test_update_request_keeps_node_editor_sections():
    request = QAConfigDefaultsUpdate(
        fast_llm_config={"intent": {"llm_config_id": 3}},
        rewrite_scene={"enabled": True, "llm_config_id": 4},
        knowledge_base={
            "provider": "Alibaba",
            "vector_db_name": "DashVector",
            "collection_name": "fanren_story",
            "embedding_config_id": 8,
            "dimension": 1024,
        },
    )

    body = request.model_dump(exclude_none=True)

    assert body["fast_llm_config"]["intent"]["llm_config_id"] == 3
    assert body["rewrite_scene"]["llm_config_id"] == 4
    assert body["knowledge_base"]["collection_name"] == "fanren_story"

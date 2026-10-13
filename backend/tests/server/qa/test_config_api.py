"""编排配置 / 场景预设 / 检索模式 / 编排图路由行为测试。"""


async def test_get_qa_config(client, seed_active_config):
    resp = await client.get("/qa/config")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {
        "id",
        "name",
        "description",
        "answer_llm_config",
        "fast_llm_config",
        "retrieval_config",
        "rewrite_scene",
        "knowledge_base",
        "is_active",
    }
    assert body["name"] == "默认配置"
    assert body["knowledge_base"]["collection_name"] == "qa_docs"
    assert body["is_active"] is True


async def test_get_qa_config_404_when_missing(client):
    resp = await client.get("/qa/config")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_update_qa_config_partial(client, seed_active_config):
    resp = await client.put("/qa/config", json={"name": "新名字"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "新名字"
    # 未提交分区保留原值
    assert body["knowledge_base"]["collection_name"] == "qa_docs"


async def test_update_qa_config_invalid_knowledge_base(client, seed_active_config):
    resp = await client.put("/qa/config", json={"knowledge_base": {"provider": "Milvus"}})
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"


async def test_update_qa_config_empty_body_422(client, seed_active_config):
    resp = await client.put("/qa/config", json={})
    assert resp.status_code == 422


async def test_list_qa_config_presets_compat(client):
    resp = await client.get("/qa/config/presets")
    assert resp.status_code == 200
    items = resp.json()
    assert items, "内置场景预设不应为空"
    for item in items:
        assert set(item) == {"key", "label", "description", "retrieval_config"}
        assert item["retrieval_config"], "预设必须携带 retrieval_config 补丁"


async def test_list_qa_retrieval_modes_six_modes(client):
    resp = await client.get("/qa/retrieval-modes")
    assert resp.status_code == 200
    modes = resp.json()["modes"]
    assert [m["value"] for m in modes] == [
        "vector",
        "hybrid",
        "local",
        "global",
        "graph",
        "mix",
    ]
    for mode in modes:
        assert set(mode) == {"value", "label", "enabled", "milestone", "paths"}
        assert mode["label"]
        assert isinstance(mode["paths"], list)


async def test_orchestration_flow(client, seed_active_config):
    resp = await client.get("/qa/orchestration/flow")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) >= {"nodes", "edges"}
    assert body["nodes"]
    node_ids = {node["id"] for node in body["nodes"]}
    # 主链核心节点必须在拓扑内（行为对齐旧 rag_graph_router flow）
    assert {"resolve_config", "vector_retrieve", "answer_generation"} <= node_ids


async def test_orchestration_flow_without_config(client):
    """配置缺失时可视化仍可用（退化为全量拓扑）。"""
    resp = await client.get("/qa/orchestration/flow")
    assert resp.status_code == 200
    assert resp.json()["nodes"]

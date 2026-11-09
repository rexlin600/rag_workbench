"""问答流程预览路由行为测试（GET /qa/flow）：配置态拓扑组装。

预设解析口径与问答主链一致（resolve_effective_preset / get_preset 定点）；
布局数据来自 flow_layout.build_flow_data，断言聚焦「配置 → 节点亮灰」映射。
"""

from foundation.domains.ai_config.models.rerank_config import RerankConfig

from tests.server.qa.test_presets_api import _create_body


def _node_map(body: dict) -> dict:
    return {n["id"]: n for n in body["nodes"]}


async def test_get_qa_flow_global_default(client, seed_active_config):
    """无启用预设 → 全局编排默认口径：preset=None，hybrid 模式。"""
    resp = await client.get("/qa/flow")
    assert resp.status_code == 200
    body = resp.json()
    assert body["preset"] is None
    assert body["mode"]["requested_mode"] == "hybrid"
    assert body["mode"]["effective_mode"] == "hybrid"
    assert set(body["mode"]["mode_paths"]) == {"dense", "sparse"}
    assert set(body) == {"preset", "mode", "nodes", "edges", "groups", "plan"}
    # 结构：ragNode / ragEdge / 分组背景 / 执行计划
    assert body["nodes"], "拓扑不应为空"
    assert all(n["type"] == "ragNode" for n in body["nodes"])
    assert all(e["type"] == "ragEdge" for e in body["edges"])
    assert {g["id"] for g in body["groups"]} == {"S1", "S2", "S3", "S4", "S5", "S6"}
    plan_ids = [s["id"] for s in body["plan"]]
    assert "classify_intent" in plan_ids and "answer_generation" in plan_ids


async def test_get_qa_flow_node_states_follow_config(client, seed_active_config):
    """默认全局配置：主干节点活跃；未启用支路灰显并带原因。"""
    resp = await client.get("/qa/flow")
    nodes = _node_map(resp.json())
    assert nodes["vector_retrieve"]["data"]["status"] == "active"
    assert nodes["answer_generation"]["data"]["status"] == "active"
    # 全局默认无 rerank 模型 → 灰显 + 精排原因
    assert nodes["rerank"]["data"]["status"] == "disabled"
    assert nodes["rerank"]["data"]["disabled_reason"]
    # 无状态架构：记忆/S6 后处理由调用方持有
    assert nodes["session_summary"]["data"]["disabled_reason"] == "由调用方持有（无状态架构）"
    # 召回三路拓扑常驻占位（未启用灰显），混合模式下稀疏路活跃
    assert nodes["bm25_retrieve"]["data"]["status"] == "active"
    assert nodes["graph_retrieve"]["data"]["status"] == "disabled"


async def test_get_qa_flow_preset_badge_and_details(client, seed_active_config):
    """预设定点预览：节点徽标携带模型名/模板名，details 下发提示词全文。"""
    create = await client.post("/qa/presets", json=_create_body())
    assert create.status_code == 200
    preset_id = create.json()["id"]

    resp = await client.get("/qa/flow", params={"preset_id": preset_id})
    assert resp.status_code == 200
    body = resp.json()
    assert body["preset"]["id"] == preset_id
    assert body["preset"]["name"] == "用户模版"

    nodes = _node_map(body)
    # 意图节点：LLM id=1 → GLM-4 徽标 + 模板名 + details 全文
    intent = nodes["classify_intent"]["data"]
    assert "GLM-4" in (intent["subtitle"] or "")
    assert "种子模板2" in (intent["subtitle"] or "")
    assert intent["details"]["model"] == "GLM-4"
    assert intent["details"]["prompt_name"] == "种子模板2"
    assert "{{question}}" in intent["details"]["prompt_content"]["user_prompt_template"]
    # 规划节点：max_chars 徽标
    assert "max_chars=1000" in (nodes["rewrite_query"]["data"]["subtitle"] or "")
    # 应答生成：details 含应答模型与模板全文（context_injection 同享）；
    # context_injection 不进拓扑，模板名徽标须同时出现在生成节点
    gen = nodes["answer_generation"]["data"]["details"]
    assert gen["model"] == "GLM-4"
    assert gen["prompt_name"] == "种子模板1"
    assert "种子模板1" in (nodes["answer_generation"]["data"]["subtitle"] or "")
    # 检索参数徽标：预设 retrieve_n=30 / top_k=20
    assert "retrieve_n=30" in (nodes["vector_retrieve"]["data"]["subtitle"] or "")
    assert "top_k=20" in (nodes["top_k_filter"]["data"]["subtitle"] or "")


async def test_get_qa_flow_preset_id_not_found(client, seed_active_config):
    resp = await client.get("/qa/flow", params={"preset_id": 9999})
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_get_qa_flow_preset_rerank_active(client, seed_active_config, db_session):
    """预设开精排且绑定可用模型 → rerank 节点活跃并带 top_n 徽标。"""
    db_session.add(
        RerankConfig(
            id=7,
            provider="zhipuai",
            provider_display_name="智谱",
            model_name="rerank",
            model_display_name="GLM-Rerank",
            is_enabled=True,
        )
    )
    await db_session.commit()

    create = await client.post(
        "/qa/presets",
        json=_create_body(
            retrieval_config={
                "retrieve_n": 30,
                "top_k": 20,
                "similarity_threshold": 0.2,
                "retrieval_mode": "hybrid",
                "enable_rerank": True,
                "rerank_model_id": 7,
                "rerank_top_n": 25,
            }
        ),
    )
    assert create.status_code == 200

    # 预设未启用（is_current 未置）→ 缺省口径仍走全局；定点预览才看该预设
    resp = await client.get("/qa/flow", params={"preset_id": create.json()["id"]})
    assert resp.status_code == 200
    rerank = _node_map(resp.json())["rerank"]["data"]
    assert rerank["status"] == "active"
    assert "top_n=25" in (rerank["subtitle"] or "")
    assert rerank["details"]["model"] == "GLM-Rerank"


async def test_orchestration_flow_removed_with_qa_flow_present(client, seed_active_config):
    """/qa/orchestration/flow 保持下线（R2 决策 #12）；新路径 /qa/flow 在位。"""
    resp = await client.get("/qa/orchestration/flow")
    assert resp.status_code == 404
    assert (await client.get("/qa/flow")).status_code == 200

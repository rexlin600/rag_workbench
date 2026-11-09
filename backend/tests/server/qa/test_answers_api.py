"""问答主链行为测试（POST /qa/answers）：SSE 五事件序 / JSON / 持久化 / 停止 / 校验。"""

import asyncio
import json
from typing import Any, ClassVar

import pytest
from sqlalchemy import select

import foundation.domains.qa.services.qa_answer_service as qa_answer_service_module
from foundation.contracts.types import LibraryRef
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.qa.models.chat_session import ChatMessage
from foundation.domains.qa.schemas.chat.dto.document_qa_dto import DocumentQAStats
from foundation.domains.qa.schemas.chat.req.document_qa_req import DocumentQARequest
from foundation.domains.qa.schemas.chat.resp.document_qa_resp import StreamChunk
from foundation.domains.qa.services.qa_answer_service import stream_answer_events

# ── 旧编排引擎桩：按需回放 StreamChunk 序列 ──────────────────────────────────

_STATS = DocumentQAStats(
    search_time=0.12,
    generation_time=0.34,
    total_time=0.5,
    input_tokens=10,
    output_tokens=6,
    total_tokens=16,
)

_SEARCH_RESULTS = {
    "results": [
        {
            "id": "chunk-1",
            "content": "向量证据片段",
            "score": 0.91,
            "custom_fields": {"doc_id": "doc-1"},
            "metadata": {},
        },
        {
            "id": "graph:g1",
            "content": "图三元组证据",
            "score": 0.0,
            "custom_fields": {"source": "graph", "chunk_id": None, "doc_id": "doc-g"},
            "metadata": {},
        },
    ],
    "total": 2,
}

_EFFECTIVE_CONTEXTS = [
    {"doc_ref": "[doc:1]", "doc_id": "chunk-1", "score": 0.91, "content": "向量证据片段"},
    {"doc_ref": "[doc:2]", "doc_id": "graph:g1", "score": 0.0, "content": "图三元组证据"},
]


def _happy_path_chunks() -> list[StreamChunk]:
    return [
        StreamChunk(type="progress", data={"phase": "resolve_config", "status": "start"}),
        StreamChunk(type="progress", data={"phase": "vector_retrieve", "status": "start"}),
        StreamChunk(type="search_result", data=_SEARCH_RESULTS),
        StreamChunk(type="reasoning_chunk", content="先分析问题"),
        StreamChunk(type="answer_chunk", content="答案前半"),
        StreamChunk(type="answer_chunk", content="答案后半"),
        StreamChunk(
            type="done",
            data={"effective_contexts": _EFFECTIVE_CONTEXTS, "intent": "rag"},
            stats=_STATS,
        ),
    ]


class StubDocumentQAService:
    """记录旧引擎请求并回放预设 chunk 序列。"""

    requests: ClassVar[list[DocumentQARequest]] = []
    chunks_factory = staticmethod(_happy_path_chunks)

    def __init__(self, session):
        self.session = session

    async def qa_stream(self, request):
        StubDocumentQAService.requests.append(request)
        for chunk in StubDocumentQAService.chunks_factory():
            yield chunk


_ORIGINAL_QA_STREAM = StubDocumentQAService.qa_stream


@pytest.fixture
def stub_engine(monkeypatch):
    StubDocumentQAService.requests = []
    # monkeypatch 统一管理类属性，防止测试间泄漏（前测替换 qa_stream 会串味）
    monkeypatch.setattr(StubDocumentQAService, "qa_stream", _ORIGINAL_QA_STREAM)
    monkeypatch.setattr(
        StubDocumentQAService, "chunks_factory", staticmethod(_happy_path_chunks)
    )
    monkeypatch.setattr(
        qa_answer_service_module, "DocumentQAService", StubDocumentQAService
    )
    return StubDocumentQAService


def _answer_body(**overrides) -> dict:
    body = {
        "question": "什么是 GraphRAG？",
        "libraries": [{"provider": "Milvus", "db": "qa_db", "collection": "qa_docs"}],
    }
    body.update(overrides)
    return body


def _parse_sse(text: str) -> list[dict[str, Any]]:
    """把 SSE 文本解析为 [{event, data}] 列表。"""
    events: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    for line in text.splitlines():
        if line.startswith("event: "):
            current = {"event": line[len("event: "):]}
        elif line.startswith("data: "):
            raw = line[len("data: "):]
            try:
                current["data"] = json.loads(raw)
            except json.JSONDecodeError:
                current["data"] = raw
            events.append(current)
            current = {}
    return events


async def _collect_sse(client, body) -> list[dict[str, Any]]:
    async with client.stream(
        "POST",
        "/qa/answers",
        json=body,
        headers={"Accept": "text/event-stream"},
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        text = "".join([part async for part in response.aiter_text()])
    return _parse_sse(text)


async def test_sse_event_sequence_and_persistence(client, db_session, seed_active_config, seed_library, stub_engine):
    events = await _collect_sse(client, _answer_body())

    names = [item["event"] for item in events]
    # J1 冻结口径：progress* → delta* → usage? → done（无 error）
    assert "error" not in names
    assert names[0] == "progress"
    assert names[-1] == "done"
    assert "usage" in names
    first_delta = names.index("delta")
    last_delta = len(names) - 1 - names[::-1].index("delta")
    usage_idx = names.index("usage")
    done_idx = names.index("done")
    assert all(name == "progress" for name in names[:first_delta])
    assert all(name == "delta" for name in names[first_delta : last_delta + 1])
    assert all(name in {"progress", "delta"} for name in names[:usage_idx])
    assert names[usage_idx + 1] == "done"
    assert done_idx == len(names) - 1

    # progress 事件结构：stage ∈ 四阶段 + percent 单调递增
    progresses = [item["data"] for item in events if item["event"] == "progress"]
    assert all(p["stage"] in {"resolve", "retrieve", "rerank", "generate"} for p in progresses)
    percents = [p["percent"] for p in progresses]
    assert percents == sorted(percents)
    assert all(0 <= p <= 100 for p in percents)

    # delta 事件：reasoning / text 载荷
    deltas = [item["data"] for item in events if item["event"] == "delta"]
    assert any("reasoning" in d and d["reasoning"] == "先分析问题" for d in deltas)
    assert any(d.get("text") == "答案前半" for d in deltas)
    assert any(d.get("text") == "答案后半" for d in deltas)

    # usage 事件结构
    usage = next(item["data"] for item in events if item["event"] == "usage")
    assert usage == {
        "prompt_tokens": 10,
        "completion_tokens": 6,
        "total_tokens": 16,
        "latency_ms": 500,
    }

    # done 事件：answer_id / session_id / citations（D6：图证据 chunk_id=null、score=null）
    done = next(item["data"] for item in events if item["event"] == "done")
    assert done["session_id"] > 0
    assert done["answer_id"] > 0
    citations = done["citations"]
    assert [c["stage"] for c in citations] == ["vector", "graph"]
    assert citations[0]["doc_id"] == "doc-1"
    assert citations[0]["chunk_id"] == "chunk-1"
    assert citations[0]["score"] == pytest.approx(0.91)
    assert citations[1]["doc_id"] == "doc-g"
    assert citations[1]["chunk_id"] is None  # 图证据无对应切块 → null（不伪造）
    assert citations[1]["score"] is None  # 未精排占位 0 分 → null（不伪造 0 分）

    # 会话持久化（G1 联动）：省略 session_id 时服务端创建会话
    detail = (await client.get(f"/qa/sessions/{done['session_id']}")).json()
    assert detail["message_count"] == 2
    roles = [m["role"] for m in detail["messages"]]
    assert roles == ["user", "assistant"]
    assistant = detail["messages"][1]
    assert assistant["content"] == "答案前半答案后半"
    assert assistant["reasoning"] == "先分析问题"
    assert assistant["status"] == "completed"
    assert [c["doc_id"] for c in assistant["citations"]] == ["doc-1", "doc-g"]
    assert assistant["id"] == done["answer_id"]


async def test_sse_with_existing_session_writes_history(client, seed_active_config, seed_library, stub_engine):
    session = await client.post("/qa/sessions", json={"title": "既有会话"})
    session_id = session.json()["id"]

    events = await _collect_sse(client, _answer_body(session_id=session_id))
    done = next(item["data"] for item in events if item["event"] == "done")
    assert done["session_id"] == session_id

    # 旧引擎收到会话历史（无历史时为空列表）
    request = stub_engine.requests[-1]
    assert request.question == "什么是 GraphRAG？"
    assert request.provider == "Milvus"
    assert request.collection_name == "qa_docs"
    assert request.embedding_provider == "ZhipuAI"


async def test_json_answer_result(client, seed_active_config, seed_library, stub_engine):
    resp = await client.post(
        "/qa/answers", json=_answer_body(), headers={"Accept": "application/json"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"answer_id", "session_id", "answer", "citations", "usage", "reasoning"}
    assert body["answer"] == "答案前半答案后半"
    assert body["usage"]["total_tokens"] == 16
    assert body["reasoning"] == "先分析问题"
    assert [c["stage"] for c in body["citations"]] == ["vector", "graph"]

    detail = (await client.get(f"/qa/sessions/{body['session_id']}")).json()
    assert detail["message_count"] == 2


async def test_sse_error_event_and_failed_message(client, seed_active_config, seed_library, stub_engine):
    def _failing_chunks():
        return [
            StreamChunk(type="progress", data={"phase": "resolve_config", "status": "start"}),
            StreamChunk(type="answer_chunk", content="部分答案"),
        ]

    async def _raising_stream(self, request):
        for chunk in _failing_chunks():
            yield chunk
        raise RuntimeError("上游 LLM 超时")

    stub_engine.qa_stream = _raising_stream
    events = await _collect_sse(client, _answer_body())

    names = [item["event"] for item in events]
    assert names[-1] == "error"
    error = events[-1]["data"]
    assert error["code"] == "qa_generation_failed"
    assert "上游 LLM 超时" in error["message"]
    assert error["session_id"] > 0
    assert set(error) == {"code", "message", "detail", "trace_id", "session_id"}

    # 失败保留 status=failed 消息（含部分内容）
    detail = (await client.get(f"/qa/sessions/{error['session_id']}")).json()
    assistant = detail["messages"][-1]
    assert assistant["role"] == "assistant"
    assert assistant["status"] == "failed"
    assert assistant["content"] == "部分答案"


async def test_engine_error_chunk_maps_to_failed(client, seed_active_config, seed_library, stub_engine, monkeypatch):
    def _error_chunk():
        return [
            StreamChunk(type="answer_chunk", content="部分"),
            StreamChunk(type="error", error="生成中断"),
        ]

    monkeypatch.setattr(stub_engine, "chunks_factory", staticmethod(_error_chunk))
    events = await _collect_sse(client, _answer_body())
    assert events[-1]["event"] == "error"
    assert "生成中断" in events[-1]["data"]["message"]


async def test_pre_flight_unknown_library_422(client, seed_active_config, seed_library):
    resp = await client.post(
        "/qa/answers",
        json=_answer_body(
            libraries=[{"provider": "Milvus", "db": "qa_db", "collection": "nope"}]
        ),
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"
    assert "Milvus::qa_db::nope" in resp.json()["message"]


async def test_pre_flight_no_library_422(client, seed_active_config):
    resp = await client.post("/qa/answers", json={"question": "q"})
    assert resp.status_code == 422
    assert "知识库" in resp.json()["message"]


async def test_pre_flight_unknown_session_404(client, seed_active_config, seed_library):
    resp = await client.post(
        "/qa/answers", json=_answer_body(session_id=9999), headers={"Accept": "application/json"}
    )
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


async def test_pre_flight_unknown_model_key_422(client, seed_active_config, seed_library):
    resp = await client.post(
        "/qa/answers", json=_answer_body(model_key="nope/model-x"), headers={"Accept": "application/json"}
    )
    assert resp.status_code == 422
    assert "model_key" in resp.json()["message"]


async def test_pre_flight_config_missing_503(client):
    """编排激活行缺失：流式开始前 503 config_missing（预检），不再于流中段才暴露。"""
    resp = await client.post(
        "/qa/answers",
        json={"question": "什么是 GraphRAG？"},
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 503
    body = resp.json()
    assert body["code"] == "config_missing"
    assert "问答编排配置不可用" in body["message"]


async def _seed_stage_refs(db_session):
    """无全局编排行场景的最小引用种子：启用的 LLM 1 + 三类提示词模板。"""
    db_session.add(
        LLMConfig(
            id=1,
            provider="zhipuai",
            provider_display_name="智谱",
            model_name="glm-4",
            model_display_name="GLM-4",
            supports_reasoning=True,
            is_enabled=True,
        )
    )
    from foundation.domains.ai_config.models.prompt_template import PromptTemplate

    for tpl_id, tpl_type, tpl_code, tpl_body in (
        (1, 1, "seed_answer", "{{context}}\n{{question}}\n{{history}}"),
        (2, 12, "seed_intent", "{{question}}\n{{knowledge_base}}\n{{allowed_intents}}"),
        (4, 2, "seed_rewrite", "{{question}}\n{{history}}"),
    ):
        db_session.add(
            PromptTemplate(
                id=tpl_id,
                template_code=tpl_code,
                template_name=f"种子模板{tpl_id}",
                template_type=tpl_type,
                user_prompt_template=tpl_body,
                is_enabled=True,
            )
        )
    await db_session.commit()


async def test_preset_answer_prompt_never_replaces_global_config_503(
    client, db_session, seed_library, stub_engine
):
    """应答模型固定走全局编排（预设只管话术）：编排行缺失时，
    即使预设应答节（提示词模板）完整也在流式开始前 503 config_missing。"""
    await _seed_stage_refs(db_session)
    preset = (
        await client.post(
            "/qa/presets",
            json={
                "name": "话术预设",
                "intent_config": {
                    "llm_config_id": 1,
                    "prompt_template_id": 2,
                    "llm_parameters": {},
                },
                "planner_config": {
                    "enabled": True,
                    "llm_config_id": 1,
                    "prompt_template_id": 4,
                    "llm_parameters": {},
                    "max_query_chars": 1000,
                },
                "retrieval_config": dict(
                    {
                        "retrieve_n": 30,
                        "top_k": 20,
                        "similarity_threshold": 0.2,
                        "retrieval_mode": "hybrid",
                        "enable_rerank": False,
                    }
                ),
                "context_config": {
                    "enable_parent_context": False,
                    "inject_parent_content": True,
                    "parent_inject_mode": "window",
                    "parent_window_tokens": 600,
                    "parent_max_tokens": 8000,
                },
                "answer_config": {"prompt_template_id": 1},
            },
        )
    ).json()
    assert preset.get("id")

    resp = await client.post(
        "/qa/answers",
        json={
            "question": "什么是 GraphRAG？",
            "preset_id": preset["id"],
            "libraries": [
                {"provider": "Milvus", "db": "qa_db", "collection": "qa_docs"}
            ],
        },
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 503, resp.text
    body = resp.json()
    assert body["code"] == "config_missing"
    assert "问答编排配置不可用" in body["message"]
    assert stub_engine.requests == []


async def test_preset_answer_prompt_overrides_global_template_only(
    client, db_session, seed_active_config
):
    """预设应答节只换提示词模板：模型与调用参数保持全局编排行（预设不绑 LLM）。"""
    from foundation.domains.ai_config.models.prompt_template import PromptTemplate
    from foundation.domains.qa.services.qa_config_resolver import QAConfigResolver

    db_session.add(
        PromptTemplate(
            id=5,
            template_code="preset_answer",
            template_name="预设应答模板",
            template_type=1,
            user_prompt_template="{{context}}\n{{question}}\n{{history}}",
            is_enabled=True,
        )
    )
    await db_session.commit()

    preset = (
        await client.post(
            "/qa/presets",
            json={
                "name": "话术预设",
                "intent_config": {
                    "llm_config_id": 1,
                    "prompt_template_id": 2,
                    "llm_parameters": {},
                },
                "planner_config": {
                    "enabled": True,
                    "llm_config_id": 1,
                    "prompt_template_id": 4,
                    "llm_parameters": {},
                    "max_query_chars": 1000,
                },
                "retrieval_config": {
                    "retrieve_n": 30,
                    "top_k": 20,
                    "similarity_threshold": 0.2,
                    "retrieval_mode": "hybrid",
                    "enable_rerank": False,
                },
                "context_config": {
                    "enable_parent_context": False,
                    "inject_parent_content": True,
                    "parent_inject_mode": "window",
                    "parent_window_tokens": 600,
                    "parent_max_tokens": 8000,
                },
                "answer_config": {"prompt_template_id": 5},
            },
        )
    ).json()

    resolved = await QAConfigResolver(db_session).resolve_for_agent(
        preset["intent_config"], preset["planner_config"], preset["answer_config"]
    )
    # 提示词模板被预设覆盖；应答模型与配置节保持全局行
    assert resolved.prompt_template.id == 5
    assert resolved.answer_llm.id == 1
    assert resolved.answer_llm_config.prompt_template_id == 1
    assert resolved.answer_llm_config.llm_config_id == 1


async def test_preset_runtime_reference_invalidated_422(
    client, db_session, seed_active_config, seed_library, stub_engine
):
    """生效预设的引用运行时失效（LLM 保存后被停用）：预检 422 早失败，不进流。"""
    preset = (
        await client.post("/qa/presets", json=_preset_body(name="引用失效预设"))
    ).json()

    llm = await db_session.get(LLMConfig, 1)
    llm.is_enabled = False
    await db_session.commit()

    resp = await client.post(
        "/qa/answers",
        json={
            "question": "什么是 GraphRAG？",
            "preset_id": preset["id"],
            "knowledge_base_ids": [seed_library],
        },
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 422
    assert "意图识别" in resp.json()["message"]


def _preset_body(name: str) -> dict:
    return {
        "name": name,
        "intent_config": {
            "llm_config_id": 1,
            "prompt_template_id": 2,
            "llm_parameters": {},
        },
        "planner_config": {
            "enabled": True,
            "llm_config_id": 1,
            "prompt_template_id": 4,
            "llm_parameters": {},
            "max_query_chars": 1000,
        },
        "retrieval_config": {
            "retrieve_n": 30,
            "top_k": 20,
            "similarity_threshold": 0.2,
            "retrieval_mode": "hybrid",
            "enable_rerank": False,
        },
        "context_config": {
            "enable_parent_context": False,
            "inject_parent_content": True,
            "parent_inject_mode": "window",
            "parent_window_tokens": 600,
            "parent_max_tokens": 8000,
        },
        "answer_config": {"prompt_template_id": 1},
    }


async def test_kb_filter_violated_by_secondary_unit_422(
    client, db_session, seed_active_config, seed_library, stub_engine
):
    """kb_filter 逐单元校验：第 2 个知识库不满足能力位时 422 并指名该库。"""
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    # 主库开混合索引能力（cfg.hybrid_enabled 门控 × 实例 native → hybrid_support=native）
    primary_cfg = await KnowledgeBaseConfig.get_for_kb(db_session, seed_library)
    primary_cfg.hybrid_enabled = True

    kb2 = KnowledgeBase(name="问答测试库-qa_docs_2", status="ready")
    db_session.add(kb2)
    await db_session.flush()
    revision2 = KnowledgeIndexRevision(
        knowledge_base_id=kb2.id, revision=1, state="active", config_revision=1,
        model_bindings_snapshot={}, processing_config_snapshot={},
        index_config_snapshot={}, compatibility_fingerprint="f" * 64,
        collection_manifest=[{
            "role": "primary", "name": "qa_docs_2", "dimension": 1024,
            "metric": "COSINE", "state": "ready", "schema_fingerprint": "f" * 64,
        }],
    )
    db_session.add(revision2)
    await db_session.flush()
    kb2.active_index_revision_id = revision2.id
    db_session.add(
        KnowledgeBaseConfig(
            knowledge_base_id=kb2.id,
            embedding_config_id=primary_cfg.embedding_config_id,
            vector_database_id=primary_cfg.vector_database_id,
        )
    )
    await db_session.commit()

    preset = (
        await client.post(
            "/qa/presets",
            json={**_preset_body("混合库预设"), "kb_filter": {"all_of": ["hybrid"]}},
        )
    ).json()

    resp = await client.post(
        "/qa/answers",
        json={
            "question": "什么是 GraphRAG？",
            "preset_id": preset["id"],
            "knowledge_base_ids": [seed_library, kb2.id],
        },
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 422
    message = resp.json()["message"]
    assert str(kb2.id) in message
    assert "缺少" in message


async def test_select_answer_runtime_uses_request_override(db_session, seed_active_config):
    """聊天页模型选择器（answer_llm_config_id → ctx 覆盖）真实生效：
    返回所选模型及其自身参数；无覆盖时回落全局编排运行时（旧行为）。"""
    from types import SimpleNamespace

    from foundation.domains.qa.schemas.dto.qa_config_sections_dto import AnswerLLMConfig
    from foundation.domains.qa.services.chat.qa_service import (
        DocumentQAService,
        _QAContext,
    )

    resolved = SimpleNamespace(
        answer_llm_config=AnswerLLMConfig(llm_config_id=1, prompt_template_id=1),
        prompt_template=SimpleNamespace(id=1),
        answer_llm=SimpleNamespace(id=1, provider="zhipuai", model_name="glm-4"),
    )
    override = SimpleNamespace(id=2, provider="openai", model_name="gpt-4o")

    def _ctx(**overrides):
        return _QAContext(
            resolved=resolved,
            memory_context="",
            memory_tokens=0,
            memory_stats={},
            query_text="q",
            search_results=None,
            search_time=0.0,
            rerank_time=None,
            rerank_tokens=None,
            **overrides,
        )

    service = DocumentQAService(db_session)
    config, prompt_template, answer_llm = service._select_answer_runtime(
        _ctx(
            answer_llm_override=override,
            answer_llm_parameters={
                "provider_extra": {"enable_thinking": True},
                "default_parameters": {"temperature": 0.3},
            },
        )
    )
    assert answer_llm is override
    assert config.llm_config_id == 2
    assert config.llm_parameters["default_parameters"] == {"temperature": 0.3}
    # 提示词模板仍取全局应答模板
    assert prompt_template is resolved.prompt_template

    config_fallback, _, answer_llm_fallback = service._select_answer_runtime(_ctx())
    assert answer_llm_fallback is resolved.answer_llm
    assert config_fallback.llm_config_id == 1


async def test_reasoning_effort_unsupported_model_422(client, seed_active_config, seed_library, db_session):
    db_session.add(
        LLMConfig(
            id=2,
            provider="openai",
            provider_display_name="OpenAI",
            model_name="gpt-4o",
            model_display_name="GPT-4o",
            model_key="openai/gpt-4o",
            supports_reasoning=False,
            is_enabled=True,
        )
    )
    await db_session.commit()

    resp = await client.post(
        "/qa/answers",
        json=_answer_body(
            model_key="openai/gpt-4o",
            runtime_overrides={"reasoning_effort": "high"},
        ),
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 422
    assert "思考强度" in resp.json()["message"]


async def test_reasoning_effort_supported_model_maps_to_engine(
    client, seed_active_config, seed_library, stub_engine
):
    resp = await client.post(
        "/qa/answers",
        json=_answer_body(runtime_overrides={"reasoning_effort": "medium", "temperature": 0.3}),
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 200
    request = stub_engine.requests[-1]
    assert request.thinking_enabled is True
    assert request.llm_parameters["reasoning_effort"] == "medium"
    assert request.llm_parameters["temperature"] == 0.3


async def test_preset_resolution_and_model_override(
    client, seed_active_config, seed_library, stub_engine, db_session
):
    # 阶段 4（登记表退役）：第二个 library = 独立 KB 归属（manifest primary 命中）
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
    from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

    kb2 = KnowledgeBase(name="问答测试库-qa_docs_2", status="ready")
    db_session.add(kb2)
    await db_session.flush()
    revision2 = KnowledgeIndexRevision(
        knowledge_base_id=kb2.id, revision=1, state="active", config_revision=1,
        model_bindings_snapshot={}, processing_config_snapshot={},
        index_config_snapshot={}, compatibility_fingerprint="f" * 64,
        collection_manifest=[{
            "role": "primary", "name": "qa_docs_2", "dimension": 1024,
            "metric": "COSINE", "state": "ready", "schema_fingerprint": "f" * 64,
        }],
    )
    db_session.add(revision2)
    await db_session.flush()
    kb2.active_index_revision_id = revision2.id
    primary_kb_id = seed_library
    primary_cfg = await KnowledgeBaseConfig.get_for_kb(db_session, primary_kb_id)
    db_session.add(
        KnowledgeBaseConfig(
            knowledge_base_id=kb2.id,
            embedding_config_id=primary_cfg.embedding_config_id,
            vector_database_id=primary_cfg.vector_database_id,
        )
    )
    await db_session.commit()

    preset_resp = await client.post(
        "/qa/presets",
        json={
            "name": "图检索模版",
            "intent_config": {
                "llm_config_id": 1,
                "prompt_template_id": 2,
                "llm_parameters": {"temperature": 0.1},
            },
            "planner_config": {
                "enabled": True,
                "llm_config_id": 1,
                "prompt_template_id": 4,
                "llm_parameters": {"temperature": 0.2},
                "max_query_chars": 1200,
            },
            "retrieval_config": {
                "retrieve_n": 60,
                "top_k": 10,
                "similarity_threshold": 0.4,
                "retrieval_mode": "graph",
                "enable_rerank": False,
            },
            "context_config": {
                "enable_parent_context": True,
                "inject_parent_content": True,
                "parent_inject_mode": "window",
                "parent_window_tokens": 600,
                "parent_max_tokens": 8000,
            },
            "answer_config": {"prompt_template_id": 1},
            "kb_filter": None,
        },
    )
    assert preset_resp.status_code == 200
    preset_id = preset_resp.json()["id"]

    # 知识库由请求 libraries 组合标识指定（模版不再绑定具体库）；检索配置来自模版
    resp = await client.post(
        "/qa/answers",
        json={
            "question": "什么是 GraphRAG？",
            "preset_id": preset_id,
            "libraries": [
                {"provider": "Milvus", "db": "qa_db", "collection": "qa_docs_2"},
                {"provider": "Milvus", "db": "qa_db", "collection": "qa_docs"},
            ],
        },
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 200
    request = stub_engine.requests[-1]
    # 主集合按请求顺序取第一个命中，其余作为副集合并行召回
    assert request.collection_name == "qa_docs_2"
    assert request.collection_names == ["qa_docs"]
    # 检索节 + 上下文节按 D3 合并进旧引擎覆盖
    assert request.retrieval_overrides["retrieve_n"] == 60
    assert request.retrieval_overrides["retrieval_mode"] == "graph"
    assert request.retrieval_overrides["enable_parent_context"] is True
    assert request.retrieval_mode == "graph"
    assert request.preset_intent_config["prompt_template_id"] == 2
    assert request.preset_planner_config["max_query_chars"] == 1200


# ── 停止语义（服务级直测：断开 / 取消 → canceled 持久化） ────────────────────


class _FakeRequest:
    """is_disconnected 可编程的假 HTTP 请求。"""

    def __init__(self, disconnect_after: int):
        self._calls = 0
        self._disconnect_after = disconnect_after

    async def is_disconnected(self) -> bool:
        self._calls += 1
        return self._calls > self._disconnect_after


async def test_stream_cancels_on_disconnect_and_persists_partial(
    client, seed_active_config, seed_library, stub_engine, session_factory
):
    from foundation.domains.qa.schemas.workspace.answer import QaAnswerRequest
    from foundation.domains.qa.services.qa_answer_service import (
        ensure_session,
        resolve_answer_target,
    )

    async def _endless_chunks(self, request):
        index = 0
        while True:
            yield StreamChunk(type="answer_chunk", content=f"段{index};")
            index += 1

    stub_engine.qa_stream = _endless_chunks

    async with session_factory() as db:
        payload = QaAnswerRequest(
            question="长问题",
            libraries=[LibraryRef(provider="Milvus", db="qa_db", collection="qa_docs")],
        )
        target = await resolve_answer_target(db, payload)
        session_id, _ = await ensure_session(db, payload)
        fake_request = _FakeRequest(disconnect_after=0)

        collected: list[tuple[str, Any]] = []
        async for name, data in stream_answer_events(fake_request, payload, target, session_id, db):
            collected.append((name, data))

    # 断开后流终止，已产出的 delta 被保留
    assert collected, "断开前应至少产出部分事件"
    assert all(name in {"progress", "delta"} for name, _ in collected)

    async with session_factory() as db:
        messages = (
            (await db.execute(select(ChatMessage).where(ChatMessage.session_id == session_id)))
            .scalars()
            .all()
        )
    assistant = next(m for m in messages if m.role == "assistant")
    assert assistant.status == "canceled"
    assert assistant.content  # 保留部分内容


async def test_stream_persists_canceled_on_task_cancellation(
    client, seed_active_config, seed_library, stub_engine, session_factory
):
    from foundation.domains.qa.schemas.workspace.answer import QaAnswerRequest
    from foundation.domains.qa.services.qa_answer_service import (
        ensure_session,
        resolve_answer_target,
    )

    async def _slow_chunks(self, request):
        yield StreamChunk(type="progress", data={"phase": "answer_generation", "status": "start"})
        yield StreamChunk(type="answer_chunk", content="开头")
        while True:
            await asyncio.sleep(0.01)
            yield StreamChunk(type="answer_chunk", content="…")

    stub_engine.qa_stream = _slow_chunks

    async with session_factory() as db:
        payload = QaAnswerRequest(
            question="取消问题",
            libraries=[LibraryRef(provider="Milvus", db="qa_db", collection="qa_docs")],
        )
        target = await resolve_answer_target(db, payload)
        session_id, _ = await ensure_session(db, payload)
        fake_request = _FakeRequest(disconnect_after=10**6)

        async def _consume():
            async for _ in stream_answer_events(fake_request, payload, target, session_id, db):
                pass

        task = asyncio.create_task(_consume())
        await asyncio.sleep(0.08)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    async with session_factory() as db:
        messages = (
            (await db.execute(select(ChatMessage).where(ChatMessage.session_id == session_id)))
            .scalars()
            .all()
        )
    assistant = next(m for m in messages if m.role == "assistant")
    assert assistant.status == "canceled"
    assert assistant.content.startswith("开头")


# ── 资源绑定改造：knowledge_base_ids 检索单元路径 ────────────────────────────


async def test_resolve_target_from_knowledge_base_ids(
    db_session, seed_active_config, seed_knowledge_base
):
    """knowledge_base_ids → 每库独立检索单元 + 主单元物理参数回填。"""
    from foundation.domains.qa.schemas.workspace.answer import QaAnswerRequest
    from foundation.domains.qa.services.qa_answer_service import resolve_answer_target

    payload = QaAnswerRequest(question="KB 问答", knowledge_base_ids=[seed_knowledge_base])
    target = await resolve_answer_target(db_session, payload)
    assert target.knowledge_base_ids == [seed_knowledge_base]
    assert len(target.retrieval_units) == 1
    unit = target.retrieval_units[0]
    assert unit.knowledge_base_id == seed_knowledge_base
    assert unit.vector_store_id is not None
    assert unit.graph_store_id is not None
    assert unit.collection_name == "qa_docs"
    assert unit.embedding_model == "embedding-2"
    # 主单元物理参数回填旧引擎字段（单库等价旧行为）
    assert target.collection_name == "qa_docs"
    assert target.vector_db_name == "qa_db"
    # 快照可用于追溯
    assert unit.runtime_snapshot["resources"]["vector_store_id"] == unit.vector_store_id


async def test_resolve_target_kb_missing_raises(db_session, seed_active_config):
    from foundation.domains.qa.schemas.workspace.answer import QaAnswerRequest
    from foundation.domains.qa.services.qa_answer_service import resolve_answer_target
    from foundation.domains.qa.services.qa_workspace_errors import QaInvalidRequestError

    payload = QaAnswerRequest(question="缺失库", knowledge_base_ids=[99999])
    with pytest.raises(QaInvalidRequestError, match="不可用"):
        await resolve_answer_target(db_session, payload)

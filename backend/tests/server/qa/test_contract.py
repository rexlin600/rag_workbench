"""qa 域契约测试：17 个操作与 openapi-draft 一一对应。"""

import json
from pathlib import Path

from fastapi import FastAPI

from server.routers.qa import router as qa_router
from server.bootstrap.errors import register_exception_handlers

DRAFT = (
    Path(__file__).resolve().parents[4]
    / "docs"
    / "frontend-redesign"
    / "api"
    / "openapi-draft.json"
)


def _draft_qa_ops() -> dict[tuple[str, str], dict]:
    draft = json.loads(DRAFT.read_text(encoding="utf-8"))
    ops: dict[tuple[str, str], dict] = {}
    for path, methods in draft["paths"].items():
        for method, op in methods.items():
            if op.get("tags") == ["qa"]:
                ops[(method.upper(), path)] = op
    return ops


def _normalize(path: str) -> str:
    # 忽略占位符变量名（{id} 与 {record_id} 同形，与 check_contract_alignment 口径一致）
    import re

    return re.sub(r"\{[^}/]+\}", "{}", path)


def test_qa_domain_has_exactly_draft_operations():
    app = FastAPI()
    app.include_router(qa_router)
    register_exception_handlers(app)
    schema = app.openapi()

    live: dict[tuple[str, str], dict] = {}
    for path, methods in schema["paths"].items():
        for method, op in methods.items():
            if op.get("deprecated"):
                continue  # /qa/orchestration/flow 已下线评审，兼容保留不计操作面
            live[(_normalize(path), method.upper())] = op

    draft_ops = {
        (_normalize(path), method): op for (method, path), op in _draft_qa_ops().items()
    }
    assert set(live) == set(draft_ops), (
        f"qa 域操作面不一致\n缺失: {sorted(set(draft_ops) - set(live))}\n"
        f"多出: {sorted(set(live) - set(draft_ops))}"
    )


def test_qa_operation_ids_and_response_codes_match_draft():
    app = FastAPI()
    app.include_router(qa_router)
    register_exception_handlers(app)
    schema = app.openapi()
    live: dict[tuple[str, str], dict] = {}
    for path, methods in schema["paths"].items():
        for method, op in methods.items():
            live[(_normalize(path), method.upper())] = op

    for (method, path), draft_op in _draft_qa_ops().items():
        op = live[(_normalize(path), method)]
        assert op.get("operationId") == draft_op["operationId"], (path, method)
        assert sorted(op.get("responses", {})) == sorted(draft_op.get("responses", {})), (
            path,
            method,
            sorted(op.get("responses", {})),
            sorted(draft_op.get("responses", {})),
        )
        assert op.get("tags") == ["qa"], (path, method)


def test_submit_qa_answer_declares_dual_content_types():
    app = FastAPI()
    app.include_router(qa_router)
    register_exception_handlers(app)
    op = app.openapi()["paths"]["/qa/answers"]["post"]
    content = op["responses"]["200"]["content"]
    assert set(content) == {"application/json", "text/event-stream"}
    assert content["application/json"]["schema"] == {
        "$ref": "#/components/schemas/QaAnswerResult"
    }
    assert "QaAnswerResult" in app.openapi()["components"]["schemas"]


def test_orchestration_flow_marked_deprecated():
    app = FastAPI()
    app.include_router(qa_router)
    register_exception_handlers(app)
    op = app.openapi()["paths"]["/qa/orchestration/flow"]["get"]
    assert op.get("deprecated") is True

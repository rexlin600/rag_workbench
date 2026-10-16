"""graph 域契约测试：所有 tag=graph 操作的方法/路径/operationId/响应码与 draft 一致。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI

from server.bootstrap.errors import register_exception_handlers
from server.routers.graph import router as graph_router

REPO_DIR = Path(__file__).resolve().parents[4]
DRAFT_PATH = REPO_DIR / "docs" / "frontend-redesign" / "api" / "openapi-draft.json"

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


@pytest.fixture(scope="module")
def graph_spec() -> dict:
    app = FastAPI()
    app.include_router(graph_router, prefix="/api/v1")
    register_exception_handlers(app)
    return app.openapi()


def _draft_ops() -> dict:
    draft = json.loads(DRAFT_PATH.read_text(encoding="utf-8"))
    ops = {}
    for path, item in draft["paths"].items():
        for method, op in item.items():
            if method.lower() in HTTP_METHODS and "graph" in op.get("tags", []):
                ops[(method.upper(), path)] = op
    return ops


def _live_ops(spec: dict) -> dict:
    live = {}
    for path, item in spec["paths"].items():
        for method, op in item.items():
            if method.lower() in HTTP_METHODS:
                live[(method.upper(), path.removeprefix("/api/v1"))] = op
    return live


def test_draft_graph_op_count():
    assert len(_draft_ops()) == 14  # 阶段 5：GET /graph/build-states 随 graph_build_state 表退役


def test_all_graph_operations_present(graph_spec):
    live = _live_ops(graph_spec)
    draft_ops = _draft_ops()
    missing = set(draft_ops) - set(live)
    extra = set(live) - set(draft_ops)
    assert not missing, f"缺失操作: {sorted(missing)}"
    assert not extra, f"多出操作: {sorted(extra)}"


def test_operation_ids_and_response_codes(graph_spec):
    live = _live_ops(graph_spec)
    for key, draft_op in _draft_ops().items():
        live_op = live[key]
        assert live_op.get("operationId") == draft_op["operationId"], key
        assert sorted(live_op.get("responses", {})) == sorted(
            draft_op.get("responses", {})
        ), f"{key} 响应码不一致"


def test_graph_tag_on_all_operations(graph_spec):
    for path, item in graph_spec["paths"].items():
        for method, op in item.items():
            if method.lower() in HTTP_METHODS:
                assert op.get("tags") == ["graph"], f"{method.upper()} {path} tag 错误"

"""pipeline 域契约测试：所有 tag=pipeline 操作的方法/路径/operationId/响应码与 draft 一致。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI

from server.bootstrap.errors import register_exception_handlers
from server.routers.pipeline import router as pipeline_router

REPO_DIR = Path(__file__).resolve().parents[4]
DRAFT_PATH = REPO_DIR / "docs" / "frontend-redesign" / "api" / "openapi-draft.json"

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


@pytest.fixture(scope="module")
def pipeline_spec() -> dict:
    app = FastAPI()
    app.include_router(pipeline_router, prefix="/api/v1")
    register_exception_handlers(app)
    return app.openapi()


def _draft_ops() -> dict:
    draft = json.loads(DRAFT_PATH.read_text(encoding="utf-8"))
    ops = {}
    for path, item in draft["paths"].items():
        for method, op in item.items():
            if method.lower() in HTTP_METHODS and "pipeline" in op.get("tags", []):
                ops[(method.upper(), path)] = op
    return ops


def test_draft_pipeline_op_count():
    # 阶段 3（产物登记退役）：/pipeline/{jobs,files,documents,records} 旧链
    # 端点（9 操作）下线，39 → 30；KB 物理删除（deleteKnowledgeBase）30 → 31；
    # 文档切块分页查看（listKnowledgeBaseDocumentChunks）31 → 32
    assert len(_draft_ops()) == 32


def test_all_pipeline_operations_present(pipeline_spec):
    live = {}
    for path, item in pipeline_spec["paths"].items():
        for method, op in item.items():
            if method.lower() in HTTP_METHODS:
                live[(method.upper(), path.removeprefix("/api/v1"))] = op
    draft_ops = _draft_ops()
    missing = set(draft_ops) - set(live)
    extra = set(live) - set(draft_ops)
    assert not missing, f"缺失操作: {sorted(missing)}"
    assert not extra, f"多出操作: {sorted(extra)}"


def test_operation_ids_and_response_codes(pipeline_spec):
    live = {}
    for path, item in pipeline_spec["paths"].items():
        for method, op in item.items():
            if method.lower() in HTTP_METHODS:
                live[(method.upper(), path.removeprefix("/api/v1"))] = op
    for key, draft_op in _draft_ops().items():
        live_op = live[key]
        assert live_op.get("operationId") == draft_op["operationId"], key
        assert sorted(live_op.get("responses", {})) == sorted(
            draft_op.get("responses", {})
        ), f"{key} 响应码不一致"


def test_pipeline_tag_on_all_operations(pipeline_spec):
    for path, item in pipeline_spec["paths"].items():
        for method, op in item.items():
            if method.lower() in HTTP_METHODS:
                assert op.get("tags") == ["pipeline"], f"{method.upper()} {path} tag 错误"

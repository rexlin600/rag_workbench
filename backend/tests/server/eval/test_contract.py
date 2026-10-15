"""eval 域契约测试（评测集 7 操作 + 评测任务 8 操作，共 15 操作）。

断言每个操作出现在 ``app.openapi()``，且方法/路径形状/operationId/响应状态码
与 ``docs/frontend-redesign/api/openapi-draft.json`` 中 tag=eval 的操作一一对应
（口径同 scripts/check_contract_alignment.py：占位符变量名忽略，显式状态码 +
default 全量比对）。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

MY_PREFIXES = (
    "/eval/sets",
    "/eval/runs",
)

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
_PLACEHOLDER = re.compile(r"\{[^}/]+\}")

DRAFT_PATH = (
    Path(__file__).resolve().parents[4]
    / "docs"
    / "frontend-redesign"
    / "api"
    / "openapi-draft.json"
)

# 无 JSON 实体的操作：三个 204 删除 + 文件下载
_NO_CONTENT_OK = {
    "cancelEvalRun",
    "deleteEvalSet",
    "deleteEvalSetItem",
    "deleteEvalRun",
    "downloadEvalSetTemplate",
}


def _normalize(path: str) -> str:
    return _PLACEHOLDER.sub("{}", path)


def _collect(spec: dict) -> dict[tuple[str, str], dict]:
    ops: dict[tuple[str, str], dict] = {}
    for path, item in spec.get("paths", {}).items():
        for method, op in item.items():
            if method.lower() not in HTTP_METHODS:
                continue
            ops[(method.upper(), _normalize(path))] = {
                "operationId": op.get("operationId", ""),
                "responses": sorted(str(code) for code in (op.get("responses") or {})),
            }
    return ops


def _draft_ops() -> dict[tuple[str, str], dict]:
    draft = json.loads(DRAFT_PATH.read_text(encoding="utf-8"))
    ops: dict[tuple[str, str], dict] = {}
    for path, item in draft["paths"].items():
        for method, op in item.items():
            if method.lower() not in HTTP_METHODS:
                continue
            if op.get("tags") != ["eval"]:
                continue
            if not any(path == p or path.startswith(p + "/") for p in MY_PREFIXES):
                continue
            ops[(method.upper(), _normalize(path))] = {
                "operationId": op.get("operationId", ""),
                "responses": sorted(str(code) for code in (op.get("responses") or {})),
            }
    return ops


def test_domain_operation_count():
    assert len(_draft_ops()) == 15  # R2：+cancelEvalRun；+getEvalRunItem（逐题详情按需拉分块）


def test_operations_match_draft(contract_app):
    draft_ops = _draft_ops()
    live_ops = _collect(contract_app.openapi())

    missing = sorted(set(draft_ops) - set(live_ops))
    extra = sorted(
        key for key in set(live_ops) - set(draft_ops) if key[1].startswith(MY_PREFIXES)
    )
    assert not missing, f"契约有而实现无: {missing}"
    assert not extra, f"实现有而契约无（本域前缀内）: {extra}"

    for key in sorted(set(draft_ops) & set(live_ops)):
        d, live = draft_ops[key], live_ops[key]
        assert d["operationId"] == live["operationId"], (
            f"{key[0]} {key[1]} operationId 不一致: "
            f"目标 {d['operationId']} vs 实际 {live['operationId']}"
        )
        assert d["responses"] == live["responses"], (
            f"{key[0]} {key[1]} 响应码不一致: 目标 {d['responses']} vs 实际 {live['responses']}"
        )


def test_response_models_declared(contract_app):
    """除 204/文件下载外，每个操作都必须声明 response_model（供 orval 生成类型）。"""
    spec = contract_app.openapi()
    missing = []
    for item in spec["paths"].values():
        for method, op in item.items():
            if method.lower() not in HTTP_METHODS:
                continue
            op_id = op.get("operationId", "")
            if op_id in _NO_CONTENT_OK:
                continue
            for code, resp in (op.get("responses") or {}).items():
                if code == "default":
                    continue
                if not (resp.get("content") or {}):
                    missing.append(f"{op_id}({code})")
    assert not missing, f"缺少响应模型: {missing}"


def test_error_body_shape_in_default_response(contract_app):
    """default 响应引用统一错误体 ErrorBody（code/message/detail/trace_id）。"""
    spec = contract_app.openapi()
    assert "ErrorBody" in spec.get("components", {}).get("schemas", {})
    for item in spec["paths"].values():
        for method, op in item.items():
            if method.lower() not in HTTP_METHODS:
                continue
            default = (op.get("responses") or {}).get("default", {})
            schema = ((default.get("content") or {}).get("application/json") or {}).get("schema")
            assert schema and schema.get("$ref") == "#/components/schemas/ErrorBody", (
                f"{op.get('operationId')} 的 default 响应未引用 ErrorBody"
            )

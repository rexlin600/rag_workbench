"""model_management 域契约测试（BE-A2：厂商/凭据/提示词）。

口径同 ``scripts/check_contract_alignment.py``：占位符变量名忽略，
显式状态码 + default 全量比对，operationId 一一对应。
（/llm /embedding /rerank /vector /web-search 前缀属 BE-A1 的 test_contract.py。）
"""

from __future__ import annotations

import json
import re
from pathlib import Path

MY_PREFIXES = ("/models", "/providers", "/credentials", "/prompts")

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
_PLACEHOLDER = re.compile(r"\{[^}/]+\}")

DRAFT_PATH = (
    Path(__file__).resolve().parents[4]
    / "docs"
    / "frontend-redesign"
    / "api"
    / "openapi-draft.json"
)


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
            if op.get("tags") != ["model_management"]:
                continue
            if not any(path == p or path.startswith(p + "/") for p in MY_PREFIXES):
                continue
            ops[(method.upper(), _normalize(path))] = {
                "operationId": op.get("operationId", ""),
                "responses": sorted(str(code) for code in (op.get("responses") or {})),
            }
    return ops


def test_domain_operation_count():
    # 厂商数据重构：目录 3 操作（listModels/getModel/listModelProviders）下线，
    # 厂商 CRUD 5 操作上线；凭据 3 操作（listProviderOptions/listBindableCredentials/
    # getCredentialUsage）与提示词操作保持不变
    assert len(_draft_ops()) == 24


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
            f"{key[0]} {key[1]} operationId 不一致: 目标 {d['operationId']} vs 实际 {live['operationId']}"
        )
        assert d["responses"] == live["responses"], (
            f"{key[0]} {key[1]} 响应码不一致: 目标 {d['responses']} vs 实际 {live['responses']}"
        )


def test_response_models_declared(contract_app):
    """除 204（deleteCredential/deletePrompt）外，每个操作都声明响应实体。"""
    spec = contract_app.openapi()
    no_content_ok = {"deleteCredential", "deletePrompt"}
    missing = []
    for item in spec["paths"].values():
        for op in item.values():
            if not isinstance(op, dict) or "operationId" not in op:
                continue
            op_id = op.get("operationId", "")
            if op_id not in {
                "listModels",
                "getModel",
                "listModelProviders",
                "listCredentials",
                "createCredential",
                "updateCredential",
                "deleteCredential",
                "revealCredential",
                "testCredentialConnection",
                "rotateCredential",
                "listPrompts",
                "createPrompt",
                "getPrompt",
                "updatePrompt",
                "setPromptStatus",
                "deletePrompt",
                "batchPrompts",
                "createPromptOptimization",
            }:
                continue
            if op_id in no_content_ok:
                continue
            for code, resp in (op.get("responses") or {}).items():
                if code == "default":
                    continue
                schema = resp.get("content", {}).get("application/json", {}).get("schema")
                if schema is None:
                    missing.append(f"{op_id}({code})")
    assert not missing, f"缺少响应模型: {missing}"

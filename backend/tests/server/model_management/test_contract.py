"""model_management 域契约测试（BE-A1：五类模型/向量/搜索配置 + 任务模型，38 操作）。

断言每个操作出现在 ``app.openapi()``，且方法/路径形状/operationId/响应状态码
与 ``docs/frontend-redesign/api/openapi-draft.json`` 中 tag=model_management、
属于本域前缀的操作一一对应（口径同 scripts/check_contract_alignment.py：
占位符变量名忽略，显式状态码 + default 全量比对）。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# 本域路径前缀（tag=model_management 中其余 /credentials /models /catalog /prompts
# 属于 BE-A2，不在本测试范围）
MY_PREFIXES = (
    "/llm/configs",
    "/llm-tasks",
    "/embedding/configs",
    "/rerank/configs",
    "/vector/stores",
    "/web-search/configs",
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
    ops = {}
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
    # 33 + 5（阶段 6a /llm-tasks CRUD）
    assert len(_draft_ops()) == 38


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
    """本域 38 操作中，除 204 无实体操作外都必须声明响应模型（供 orval 生成类型）。

    共享包内其他批次（catalog/credentials/prompts）的操作不在此断言范围。
    """
    my_op_ids = {op["operationId"] for op in _draft_ops().values()}
    no_content_ok = {"deleteLlmConfig", "deleteEmbeddingConfig", "deleteRerankConfig",
                     "deleteVectorStore", "deleteWebSearchConfig", "deleteLlmTask"}
    spec = contract_app.openapi()
    missing = []
    for item in spec["paths"].values():
        for op in item.values():
            if not isinstance(op, dict) or "operationId" not in op:
                continue
            op_id = op.get("operationId", "")
            if op_id not in my_op_ids or op_id in no_content_ok:
                continue
            for code, resp in (op.get("responses") or {}).items():
                if code == "default":
                    continue
                schema = (
                    resp.get("content", {}).get("application/json", {}).get("schema")
                )
                if schema is None:
                    missing.append(f"{op_id}({code})")
    assert not missing, f"缺少响应模型: {missing}"

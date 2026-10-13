#!/usr/bin/env python3
"""契约对齐核查：当前 FastAPI 路由表面 vs 目标 openapi-draft.json。

口径（与 J1 契约签收单一致）：
- 对比 HTTP 方法 + 路径形状（占位符变量名忽略，{id} 与 {record_id} 视为同形）
- 默认忽略 /api/health、/openapi.json、/docs 等非业务路径
- --check-responses 时同时对比每个操作的响应状态码集合
- --check-operation-ids 时对比 operationId（前端 hooks 命名依赖）

用法::

    backend/.venv/bin/python backend/scripts/check_contract_alignment.py \
        [--draft docs/frontend-redesign/api/openapi-draft.json] \
        [--check-responses] [--check-operation-ids] [--json]

退出码：0 = 完全对齐；1 = 存在缺失/多出/差异。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(REPO_DIR))

os.environ.setdefault("TESTING", "true")

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
IGNORED_PATH_PATTERNS = (
    re.compile(r"^/api/health$"),
    re.compile(r"^/$"),
    re.compile(r"^/openapi\.json$"),
    re.compile(r"^/docs"),
)

PLACEHOLDER = re.compile(r"\{[^}/]+\}")


def normalize_path(path: str) -> str:
    """忽略占位符变量名：/a/{x} 与 /a/{y} 同形。"""
    return PLACEHOLDER.sub("{}", path)


def collect_ops(spec: dict, strip_prefix: str = "") -> dict[tuple[str, str], dict]:
    ops: dict[tuple[str, str], dict] = {}
    prefix_len = len(strip_prefix)
    for path, item in spec.get("paths", {}).items():
        norm = normalize_path(path[prefix_len:] if path.startswith(strip_prefix) else path)
        for method, op in item.items():
            if method.lower() not in HTTP_METHODS:
                continue
            ops[(method.upper(), norm)] = {
                "raw_path": path,
                "operationId": op.get("operationId", ""),
                "responses": sorted(
                    str(code) for code in (op.get("responses") or {}).keys()
                ),
            }
    return ops


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--draft",
        default=str(REPO_DIR / "docs/frontend-redesign/api/openapi-draft.json"),
    )
    parser.add_argument("--check-responses", action="store_true")
    parser.add_argument("--check-operation-ids", action="store_true")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args()

    from server.main import app  # noqa: E402  延迟导入避免 TESTING 前置失效

    live = app.openapi()
    live_ops = {
        key: op
        for key, op in collect_ops(live, strip_prefix="/api/v1").items()
        if not any(p.match(op["raw_path"]) for p in IGNORED_PATH_PATTERNS)
    }

    draft = json.load(open(args.draft))
    draft_ops = collect_ops(draft)

    missing = sorted(set(draft_ops) - set(live_ops))
    extra = sorted(set(live_ops) - set(draft_ops))
    response_diffs: list[dict] = []
    opid_diffs: list[dict] = []

    for key in sorted(set(draft_ops) & set(live_ops)):
        d, l = draft_ops[key], live_ops[key]
        if args.check_responses and d["responses"] != l["responses"]:
            response_diffs.append(
                {
                    "op": f"{key[0]} {key[1]}",
                    "draft": d["responses"],
                    "live": l["responses"],
                }
            )
        if args.check_operation_ids and d["operationId"] != l["operationId"]:
            opid_diffs.append(
                {
                    "op": f"{key[0]} {key[1]}",
                    "draft": d["operationId"],
                    "live": l["operationId"],
                }
            )

    if args.json:
        print(
            json.dumps(
                {
                    "draft_total": len(draft_ops),
                    "live_total": len(live_ops),
                    "matched": len(set(draft_ops) & set(live_ops)),
                    "missing": [f"{m[0]} {m[1]}" for m in missing],
                    "extra": [f"{e[0]} {e[1]}" for e in extra],
                    "response_diffs": response_diffs,
                    "operation_id_diffs": opid_diffs,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"目标契约操作数: {len(draft_ops)}  当前后端操作数: {len(live_ops)}  同形匹配: {len(set(draft_ops) & set(live_ops))}")
        if missing:
            print(f"\n[缺失] 目标有而后端无（{len(missing)}）:")
            for m in missing:
                print(f"  {m[0]:7} {m[1]}")
        if extra:
            print(f"\n[多出] 后端有而目标无（{len(extra)}）:")
            for e in extra:
                print(f"  {e[0]:7} {e[1]}")
        if response_diffs:
            print(f"\n[响应码差异]（{len(response_diffs)}）:")
            for r in response_diffs:
                print(f"  {r['op']}: 目标 {r['draft']} vs 实际 {r['live']}")
        if opid_diffs:
            print(f"\n[operationId 差异]（{len(opid_diffs)}）:")
            for o in opid_diffs:
                print(f"  {o['op']}: 目标 {o['draft']} vs 实际 {o['live']}")

    aligned = not missing and not extra and not response_diffs and not opid_diffs
    print("\n结果:", "✅ 完全对齐" if aligned else "❌ 存在差异")
    return 0 if aligned else 1


if __name__ == "__main__":
    raise SystemExit(main())

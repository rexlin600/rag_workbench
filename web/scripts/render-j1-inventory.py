#!/usr/bin/env python3
"""Render and verify the human J1 operation review inventory from the draft."""

import difflib
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "docs/frontend-redesign/api/openapi-draft.json"
OUTPUT = ROOT / "docs/frontend-redesign/api/J1-operation-inventory.md"
DOMAINS = ("model_management", "pipeline", "graph", "qa", "eval", "system")
METHODS = {"get", "post", "put", "patch", "delete"}


def schema_name(schema: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "type" in schema:
        return str(schema["type"])
    return "inline"


def content_names(response: dict) -> str:
    content = response.get("content", {})
    if not content:
        return "无响应体"
    return ", ".join(
        f"{media}: {schema_name(body['schema'])}"
        for media, body in content.items()
    )


def resolve_parameter(spec: dict, parameter: dict) -> dict:
    if "$ref" not in parameter:
        return parameter
    target = spec
    for segment in parameter["$ref"][2:].split("/"):
        target = target[segment.replace("~1", "/").replace("~0", "~")]
    return target


def render(spec: dict, digest: str) -> str:
    grouped = defaultdict(list)
    for path, methods in spec["paths"].items():
        for method, operation in methods.items():
            if method in METHODS:
                grouped[operation["tags"][0]].append((path, method, methods, operation))

    lines = [
        "# J1 全量操作签收清单（待评审）",
        "",
        f"草案 SHA-256：`{digest}`。本清单由 `python3 web/scripts/render-j1-inventory.py --write` 生成；仅记录待核对范围，**不代表前后端签收**。字段语义与 D1–D9 见 [J1 契约签收单](J1-contract-review.md)。",
        "",
        f"鉴权边界：`{spec['x-auth-boundary']['mode']}` / `{spec['x-auth-boundary']['status']}`；此项须与 169 个操作一同签收。",
        "",
        "签收时逐行核对请求参数及请求体、2xx 结构、错误体和状态码；通过后在 OpenAPI 中将该操作的 `x-contract-status` 改为 `reviewed`，再重新生成本清单。",
        "",
    ]
    for domain in DOMAINS:
        operations = grouped[domain]
        lines += [
            f"## {domain}（{len(operations)} 个操作）",
            "",
            "| 方法与路径 | operationId | 参数（* 必填） | 请求体 | 2xx 响应 | 错误码 | 来源 | 状态 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for path, method, path_item, operation in operations:
            parameters = {}
            for item in path_item.get("parameters", []) + operation.get("parameters", []):
                parameter = resolve_parameter(spec, item)
                parameters[(parameter["in"], parameter["name"])] = parameter
            params = ", ".join(
                f"{location}:{name}{'*' if parameter.get('required') else ''}"
                for (location, name), parameter in parameters.items()
            ) or "—"
            body = operation.get("requestBody", {}).get("content", {})
            request = ", ".join(f"{media}: {schema_name(value['schema'])}" for media, value in body.items()) or "—"
            success = ", ".join(
                f"{code}: {content_names(response)}"
                for code, response in operation["responses"].items()
                if code.startswith("2")
            )
            errors = ", ".join(
                code for code in operation["responses"] if not code.startswith("2")
            ) or "—"
            source = operation.get("x-contract-group", "基础")
            status = operation.get("x-contract-status", "缺失")
            lines.append(
                f"| `{method.upper()} {path}` | `{operation['operationId']}` | {params} | {request} | {success} | {errors} | {source} | {status} |"
            )
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    raw = SPEC.read_bytes()
    content = render(json.loads(raw), hashlib.sha256(raw).hexdigest())
    if "--write" in sys.argv[1:]:
        OUTPUT.write_text(content)
        print(f"Wrote {OUTPUT}")
        return
    current = OUTPUT.read_text() if OUTPUT.exists() else ""
    if current != content:
        diff = difflib.unified_diff(current.splitlines(), content.splitlines(),
                                    fromfile=str(OUTPUT), tofile="current OpenAPI", lineterm="")
        print("\n".join(list(diff)[:40]), file=sys.stderr)
        raise SystemExit("J1 operation inventory is stale; regenerate with --write and review the diff")
    print("J1 operation inventory matches the OpenAPI draft")


if __name__ == "__main__":
    main()

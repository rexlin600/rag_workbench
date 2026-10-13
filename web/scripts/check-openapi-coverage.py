#!/usr/bin/env python3
"""Check that the Sprint 1 draft covers every operation in plan B §7.2–§7.3."""

import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

METHODS = {"get", "post", "put", "patch", "delete"}
EXPECTED = {
    "model_management": 46,
    "pipeline": 28,
    "graph": 15,
    "qa": 6,
    "eval": 13,
    "G1 · qa 会话": 5,
    "G2 · 凭据库": 8,
    "G3 · 文档统一视图": 1,
    "G4 · 文件上传": 1,
    "G5 · 问答模版": 6,
    "G6 · 系统监控": 3,
}
DOMAINS = {
    "model_management": 54,
    "pipeline": 30,
    "graph": 15,
    "qa": 17,
    "eval": 13,
    "system": 3,
}
P0_DOMAINS = {
    "G1 · qa 会话": "qa",
    "G2 · 凭据库": "model_management",
    "G3 · 文档统一视图": "pipeline",
    "G4 · 文件上传": "pipeline",
    "G5 · 问答模版": "qa",
    "G6 · 系统监控": "system",
}


def load(location):
    if location.startswith(("http://", "https://")):
        with urlopen(location, timeout=15) as response:
            return json.load(response)
    return json.loads(Path(location).read_text())


def main():
    strict = "--strict" in sys.argv
    default_draft = Path(__file__).resolve().parents[2] / "docs/frontend-redesign/api/openapi-draft.json"
    location = next((arg for arg in sys.argv[1:] if arg != "--strict"),
                    str(default_draft))
    spec = load(location)
    def has_nullable(value):
        if isinstance(value, dict):
            return "nullable" in value or any(has_nullable(item) for item in value.values())
        if isinstance(value, list):
            return any(has_nullable(item) for item in value)
        return False

    assert not has_nullable(spec), \
        "Use JSON Schema null types instead of nullable in this OpenAPI 3.1 draft"
    has_api_prefix = any(path.startswith("/api/v1/") for path in spec["paths"])
    paths = {
        path.removeprefix("/api/v1"): methods
        for path, methods in spec["paths"].items()
        if (not has_api_prefix or path.startswith("/api/v1/"))
        and path.removeprefix("/api/v1") not in {"/healthz", "/readyz"}
    }
    operations = [
        (path, method, operation)
        for path, methods in paths.items()
        for method, operation in methods.items()
        if method in METHODS
    ]
    counts = Counter(operation.get("x-contract-group", operation["tags"][0])
                     for _, _, operation in operations)
    domains = Counter(operation["tags"][0] for _, _, operation in operations)
    ids = [operation["operationId"] for _, _, operation in operations]
    canonical_paths = [re.sub(r"\{[^{}]+\}", "{}", path) for path in paths]
    assert len(canonical_paths) == len(set(canonical_paths)), \
        "OpenAPI paths must not differ only by placeholder names"
    assert len(paths) == 85, f"Expected 85 paths, found {len(paths)}"
    assert len(operations) == 132, f"Expected 132 operations, found {len(operations)}"
    assert counts == EXPECTED, f"Domain operation mismatch: {counts - Counter(EXPECTED)}; missing: {Counter(EXPECTED) - counts}"
    assert domains == DOMAINS, f"Six-domain distribution mismatch: {domains}"
    assert {tag["name"] for tag in spec["tags"]} == set(DOMAINS), "OpenAPI tags must be the six domains"
    for _, _, operation in operations:
        group = operation.get("x-contract-group")
        if group is not None:
            assert group in P0_DOMAINS and operation["tags"] == [P0_DOMAINS[group]], \
                f"P0 group does not match its domain: {group}"
    assert len(ids) == len(set(ids)), "Duplicate operationId"
    assert all(not operation_id.startswith("base_") for operation_id in ids), \
        "Base operations must have stable, semantic operationIds"
    assert paths["/qa/orchestration/flow"]["get"].get("deprecated") is True
    model_detail = paths["/models/detail"]["get"]
    assert any(parameter.get("name") == "model_key"
               and parameter.get("in") == "query"
               and parameter.get("required") is True
               for parameter in model_detail["parameters"]), \
        "Model detail must pass model_key as a required query parameter"
    vector_delete = paths["/vector/stores/{provider}/{db}/collections/{name}/vectors"]["delete"]
    assert vector_delete["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/VectorDataDeleteRequest"
    }, "Vector bulk delete must declare its ID-list request body"
    assert "ids" in spec["components"]["schemas"]["VectorDataDeleteRequest"]["required"], \
        "Vector bulk delete must require IDs"
    answer = paths["/qa/answers"]["post"]
    assert answer["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/QaAnswerRequest"
    }, "QA request must use the target workbench schema"
    assert answer["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/QaAnswerResult"
    }, "QA JSON response must expose answer and session IDs"
    qa_request = spec["components"]["schemas"]["QaAnswerRequest"]
    assert set(qa_request["required"]) == {"question"}
    assert {"session_id", "preset_id", "library_ids", "model_key", "runtime_overrides",
            "attachment_file_ids"} <= set(
        qa_request["properties"]
    ), "QA request is missing workbench selections"
    schemas = spec["components"]["schemas"]
    done_data = schemas["SSEDoneEvent"]["properties"]["data"]
    assert {"answer_id", "session_id", "citations"} <= set(done_data["required"]), \
        "SSE done must identify the created session and answer"
    error_data = schemas["SSEErrorEvent"]["properties"]["data"]
    assert any("session_id" in part.get("required", []) for part in error_data["allOf"]), \
        "SSE error must identify a created session or explicitly return null"
    def required_fields(schema):
        if "$ref" in schema:
            return required_fields(spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]])
        fields = set(schema.get("required", []))
        for part in schema.get("allOf", []):
            fields.update(required_fields(part))
        return fields

    def resolve_parameter(parameter):
        if "$ref" in parameter:
            return spec["components"]["parameters"][parameter["$ref"].rsplit("/", 1)[-1]]
        return parameter

    for path, method, operation in operations:
        parameters = [resolve_parameter(parameter) for parameter in
                      paths[path].get("parameters", []) + operation.get("parameters", [])]
        parameter_keys = [(parameter["in"], parameter["name"]) for parameter in parameters]
        assert len(parameter_keys) == len(set(parameter_keys)), \
            f"Duplicate parameter declarations: {method.upper()} {path}"
        if method == "get":
            success_schema = operation["responses"].get("200", {}).get("content", {}).get(
                "application/json", {}).get("schema", {})
            ref_name = success_schema.get("$ref", "").rsplit("/", 1)[-1]
            if ref_name.endswith("Page") or ref_name.startswith("Paginated"):
                parameter_names = set()
                for parameter in parameters:
                    if parameter.get("in") == "query":
                        parameter_names.add(parameter["name"])
                assert {"page", "size"} <= parameter_names, \
                    f"Paged GET lacks page/size query parameters: {path}"
                page_schema = spec["components"]["schemas"][ref_name]
                assert {"items", "total", "page", "size"} <= required_fields(page_schema), \
                    f"Paged response lacks required pagination fields: {ref_name}"
        for code, response in operation["responses"].items():
            if str(code).startswith("2"):
                assert "#/components/schemas/Error" not in json.dumps(response), \
                    f"Success response uses Error: {method.upper()} {path} {code}"
                if code == "204":
                    assert "content" not in response, \
                        f"204 response must not declare a body: {method.upper()} {path}"
        placeholders = set(re.findall(r"\{([^}]+)\}", path))
        path_parameters = [parameter for parameter in parameters if parameter["in"] == "path"]
        names = [parameter["name"] for parameter in path_parameters]
        assert set(names) == placeholders, f"Path parameters differ: {method.upper()} {path}"
        assert len(names) == len(set(names)), f"Duplicate path parameter: {method.upper()} {path}"
        assert all(parameter.get("required") is True for parameter in path_parameters), \
            f"Optional path parameter: {method.upper()} {path}"

    def check_refs(value):
        if isinstance(value, dict):
            if "$ref" in value:
                ref = value["$ref"]
                assert ref.startswith("#/"), f"Unexpected external reference: {ref}"
                target = spec
                for segment in ref[2:].split("/"):
                    target = target[segment.replace("~1", "/").replace("~0", "~")]
            for child in value.values():
                check_refs(child)
        elif isinstance(value, list):
            for child in value:
                check_refs(child)

    check_refs(spec)
    status_counts = Counter(op.get("x-contract-status", "missing") for _, _, op in operations)
    auth_boundary = spec.get("x-auth-boundary", {})
    assert auth_boundary.get("mode") in {"pending", "jwt", "gateway"}, \
        "Authentication boundary mode is missing or invalid"
    assert auth_boundary.get("status") in {"proposed", "reviewed"}, \
        "Authentication boundary review status is missing or invalid"
    pending = [(path, method) for path, method, op in operations
               if op.get("x-contract-status") != "reviewed"]
    if strict:
        assert not pending, f"J1 cannot freeze with {len(pending)} unreviewed operations ({dict(status_counts)})"
        assert auth_boundary["status"] == "reviewed" and auth_boundary["mode"] != "pending", \
            "J1 cannot freeze before the authentication boundary is signed off"
    print(f"OpenAPI coverage: {len(paths)} paths, {len(operations)} operations; "
          f"contract status {dict(status_counts)}; authentication {auth_boundary['mode']}/{auth_boundary['status']}")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, KeyError, ValueError) as error:
        print(f"OpenAPI coverage failed: {error}", file=sys.stderr)
        sys.exit(1)

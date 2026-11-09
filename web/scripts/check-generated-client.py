#!/usr/bin/env python3
"""Check generated routes and the QA mutation against the OpenAPI server URL."""

import json
import os
import re
import sys
from pathlib import Path
from urllib.request import urlopen


def main() -> None:
    default_draft = Path(__file__).resolve().parents[2] / "docs/frontend-redesign/api/openapi-draft.json"
    source = os.environ.get("OPENAPI_INPUT", str(default_draft))
    if source.startswith(("http://", "https://")):
        with urlopen(source, timeout=15) as response:
            spec = json.load(response)
    else:
        spec = json.loads(Path(source).read_text())

    server_url = spec["servers"][0]["url"].rstrip("/")
    if not server_url.startswith("/"):
        raise ValueError(f"Expected a same-origin API server path, found {server_url!r}")

    generated = Path(__file__).resolve().parents[1] / "src/api/generated"
    domain_dirs = {path.name for path in generated.iterdir() if path.is_dir()} - {"model"}
    expected_dirs = {"model-management", "pipeline", "graph", "qa", "eval"}
    if domain_dirs != expected_dirs:
        raise ValueError(f"Expected five generated domain directories, found {sorted(domain_dirs)}")
    url_functions = [
        function
        for file in generated.rglob("*.ts")
        if not file.name.endswith((".faker.ts", ".msw.ts"))
        for function in re.findall(r"export const get\w+Url\s*=.*?\n}\n", file.read_text(), re.S)
    ]
    expected_functions = sum(
        max(1, len(operation.get("requestBody", {}).get("content", {})))
        for methods in spec["paths"].values()
        for method, operation in methods.items()
        if method in {"get", "post", "put", "patch", "delete"}
    )
    if len(url_functions) != expected_functions:
        raise ValueError(f"Expected {expected_functions} URL functions, found {len(url_functions)}")
    routes = [re.findall(r"`(/[^`]+)`", function) for function in url_functions]
    if any(not route for route in routes):
        raise ValueError("A generated URL function has no route literal")
    routes = [route for function_routes in routes for route in function_routes]
    bad = [route for route in routes if not route.startswith(server_url + "/")]
    if bad:
        raise ValueError(f"Generated routes omit {server_url}: {bad[:5]}")

    qa = (generated / "qa/qa.ts").read_text()
    if f"`{server_url}/qa/answers`" not in qa:
        raise ValueError("QA answer URL does not use the OpenAPI server path")
    if "import axios from 'axios'" not in qa or "return axios.post(" not in qa:
        raise ValueError("Generated QA client must reject HTTP errors through axios")
    if "export const useSubmitQaAnswer" not in qa:
        raise ValueError("Missing generated QA answer hook")
    hook = qa.split("export const useSubmitQaAnswer", 1)[1].split("\nexport ", 1)[0]
    if "return useMutation(" not in hook:
        raise ValueError("POST /qa/answers must generate a mutation hook")
    models = (generated / "model-management/model-management.ts").read_text()
    # 厂商数据重构：模型目录端点（/models、/models/detail）已下线；厂商档案
    # CRUD 生成的 URL 必须带 server 前缀，删除走软删（204 无响应体）
    vendor_delete = models.split("export const deleteProviderVendor =", 1)[1].split("\nexport const ", 1)[0]
    if f"`{server_url}/providers/${{providerId}}`" not in vendor_delete or "return axios.delete(" not in vendor_delete:
        raise ValueError("Provider vendor delete must target the vendor path via axios.delete")
    pipeline = (generated / "pipeline/pipeline.ts").read_text()
    vector_delete = pipeline.split("export const deleteVectorCollectionVectors =", 1)[1].split("\nexport const ", 1)[0]
    if "return axios.delete(" not in vector_delete or "data: vectorDataDeleteRequest" not in vector_delete:
        raise ValueError("Vector bulk delete must send the ID-list body as Axios data")
    eval_client = (generated / "eval/eval.ts").read_text()
    for source, names in (
        # 阶段 3（产物登记退役）：uploadPipelineFile 随 /pipeline/files 端点下线，
        # multipart 断言仅保留评测集导入双内容端点
        (eval_client, ("createEvalSetWithFormData", "addEvalSetItemsWithFormData")),
    ):
        for name in names:
            function = source.split(f"export const {name} =", 1)[1].split("\nexport const ", 1)[0]
            if "new FormData()" not in function or "formData" not in function:
                raise ValueError(f"{name} must construct multipart FormData")
    for name in ("createEvalSetWithJson", "addEvalSetItemsWithJson"):
        if f"export const {name} =" not in eval_client:
            raise ValueError(f"Missing JSON variant {name} for a dual-content endpoint")
    print(f"Generated client: {len(routes)} route literals use {server_url}; QA POST uses mutation")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError) as error:
        print(f"Generated client check failed: {error}", file=sys.stderr)
        sys.exit(1)

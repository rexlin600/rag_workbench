"""Scalar 文档页，替代 FastAPI 默认 Swagger UI。"""

import re

from fastapi.testclient import TestClient

from foundation.infra.config import APP_NAME
from server.bootstrap.openapi import DOCS_URL, OPENAPI_DESCRIPTION, OPENAPI_TAGS, OPENAPI_URL
from server.main import app

_CHINESE = re.compile(r"[\u4e00-\u9fff]")


def test_scalar_docs_page():
    with TestClient(app) as client:
        response = client.get(DOCS_URL)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert f"<title>{APP_NAME}</title>" in response.text
    assert "@scalar/api-reference" in response.text
    assert f'"url": "{OPENAPI_URL}"' in response.text
    assert '"agent": {"disabled": true}' in response.text
    assert "swagger-ui" not in response.text.lower()


def test_swagger_and_redoc_are_disabled():
    schema_paths = app.openapi()["paths"]
    assert "/docs" not in schema_paths
    assert OPENAPI_URL not in schema_paths
    assert "/redoc" not in schema_paths
    assert "/docs/oauth2-redirect" not in schema_paths
    assert "/api/docs" not in schema_paths
    assert "/api/openapi.json" not in schema_paths
    assert "/api/redoc" not in schema_paths


def test_openapi_schema_uses_scalar_metadata():
    with TestClient(app) as client:
        response = client.get(OPENAPI_URL)

    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == APP_NAME
    assert schema["info"]["description"] == OPENAPI_DESCRIPTION
    assert "`/docs`" in schema["info"]["description"]
    assert "Swagger" in schema["info"]["description"]
    assert DOCS_URL not in schema["paths"]
    assert OPENAPI_URL not in schema["paths"]

    tag_names = [tag["name"] for tag in schema["tags"]]
    assert tag_names == [item["name"] for item in OPENAPI_TAGS]
    for tag in schema["tags"]:
        assert _CHINESE.search(tag["description"]), tag

    assert "/api/health" in schema["paths"]
    # 六域目标契约表面（132 操作，docs/frontend-redesign/api/openapi-draft.json）
    assert "/api/v1/llm/configs" in schema["paths"]
    assert "/api/v1/qa/answers" in schema["paths"]
    assert "/api/v1/eval/runs" in schema["paths"]
    assert "/api/v1/system/middleware" in schema["paths"]

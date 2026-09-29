"""模型目录路由单测：/api/v1/models/providers 与图标端点。"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from rag_workbench.routers.ai_config.model_catalog_router import router


@pytest.fixture(scope="module")
def client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    return TestClient(app)


def test_list_providers(client):
    res = client.get("/api/v1/models/providers")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    data = body["data"]
    assert len(data) >= 20
    deepseek = next(p for p in data if p["value"] == "deepseek")
    assert deepseek["default_urls"]["chat"] == "https://api.deepseek.com/v1"
    assert any(m["id"] for m in deepseek["models"])
    for m in deepseek["models"]:
        assert {"id", "name", "type", "reasoning", "input"} <= set(m.keys())


def test_list_providers_filter(client):
    res = client.get("/api/v1/models/providers", params={"model_type": "embedding"})
    assert res.status_code == 200
    data = res.json()["data"]
    assert data
    for p in data:
        assert "embedding" in p["model_types"]


def test_list_providers_bad_type(client):
    res = client.get("/api/v1/models/providers", params={"model_type": "nope"})
    assert res.status_code == 400


def test_provider_icon(client):
    res = client.get("/api/v1/models/providers/deepseek/icon")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("image/svg+xml")
    assert b"<svg" in res.content[:400]


def test_provider_icon_404(client):
    res = client.get("/api/v1/models/providers/no_such/icon")
    assert res.status_code == 404

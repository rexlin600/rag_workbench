"""模型目录服务单测：厂商列表、类型过滤、模型清单与名称匹配。"""

import pytest

from foundation.provider_registry.catalog import get_model_catalog_service
from foundation.provider_registry.catalog.catalog_service import ModelCatalogService


@pytest.fixture(scope="module")
def svc() -> ModelCatalogService:
    return get_model_catalog_service()


def test_providers_loaded(svc):
    providers = svc.list_providers()
    assert len(providers) >= 20
    ids = {p["value"] for p in providers}
    # WeKnora 云服务不引入；主流厂商必须在
    assert "weknoracloud" not in ids
    for expected in ("openai", "deepseek", "aliyun", "zhipu", "siliconflow", "volcengine"):
        assert expected in ids
    orders = [p["order"] for p in providers]
    assert orders == sorted(orders)


def test_provider_dto_fields(svc):
    p = svc.get_provider("deepseek")
    assert p["label"] == "DeepSeek"
    assert p["default_urls"]["chat"] == "https://api.deepseek.com/v1"
    assert p["api_key_env_default"] == "DEEPSEEK_API_KEY"
    assert p["requires_auth"] is True
    assert p["website"].startswith("https://")
    # 列表 DTO 默认不带模型；get_provider 是概要
    assert "models" not in p


def test_filter_by_model_type(svc):
    chat_ids = {p["value"] for p in svc.list_providers("chat")}
    emb_ids = {p["value"] for p in svc.list_providers("embedding")}
    rerank_ids = {p["value"] for p in svc.list_providers("rerank")}
    assert {"openai", "deepseek", "aliyun"} <= chat_ids
    assert "jina" in emb_ids and "jina" in rerank_ids
    # deepseek 只提供对话模型
    assert "deepseek" not in emb_ids
    for p in svc.list_providers("embedding"):
        assert all(m["type"] == "embedding" for m in p["models"])


def test_unknown_model_type_raises(svc):
    with pytest.raises(ValueError):
        svc.list_providers("nope")


def test_list_models_hides_pattern_only_and_deprecated(svc):
    models = svc.list_models("aliyun", "chat")
    assert models, "aliyun 应有 chat 目录模型"
    for m in models:
        assert m["id"], "纯通配条目不应出现在下拉中"
        assert m["type"] == "chat"
    emb = svc.list_models("aliyun", "embedding")
    assert any(m["dimension"] for m in emb)


def test_find_model_exact_and_glob(svc):
    exact = svc.find_model("deepseek", "deepseek-v4-pro", "chat")
    assert exact and exact["context_window"] == 1_000_000
    assert exact["max_output_tokens"] == 384_000

    glob = svc.find_model("aliyun", "qwen3.8-max-plus", "chat")
    assert glob and glob["id"] == "qwen3.8-max-plus"
    assert glob["source"].startswith("https://")

    assert svc.find_model("generic", "not-in-catalog", "chat") is None
    assert svc.find_model("deepseek", "", "chat") is None

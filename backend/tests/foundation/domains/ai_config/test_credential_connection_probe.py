"""凭据连通性探测服务测试：厂商可测试性分类 / 向量库参数派生 / 探测分发。"""

from __future__ import annotations

import pytest

from foundation.domains.ai_config.services.credential_connection_probe import (
    ProviderTestSupport,
    _vector_probe_params,
    describe_provider_test,
)
from foundation.domains.ai_config.services.credential_connection_probe import (
    test_credential_connection as probe_credential,
)

pytestmark = pytest.mark.asyncio


class _CredRow:
    """探测服务只读这些列（duck-type，避免依赖 ORM 会话）。"""

    def __init__(
        self,
        provider: str,
        *,
        endpoint: str | None = None,
        api_key_cipher: str | None = None,
        access_key_cipher: str | None = None,
        secret_key_cipher: str | None = None,
        username_cipher: str | None = None,
        password_cipher: str | None = None,
    ):
        self.provider = provider
        self.endpoint = endpoint
        self.api_key_cipher = api_key_cipher
        self.access_key_cipher = access_key_cipher
        self.secret_key_cipher = secret_key_cipher
        self.username_cipher = username_cipher
        self.password_cipher = password_cipher


# --------------------------------------------------------------- 可测试性分类
async def test_describe_vector_providers_require_endpoint():
    """向量库厂商可测但接入点为实例专属（DashVector 无全局默认端点）。"""
    for provider in ("dashvector", "milvus", "qdrant", "weaviate", "elasticsearch"):
        support = describe_provider_test(provider)
        assert support == ProviderTestSupport(
            supported=True,
            requires_endpoint=True,
            note="接入点为实例专属地址，需在凭据中填写 Endpoint 后测试",
        )


async def test_describe_pg_like_without_endpoint():
    """PostgreSQL/pgvector：无接入点也按本服务 DATABASE_URL 探测。"""
    for provider in ("postgresql", "pgvector"):
        support = describe_provider_test(provider)
        assert support.supported is True
        assert support.requires_endpoint is False


async def test_describe_model_providers_supported():
    """有默认端点的模型厂商 / generic（带 Endpoint）可测。"""
    assert describe_provider_test("openai") == ProviderTestSupport(supported=True)
    generic = describe_provider_test("generic")
    assert generic.supported is True and generic.requires_endpoint is True


async def test_describe_untestable_providers():
    """联网搜索（耗配额）/ 本地推理 / 未入册标识 → 不可测 + 原因。"""
    for provider in ("tavily", "serpapi", "bing"):
        support = describe_provider_test(provider)
        assert support.supported is False
        assert "搜索配额" in support.note

    hf = describe_provider_test("huggingface")
    assert hf.supported is False and "本地推理" in hf.note

    manual = describe_provider_test("neo4j-集群")
    assert manual.supported is False and "未入厂商注册表" in manual.note


# ------------------------------------------------------------ 向量库参数派生
def _params(vs_type: str, endpoint: str, **kw):
    base = {"api_key": None, "username": None, "password": None}
    return _vector_probe_params(vs_type, endpoint, **{**base, **kw})


async def test_vector_params_dashvector_strips_scheme():
    params = _params("dashvector", "https://vrs-abc.api-server.dashvector.cn-hangzhou.aliyuncs.com", api_key="dv-key")
    assert params["endpoint"] == "vrs-abc.api-server.dashvector.cn-hangzhou.aliyuncs.com"
    assert params["api_key"] == "dv-key"


async def test_vector_params_milvus_host_port_and_tls():
    params = _params("milvus", "localhost:19530", username="root", password="milvus")
    assert params == {"host": "localhost", "port": 19530, "secure": False, "username": "root", "password": "milvus"}

    params = _params("milvus", "https://in03-xyz.serverless.gcp-us-west1.cloud.zilliz.com")
    assert params["port"] == 443 and params["secure"] is True


async def test_vector_params_tencent_maps_password_to_api_key():
    """basic 凭据的 password 在腾讯向量库语义上即 api key。"""
    params = _params("tencent_vectordb", "http://10.0.0.8:8080", username="root", password="key=today")
    assert params["addr"] == "http://10.0.0.8:8080"
    assert params["username"] == "root"
    assert params["api_key"] == "key=today"


async def test_vector_params_postgres_url_parse():
    params = _params("postgresql", "postgresql://u:p@db.host:5433/foundation", username="u2", password="p2")
    assert params["host"] == "db.host"
    assert params["port"] == 5433
    assert params["database"] == "foundation"
    # 凭据密钥优先于 URL 内嵌账号
    assert params["username"] == "u2" and params["password"] == "p2"


# ----------------------------------------------------------------- 探测分发
async def test_unsupported_provider_returns_note():
    ok, message, latency = await probe_credential(_CredRow("tavily", api_key_cipher="x"))
    assert ok is False
    assert "搜索配额" in message
    assert latency is None


async def test_vector_provider_missing_endpoint():
    ok, message, _ = await probe_credential(_CredRow("dashvector", api_key_cipher="x"))
    assert ok is False
    assert "未填写接入点地址" in message


async def test_generic_without_endpoint_asked_to_fill():
    """generic（需 Endpoint）未填接入点 → ok=False + 可操作提示（不触网）。"""
    ok, message, _ = await probe_credential(_CredRow("generic", api_key_cipher="x"))
    assert ok is False
    assert "Endpoint" in message


async def test_vector_provider_dispatches_real_probe(monkeypatch):
    """向量库厂商走 vector_store_registry 探针（线程池内执行）。"""
    from foundation.domains.ai_config.vector_store_registry import probes

    captured: dict = {}

    def _fake_probe(vs_type, params):
        captured["type"] = vs_type
        captured["params"] = params
        return True, "DashVector 连接成功"

    monkeypatch.setattr(probes, "test_vector_store_connection", _fake_probe)
    ok, message, latency = await probe_credential(
        _CredRow("dashvector", endpoint="vrs-abc.api-server.dashvector.cn-hangzhou.aliyuncs.com", api_key_cipher="enc")
    )
    assert ok is True and "DashVector 连接成功" in message
    assert latency is not None
    assert captured["type"] == "dashvector"
    assert captured["params"]["endpoint"].startswith("vrs-abc")


async def test_qianfan_ak_sk_uses_oauth(monkeypatch):
    from foundation.infra.secrets import encrypt_secret

    from foundation.domains.ai_config.services import credential_connection_probe as svc

    async def _fake_oauth(ak, sk, timeout):
        assert (ak, sk) == ("ak-plain", "sk-plain")
        return True, "AK·SK 有效（OAuth access_token 获取成功）", 8

    monkeypatch.setattr(svc, "_probe_qianfan_ak_sk", _fake_oauth)
    ok, message, _ = await probe_credential(
        _CredRow(
            "qianfan",
            access_key_cipher=encrypt_secret("ak-plain"),
            secret_key_cipher=encrypt_secret("sk-plain"),
        )
    )
    assert ok is True and "AK·SK 有效" in message


async def test_model_provider_endpoint_overrides_default(monkeypatch):
    """凭据 Endpoint 优先于厂商默认端点（代理/网关覆盖场景）。"""
    from foundation.domains.ai_config.services import credential_connection_probe as svc

    captured: dict = {}

    async def _fake_models(url, **kw):
        captured["url"] = url
        return True, "连通正常", 3

    monkeypatch.setattr(svc, "_probe_models_endpoint", _fake_models)
    ok, _, _ = await probe_credential(
        _CredRow("openai", endpoint="https://my-proxy.internal/v1", api_key_cipher="enc")
    )
    assert ok is True
    assert captured["url"] == "https://my-proxy.internal/v1/models"

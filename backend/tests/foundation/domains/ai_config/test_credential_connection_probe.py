"""凭据连通性探测服务测试：厂商可测试性分类 / 向量库参数派生 / 探测分发。

厂商数据重构后可测试性判定源 = 向量库类型目录 + 厂商管理表（ai_providers
的 base_url / generic 保留标识）；未入厂商管理的自定义标识不可测。
"""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import BigInteger
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from foundation.domains.ai_config.models.provider import Provider
from foundation.domains.ai_config.services.credential_connection_probe import (
    ProviderTestSupport,
    _vector_probe_params,
    describe_provider_test,
)
from foundation.domains.ai_config.services.credential_connection_probe import (
    test_credential_connection as probe_credential,
)

pytestmark = pytest.mark.asyncio


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sync_conn: SQLModel.metadata.create_all(
                sync_conn, tables=[Provider.__table__]
            )
        )
    session_local = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_local() as session:
        yield session
    await engine.dispose()


async def _seed_vendor(db_session, provider: str, *, base_url: str | None = None) -> None:
    db_session.add(Provider(provider=provider, display_name=provider, base_url=base_url))
    await db_session.commit()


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
async def test_describe_vector_providers_require_endpoint(db_session):
    """向量库厂商可测但接入点为实例专属（DashVector 无全局默认端点）。"""
    for provider in ("dashvector", "milvus", "qdrant", "elasticsearch"):
        support = await describe_provider_test(db_session, provider)
        assert support == ProviderTestSupport(
            supported=True,
            requires_endpoint=True,
            note="接入点为实例专属地址，需在凭据中填写 Endpoint 后测试",
        )


async def test_describe_pg_like_without_endpoint(db_session):
    """PostgreSQL/pgvector：无接入点也按本服务 DATABASE_URL 探测。"""
    for provider in ("postgresql", "pgvector"):
        support = await describe_provider_test(db_session, provider)
        assert support.supported is True
        assert support.requires_endpoint is False


async def test_describe_model_providers_supported(db_session):
    """厂商管理表配置了 base_url 的厂商可默认探测；generic 需 Endpoint。"""
    await _seed_vendor(db_session, "openai", base_url="https://api.openai.com/v1")
    support = await describe_provider_test(db_session, "openai")
    assert support == ProviderTestSupport(supported=True)

    await _seed_vendor(db_session, "generic")
    generic = await describe_provider_test(db_session, "generic")
    assert generic.supported is True and generic.requires_endpoint is True


async def test_describe_untestable_providers(db_session):
    """未配置 base_url（联网搜索类）→ 可测但需 Endpoint；未入管理表 → 不可测。"""
    for provider in ("tavily", "serpapi", "bing"):
        await _seed_vendor(db_session, provider)
        support = await describe_provider_test(db_session, provider)
        assert support.supported is True
        assert support.requires_endpoint is True

    manual = await describe_provider_test(db_session, "neo4j-集群")
    assert manual.supported is False and "未入厂商管理" in manual.note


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
    params = _params("tencent_vectordb", "http://10.0.0.8:18080", username="root", password="key=today")
    assert params["addr"] == "http://10.0.0.8:18080"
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
async def test_vendor_without_base_url_asks_for_endpoint(db_session):
    """已入管理表但未配 BaseURL 的厂商：缺 Endpoint → ok=False + 可操作提示。"""
    await _seed_vendor(db_session, "tavily")
    ok, message, latency = await probe_credential(
        _CredRow("tavily", api_key_cipher="x"), session=db_session
    )
    assert ok is False
    assert "Endpoint" in message
    assert latency is None


async def test_unregistered_provider_returns_note(db_session):
    """未入厂商管理的自定义标识 → ok=False + 原因（前端据此屏蔽按钮）。"""
    ok, message, latency = await probe_credential(
        _CredRow("neo4j-集群", api_key_cipher="x"), session=db_session
    )
    assert ok is False
    assert "未入厂商管理" in message
    assert latency is None


async def test_vector_provider_missing_endpoint(db_session):
    ok, message, _ = await probe_credential(
        _CredRow("dashvector", api_key_cipher="x"), session=db_session
    )
    assert ok is False
    assert "未填写接入点地址" in message


async def test_generic_without_endpoint_asked_to_fill(db_session):
    """generic（需 Endpoint）未填接入点 → ok=False + 可操作提示（不触网）。"""
    await _seed_vendor(db_session, "generic")
    ok, message, _ = await probe_credential(
        _CredRow("generic", api_key_cipher="x"), session=db_session
    )
    assert ok is False
    assert "Endpoint" in message


async def test_vector_provider_dispatches_real_probe(db_session, monkeypatch):
    """向量库厂商走 vector_store_registry 探针（线程池内执行）。"""
    from foundation.domains.ai_config.vector_store_registry import probes

    captured: dict = {}

    def _fake_probe(vs_type, params):
        captured["type"] = vs_type
        captured["params"] = params
        return True, "DashVector 连接成功"

    monkeypatch.setattr(probes, "test_vector_store_connection", _fake_probe)
    ok, message, latency = await probe_credential(
        _CredRow("dashvector", endpoint="vrs-abc.api-server.dashvector.cn-hangzhou.aliyuncs.com", api_key_cipher="enc"),
        session=db_session,
    )
    assert ok is True and "DashVector 连接成功" in message
    assert latency is not None
    assert captured["type"] == "dashvector"
    assert captured["params"]["endpoint"].startswith("vrs-abc")


async def test_model_provider_endpoint_overrides_default(db_session, monkeypatch):
    """凭据 Endpoint 优先于厂商管理表默认端点（代理/网关覆盖场景）。"""
    from foundation.domains.ai_config.services import credential_connection_probe as svc

    await _seed_vendor(db_session, "openai", base_url="https://api.openai.com/v1")
    captured: dict = {}

    async def _fake_models(url, **kw):
        captured["url"] = url
        return True, "连通正常", 3

    monkeypatch.setattr(svc, "_probe_models_endpoint", _fake_models)
    ok, _, _ = await probe_credential(
        _CredRow("openai", endpoint="https://my-proxy.internal/v1", api_key_cipher="enc"),
        session=db_session,
    )
    assert ok is True
    assert captured["url"] == "https://my-proxy.internal/v1/models"


async def test_model_provider_falls_back_to_vendor_base_url(db_session, monkeypatch):
    """凭据未填 Endpoint 时回落厂商管理表 base_url。"""
    from foundation.domains.ai_config.services import credential_connection_probe as svc

    await _seed_vendor(db_session, "openai", base_url="https://api.openai.com/v1")
    captured: dict = {}

    async def _fake_models(url, **kw):
        captured["url"] = url
        return True, "连通正常", 3

    monkeypatch.setattr(svc, "_probe_models_endpoint", _fake_models)
    ok, _, _ = await probe_credential(
        _CredRow("openai", api_key_cipher="enc"), session=db_session
    )
    assert ok is True
    assert captured["url"] == "https://api.openai.com/v1/models"

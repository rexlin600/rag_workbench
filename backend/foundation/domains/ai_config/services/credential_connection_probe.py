"""凭据连通性探测服务：凭据库「测试」按钮的厂商分类探测口径。

三类厂商、三种探测手段（均为只读探测，不做业务调用、不消耗推理配额）：

1. **向量库厂商**（向量库类型目录命中：dashvector / milvus / qdrant / weaviate /
   elasticsearch / opensearch / doris / tencent_vectordb / postgresql…）——
   复用 ``vector_store_registry.probes`` 的真连接探针（SDK / 协议级），
   连接参数由凭据行派生（endpoint + 解密后的密钥）。此类厂商接入点为
   实例专属（如 DashVector 的 ``vrs-xxx.api-server.dashvector...``），
   **必须**凭据填写 Endpoint 才能测试；PostgreSQL/pgvector 例外（无
   Endpoint 时回落本服务 DATABASE_URL）。
2. **模型厂商**（注册表 ``default_base_urls`` 非空）——OpenAI 兼容
   ``GET {base_url}/models`` 轻量探测（凭据 Endpoint 优先于厂商默认端点，
   供代理/网关场景覆盖）；百度千帆 AK·SK 走 OAuth access_token 免费探测。
3. **不可自动测试厂商**——联网搜索（tavily/serpapi/bing，验证需消耗搜索
   配额）、本地推理（huggingface，无固定服务端点）与未入册的自定义服务
   标识：``describe_provider_test`` 返回 ``supported=False`` 与原因，
   前端据此屏蔽测试按钮并悬浮展示原因。
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from foundation.domains.ai_config.vector_store_registry.catalog import (
    get_vector_store_catalog_service,
)
from foundation.engine.provider.catalog_service import get_model_catalog_service

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = 10

# 向量库厂商里唯一无需 Endpoint 的类型：探测回落本服务 DATABASE_URL。
_PG_LIKE_TYPES = {"postgresql", "pgvector"}

# 向量库类型目录之外的等价标识（与引擎凭据别名组同口径）。
_VECTOR_TYPE_ALIASES = {"pgvector": "postgresql"}


def _vector_type_for(provider: str) -> str | None:
    """厂商标识 → 向量库类型目录标识（未命中返回 None）。"""
    key = (provider or "").strip().lower()
    key = _VECTOR_TYPE_ALIASES.get(key, key)
    catalog = get_vector_store_catalog_service()
    return key if catalog.get_type(key) is not None else None

# 百度千帆 AK·SK：OAuth access_token 探测（免费、不消耗配额，且能精确验证密钥对）。
_QIANFAN_TOKEN_URL = "https://aip.baidubce.com/oauth/2.0/token"


@dataclass(frozen=True)
class ProviderTestSupport:
    """厂商的凭据可测试性（前端按钮启用/禁用与悬浮提示的数据源）。"""

    supported: bool
    requires_endpoint: bool = False
    note: str = ""


def _strip_scheme(endpoint: str) -> tuple[str, bool]:
    """剥掉 scheme，返回 (host[:port], 是否 https)。"""
    value = (endpoint or "").strip()
    secure = value.lower().startswith("https://")
    for prefix in ("https://", "http://"):
        if value.lower().startswith(prefix):
            value = value[len(prefix):]
            break
    return value.rstrip("/"), secure


def _split_host_port(endpoint: str, default_port: int) -> tuple[str, int, bool]:
    host, secure = _strip_scheme(endpoint)
    if ":" in host and not host.startswith("["):
        host_part, _, port_part = host.rpartition(":")
        if port_part.isdigit():
            return host_part, int(port_part), secure
    # https 未写端口时按标准端口 443（如 Zilliz Serverless 域名直连）
    return host, (443 if secure else default_port), secure


def describe_provider_test(provider: str | None) -> ProviderTestSupport:
    """厂商 → 凭据可测试性（纯静态数据判定，不触网、不查库）。

    判定顺序：向量库类型目录 → 注册表 default_base_urls → generic →
    其余注册厂商（websearch/本地推理）→ 未入册自定义标识。
    """
    key = (provider or "").strip().lower()
    if not key:
        return ProviderTestSupport(
            supported=False, note="厂商为空，无法测试"
        )

    # 1) 向量库类型：真连接探针；除 PostgreSQL 系外需凭据自带 Endpoint
    if _vector_type_for(key) is not None:
        if key in _PG_LIKE_TYPES:
            return ProviderTestSupport(
                supported=True,
                note="未填接入点时按本服务 DATABASE_URL 探测",
            )
        return ProviderTestSupport(
            supported=True,
            requires_endpoint=True,
            note="接入点为实例专属地址，需在凭据中填写 Endpoint 后测试",
        )

    provider_dto = get_model_catalog_service().get_provider(key) or {}

    # 2) 模型厂商：默认端点 /models 轻量探测
    if any(provider_dto.get("default_urls", {}).values()):
        return ProviderTestSupport(supported=True)

    # 3) generic（自定义 OpenAI 兼容）：Endpoint 即探测地址
    if key == "generic" or provider_dto:
        if key == "generic":
            return ProviderTestSupport(
                supported=True,
                requires_endpoint=True,
                note="自定义接入点，需在凭据中填写 Endpoint 后按 OpenAI 兼容口径探测",
            )
        capabilities = set(provider_dto.get("model_types") or [])
        # providers.json 的显式 capabilities（vector/websearch 等）不在 catalog DTO 里，
        # 从内置定义补齐，用于给不可测厂商分型提示
        from foundation.domains.ai_config.services.catalog_sync_service import (
            _load_builtin_docs,
        )

        definition = _load_builtin_docs()[0].get(key) or {}
        capabilities |= set(definition.get("capabilities") or [])
        if "websearch" in capabilities and not capabilities - {"websearch"}:
            return ProviderTestSupport(
                supported=False,
                note="联网搜索厂商无免费探测接口（真实验证会消耗搜索配额），暂不支持自动测试",
            )
        if key == "huggingface":
            return ProviderTestSupport(
                supported=False,
                note="本地推理厂商无固定服务端点，暂不支持自动测试",
            )
        return ProviderTestSupport(
            supported=False, note="该厂商未提供可探测的默认端点，暂不支持自动测试"
        )

    # 4) 未入册的自定义服务标识（neo4j-集群等）：无法判定探测口径
    return ProviderTestSupport(
        supported=False,
        note="自定义服务标识未入厂商注册表，请在对应配置页测试连接",
    )


def _vector_probe_params(
    vs_type: str,
    endpoint: str,
    *,
    api_key: str | None,
    username: str | None,
    password: str | None,
) -> dict[str, Any]:
    """凭据行 → 向量库探针连接参数（endpoint 解析成各类型期望的形态）。"""
    params: dict[str, Any] = {}
    if vs_type == "dashvector":
        host, _ = _strip_scheme(endpoint)
        params["endpoint"] = host
        params["api_key"] = api_key
    elif vs_type == "milvus":
        host, port, secure = _split_host_port(endpoint, 19530)
        params.update({"host": host, "port": port, "secure": secure})
        if api_key:
            params["token"] = api_key
        if username or password:
            params.update({"username": username or "", "password": password or ""})
    elif vs_type == "qdrant":
        host, port, secure = _split_host_port(endpoint, 6334)
        params.update({"host": host, "port": port, "use_tls": secure})
        if api_key:
            params["api_key"] = api_key
    elif vs_type == "weaviate":
        host, secure = _strip_scheme(endpoint)
        params.update({"host": host, "scheme": "https" if secure else "http"})
        if api_key:
            params["api_key"] = api_key
    elif vs_type == "tencent_vectordb":
        addr, _ = _strip_scheme(endpoint)
        scheme = "https" if (endpoint or "").strip().lower().startswith("https://") else "http"
        params["addr"] = f"{scheme}://{addr}"
        if username:
            params["username"] = username
        # 腾讯向量库认证是 username + api_key 成对；basic 凭据的 password 语义即 api key
        token = api_key or password
        if token:
            params["api_key"] = token
    elif vs_type in ("elasticsearch", "opensearch"):
        addr, _ = _strip_scheme(endpoint)
        scheme = "https" if (endpoint or "").strip().lower().startswith("https://") else "http"
        params["addr"] = f"{scheme}://{addr}"
        if username:
            params["username"] = username
        if password:
            params["password"] = password
    elif vs_type == "doris":
        host, port, _ = _split_host_port(endpoint, 9030)
        params.update({"addr": f"{host}:{port}"})
        if username:
            params["username"] = username
        if password:
            params["password"] = password
    elif vs_type in _PG_LIKE_TYPES:
        parsed = urlparse(endpoint) if "://" in (endpoint or "") else None
        if parsed and parsed.hostname:
            params.update(
                {
                    "host": parsed.hostname,
                    "port": parsed.port or 5432,
                    "database": (parsed.path or "/").lstrip("/") or None,
                }
            )
        else:
            host, port, _ = _split_host_port(endpoint or "", 5432)
            if host:
                params.update({"host": host, "port": port})
        if username:
            params["username"] = username
        if password:
            params["password"] = password
    return {k: v for k, v in params.items() if v not in (None, "")}


async def _probe_vector_store(
    provider: str, row, timeout_seconds: int
) -> tuple[bool, str, int | None]:
    from foundation.domains.ai_config.vector_store_registry.probes import (
        test_vector_store_connection,
    )
    from foundation.infra.secrets import try_decrypt

    params = _vector_probe_params(
        provider,
        (row.endpoint or "").strip(),
        api_key=try_decrypt(row.api_key_cipher),
        username=try_decrypt(row.username_cipher),
        password=try_decrypt(row.password_cipher),
    )
    started = time.perf_counter()
    ok, message = await asyncio.to_thread(
        test_vector_store_connection, provider, params
    )
    return ok, message, int((time.perf_counter() - started) * 1000)


async def _probe_models_endpoint(
    url: str,
    *,
    api_key: str | None,
    username: str | None,
    password: str | None,
    access_key: str | None,
    secret_key: str | None,
    timeout_seconds: int,
) -> tuple[bool, str, int | None]:
    """OpenAI 兼容 ``GET /models`` 探测（bearer / basic 双口径）。"""
    headers: dict[str, str] = {}
    auth: tuple[str, str] | None = None
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    elif username and password:
        auth = (username, password)
    elif access_key and secret_key:
        auth = (access_key, secret_key)
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.get(url, headers=headers, auth=auth)
    except httpx.HTTPError as exc:
        return False, f"端点不可达（{url}）：{exc}", None
    latency_ms = int((time.perf_counter() - started) * 1000)
    if resp.status_code == 200:
        return True, f"连通正常（HTTP 200，{latency_ms}ms）", latency_ms
    if resp.status_code in (401, 403):
        return (
            False,
            f"端点可达但认证失败（HTTP {resp.status_code}），请检查凭据",
            latency_ms,
        )
    if resp.status_code in (404, 405):
        return (
            False,
            f"端点可达但未提供 /models 查询接口（HTTP {resp.status_code}），"
            "该厂商无法用此方式自动校验凭据",
            latency_ms,
        )
    return (
        False,
        f"端点返回异常状态 HTTP {resp.status_code}（{latency_ms}ms）",
        latency_ms,
    )


async def _probe_qianfan_ak_sk(
    access_key: str, secret_key: str, timeout_seconds: int
) -> tuple[bool, str, int | None]:
    """百度千帆 AK·SK：OAuth access_token 免费探测（不消耗推理配额）。"""
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.get(
                _QIANFAN_TOKEN_URL,
                params={
                    "grant_type": "client_credentials",
                    "client_id": access_key,
                    "client_secret": secret_key,
                },
            )
    except httpx.HTTPError as exc:
        return False, f"千帆 OAuth 端点不可达：{exc}", None
    latency_ms = int((time.perf_counter() - started) * 1000)
    if resp.status_code == 200 and (resp.json().get("access_token")):
        return True, f"AK·SK 有效（OAuth access_token 获取成功，{latency_ms}ms）", latency_ms
    detail = ""
    try:
        detail = str(resp.json().get("error_description") or resp.json().get("error") or "")
    except Exception:  # noqa: BLE001 — 响应体非 JSON 时忽略
        pass
    return (
        False,
        f"千帆 AK·SK 校验失败（HTTP {resp.status_code}{f'：{detail}' if detail else ''}）",
        latency_ms,
    )


async def test_credential_connection(
    row, timeout_seconds: int = _DEFAULT_TIMEOUT
) -> tuple[bool, str, int | None]:
    """凭据行 → 真实探测结果 ``(ok, message, latency_ms)``。

    不抛异常：不可测/缺端点/网络失败一律折算为 ``ok=False`` + 人类可读
    message（与向量库连接测试的返回口径一致），路由层直接透传 200。
    """
    from foundation.infra.secrets import try_decrypt

    provider = (row.provider or "").strip().lower()
    support = describe_provider_test(provider)
    endpoint = (row.endpoint or "").strip()
    if not support.supported:
        return False, support.note, None
    if support.requires_endpoint and not endpoint:
        return (
            False,
            "该凭据未填写接入点地址（Endpoint），无法探测；"
            "请编辑凭据补充 Endpoint 后再试",
            None,
        )

    # 向量库厂商：真连接探针（SDK/协议级，同步阻塞 → 线程池执行）
    vs_type = _vector_type_for(provider)
    if vs_type is not None:
        try:
            return await _probe_vector_store(vs_type, row, timeout_seconds)
        except Exception as exc:  # noqa: BLE001
            logger.exception("[凭据探测] 向量库探测异常 provider=%s", provider)
            return False, f"连接测试异常：{exc}", None

    access_key = try_decrypt(row.access_key_cipher)
    secret_key = try_decrypt(row.secret_key_cipher)
    api_key = try_decrypt(row.api_key_cipher)
    username = try_decrypt(row.username_cipher)
    password = try_decrypt(row.password_cipher)

    # 特殊认证：百度千帆 AK·SK 走 OAuth（qianfan API Key 则走 /models）
    if provider == "qianfan" and access_key and secret_key and not api_key:
        return await _probe_qianfan_ak_sk(access_key, secret_key, timeout_seconds)

    # 模型厂商 / generic：凭据 Endpoint 优先，厂商默认端点兜底
    provider_dto = get_model_catalog_service().get_provider(provider) or {}
    base_url = endpoint or next(
        (url for url in provider_dto.get("default_urls", {}).values() if url), ""
    )
    if not base_url:
        return False, "厂商无可探测的默认端点，请在凭据中填写 Endpoint 后再试", None
    url = base_url.rstrip("/") + "/models"
    return await _probe_models_endpoint(
        url,
        api_key=api_key,
        username=username,
        password=password,
        access_key=access_key,
        secret_key=secret_key,
        timeout_seconds=timeout_seconds,
    )

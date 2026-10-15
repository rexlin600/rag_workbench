"""向量数据库连接探针：为「测试连接」提供各类型的真实可达性检查。

探针只验证网络可达与认证/服务状态，不触碰数据；PostgreSQL 会额外检查
pgvector 扩展（作为向量库使用的前置条件）。Milvus 复用已有 collection
策略的 check_connection（pymilvus 真连接）。
"""

from __future__ import annotations

import logging
import socket
from typing import Any
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

_TIMEOUT = 5


def _as_bool(value: Any) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _http_probe(
    url: str,
    auth: tuple[str, str] | None = None,
    verify: bool = True,
    headers: dict[str, str] | None = None,
) -> tuple[bool, str]:
    try:
        resp = requests.get(url, auth=auth, verify=verify, headers=headers, timeout=_TIMEOUT)
    except requests.exceptions.SSLError as e:
        return False, f"TLS 校验失败：{e}（自签名集群可开启 insecure_skip_verify）"
    except requests.exceptions.ConnectionError as e:
        return False, f"无法建立连接：{e}"
    except Exception as e:  # noqa: BLE001
        return False, f"请求失败：{e}"
    if resp.status_code in (200, 401, 403):
        if resp.status_code == 200:
            return True, f"服务可达（HTTP {resp.status_code}）"
        return False, f"服务可达但认证失败（HTTP {resp.status_code}），请检查用户名/密码"
    return False, f"服务返回异常状态 HTTP {resp.status_code}"


def _tcp_probe(host: str, port: int) -> tuple[bool, str]:
    try:
        with socket.create_connection((host, int(port)), timeout=_TIMEOUT):
            return True, f"端口可达（{host}:{port}）"
    except OSError as e:
        return False, f"端口不可达（{host}:{port}）：{e}"


def _split_host_port(addr: str, default_port: int) -> tuple[str, int]:
    parsed = urlparse(addr if "//" in addr else f"//{addr}")
    host = parsed.hostname or addr
    port = parsed.port or default_port
    return host, int(port)


def _app_database_url() -> str:
    """本服务连接的 PostgreSQL URL（内置默认库继承该配置）。"""
    from foundation.infra.config import DATABASE_URL  # 延迟导入避免环

    return DATABASE_URL


def _probe_postgresql(params: dict[str, Any]) -> tuple[bool, str]:
    import psycopg2

    host = (params.get("host") or "").strip()
    if not host:
        dsn = _app_database_url()
        # 统一替换驱动为 psycopg2 可用的形态
        dsn = dsn.replace("postgresql+asyncpg://", "postgresql://").replace("postgresql+psycopg2://", "postgresql://")
    else:
        dsn = (
            f"host={host} port={int(params.get('port') or 5432)} "
            f"dbname={params.get('database') or 'postgres'} "
            f"user={params.get('username') or 'postgres'} password={params.get('password') or ''}"
        )
    try:
        conn = psycopg2.connect(dsn, connect_timeout=_TIMEOUT)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
                cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
                if cur.fetchone() is None:
                    return False, "连接成功，但未安装 pgvector 扩展（需执行 CREATE EXTENSION vector）"
            target = host or "本服务 DATABASE_URL"
            return True, f"PostgreSQL 连接成功，pgvector 扩展就绪（{target}）"
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001
        return False, f"PostgreSQL 连接失败：{e}"


def _probe_milvus(params: dict[str, Any]) -> tuple[bool, str]:
    host = params.get("host") or "localhost"
    port = int(params.get("port") or 19530)
    secure = _as_bool(params.get("secure") or params.get("use_tls"))
    user = params.get("username") or params.get("user") or ""
    password = params.get("password") or ""
    uri = f"https://{host}:{port}" if secure else f"http://{host}:{port}"
    try:
        from pymilvus import connections

        alias = "rw_probe"
        connections.disconnect(alias)
        kwargs: dict[str, Any] = {"uri": uri}
        if params.get("db_name"):
            kwargs["db_name"] = params["db_name"]
        token = params.get("token")
        if token:
            kwargs["token"] = token
        elif user or password:
            kwargs["user"] = user
            kwargs["password"] = password
        connections.connect(alias=alias, **kwargs)
        from pymilvus import utility

        names = utility.list_collections(using=alias)
        connections.disconnect(alias)
        return True, f"Milvus 连接成功（{host}:{port}），当前 {len(names)} 个集合"
    except Exception as e:  # noqa: BLE001
        return False, f"Milvus 连接失败（{host}:{port}）：{e}"


def _probe_elasticsearch(params: dict[str, Any], is_opensearch: bool = False) -> tuple[bool, str]:
    addr = (params.get("addr") or "").rstrip("/")
    auth = None
    if params.get("username") or params.get("password"):
        auth = (params.get("username") or "", params.get("password") or "")
    verify = not _as_bool(params.get("insecure_skip_verify"))
    ok, msg = _http_probe(addr, auth=auth, verify=verify)
    if ok:
        name = "OpenSearch" if is_opensearch else "Elasticsearch"
        return True, f"{name} 连接成功：{msg}"
    return ok, msg


def _probe_qdrant(params: dict[str, Any]) -> tuple[bool, str]:
    host = params.get("host") or "localhost"
    port = int(params.get("port") or 6334)
    scheme = "https" if _as_bool(params.get("use_tls")) else "http"
    # 6334 是 gRPC 端口，REST 默认为 6333；其余端口按原值探测
    rest_port = 6333 if port == 6334 else port
    headers = {}
    if params.get("api_key"):
        headers["api-key"] = params["api_key"]
    try:
        resp = requests.get(f"{scheme}://{host}:{rest_port}/healthz", headers=headers, timeout=_TIMEOUT)
        if resp.status_code == 200:
            return True, f"Qdrant 连接成功（{host}:{rest_port} REST）"
        return False, f"Qdrant 返回 HTTP {resp.status_code}（{host}:{rest_port}）"
    except Exception:  # noqa: BLE001
        return _tcp_probe(host, port)


def _probe_weaviate(params: dict[str, Any]) -> tuple[bool, str]:
    host = str(params.get("host") or "localhost:8080")
    # host 允许带 scheme 前缀，剥离后统一用 scheme 字段拼接
    for prefix in ("http://", "https://"):
        if host.startswith(prefix):
            host = host[len(prefix):]
            break
    scheme = (params.get("scheme") or "http").lower()
    headers = {}
    if params.get("api_key"):
        headers["Authorization"] = f"Bearer {params['api_key']}"
    return _http_probe(
        f"{scheme}://{host}/v1/.well-known/ready", verify=True, headers=headers
    )


def _probe_tencent_vectordb(params: dict[str, Any]) -> tuple[bool, str]:
    addr = (params.get("addr") or "").rstrip("/")
    # 官方认证形态：Authorization: Bearer token=<username>:<api_key>
    # （HTTP Basic 在真实托管实例上不被接受）
    headers = {}
    if params.get("username") and params.get("api_key"):
        headers["Authorization"] = (
            f"Bearer token={params['username']}:{params['api_key']}"
        )
    ok, msg = _http_probe(addr, headers=headers)
    if ok:
        return True, f"Tencent VectorDB 服务可达：{msg}"
    return ok, msg


def _probe_doris(params: dict[str, Any]) -> tuple[bool, str]:
    host, port = _split_host_port(params.get("addr") or "localhost:9030", 9030)
    ok, msg = _tcp_probe(host, port)
    if not ok:
        return ok, msg
    http_port = int(params.get("http_port") or 8030)
    http_ok, http_msg = _tcp_probe(host, http_port)
    if http_ok:
        return True, f"Doris FE 可达（MySQL {port} / HTTP {http_port}）"
    return True, f"Doris FE MySQL 端口可达（{port}），HTTP 端口 {http_port} 不可达：{http_msg}"


def _probe_dashvector(params: dict[str, Any]) -> tuple[bool, str]:
    endpoint = (params.get("endpoint") or params.get("DASHVECTOR_ENDPOINT") or "").strip()
    api_key = (params.get("api_key") or params.get("DASHVECTOR_API_KEY") or "").strip()
    if not endpoint or not api_key:
        return False, "缺少 Endpoint 或 Api-Key"
    try:
        import dashvector

        # DashVector SDK：连接状态直接落在 Client 对象的 code/message 上
        client = dashvector.Client(api_key=api_key, endpoint=endpoint)
        code = getattr(client, "code", None)
        if code in (0, "0", "OK", 200):
            return True, f"DashVector 连接成功（{endpoint}）"
        message = getattr(client, "message", None) or "认证或服务异常"
        return False, f"DashVector 返回异常（code={code}）：{message}"
    except Exception as e:  # noqa: BLE001
        return False, f"DashVector 连接失败（{endpoint}）：{e}"


def test_vector_store_connection(vs_type: str, params: dict[str, Any]) -> tuple[bool, str]:
    """按类型分发探针。返回 (是否成功, 人类可读消息)。"""
    params = params or {}
    vs_type = (vs_type or "").strip().lower()
    probes = {
        "postgresql": _probe_postgresql,
        "milvus": _probe_milvus,
        "dashvector": _probe_dashvector,
        "elasticsearch": _probe_elasticsearch,
        "opensearch": lambda p: _probe_elasticsearch(p, is_opensearch=True),
        "qdrant": _probe_qdrant,
        "weaviate": _probe_weaviate,
        "tencent_vectordb": _probe_tencent_vectordb,
        "doris": _probe_doris,
    }
    probe = probes.get(vs_type)
    if probe is None:
        return False, f"不支持的向量数据库类型: {vs_type}"
    try:
        return probe(params)
    except Exception as e:
        logger.exception("向量库连接测试异常 type=%s", vs_type)
        return False, f"连接测试异常：{e}"

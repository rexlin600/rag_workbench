"""文件存储连接探针：为「测试连接」提供各类型的真实可达性检查。

探针只验证网络可达 / 认证状态 / 路径可写，不写入业务数据；
boto3 可用时 MinIO/S3 走真连接（ListBuckets），否则退化为 HTTP/TCP 探测。
"""

from __future__ import annotations

import logging
import os
import tempfile
from typing import Any
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

_TIMEOUT = 5


def _as_bool(value: Any) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _http_probe(url: str) -> tuple[bool, str]:
    try:
        resp = requests.get(url, timeout=_TIMEOUT)
    except requests.exceptions.ConnectionError as e:
        return False, f"无法建立连接：{e}"
    except Exception as e:  # noqa: BLE001
        return False, f"请求失败：{e}"
    # 401/403 说明服务可达但凭据待核（不携带签名的匿名请求被拒属预期）
    if resp.status_code < 400 or resp.status_code in (401, 403):
        if resp.status_code in (401, 403):
            return True, f"服务可达（HTTP {resp.status_code}，匿名请求被拒属预期，凭据运行时解析）"
        return True, f"服务可达（HTTP {resp.status_code}）"
    return False, f"服务返回异常状态 HTTP {resp.status_code}"


def _tcp_probe(host: str, port: int) -> tuple[bool, str]:
    import socket

    try:
        with socket.create_connection((host, int(port)), timeout=_TIMEOUT):
            return True, f"端口可达（{host}:{port}）"
    except OSError as e:
        return False, f"端口不可达（{host}:{port}）：{e}"


def _default_runtime_root() -> str:
    """服务运行数据根目录（与 runtime_paths_util 同源口径）。"""
    from foundation.utils.runtime_paths_util import RUNTIME_DATA_ROOT

    return str(RUNTIME_DATA_ROOT)


def _probe_local(params: dict[str, Any]) -> tuple[bool, str]:
    root = (params.get("root_path") or "").strip() or _default_runtime_root()
    try:
        os.makedirs(root, exist_ok=True)
        fd, probe_path = tempfile.mkstemp(prefix=".rw_probe_", dir=root)
        os.close(fd)
        os.remove(probe_path)
        return True, f"本地目录可读写（{root}）"
    except OSError as e:
        return False, f"本地目录不可写（{root}）：{e}"


def _probe_s3_like(params: dict[str, Any], display_name: str) -> tuple[bool, str]:
    """MinIO / S3：boto3 可用时真连接列桶，否则退化为 endpoint HTTP/TCP 探测。"""
    endpoint = (params.get("endpoint") or "").strip().rstrip("/")
    bucket = (params.get("bucket") or "").strip()
    access_key = params.get("access_key") or ""
    secret_key = params.get("secret_key") or ""
    secure = _as_bool(params.get("secure")) if params.get("secure") is not None else True

    if display_name == "MinIO" and endpoint and not endpoint.startswith(("http://", "https://")):
        endpoint = f"{'https' if secure else 'http'}://{endpoint}"

    try:
        import boto3  # noqa: F401

        kwargs: dict[str, Any] = {}
        if endpoint:
            kwargs["endpoint_url"] = endpoint
        if params.get("region"):
            kwargs["region_name"] = params["region"]
        if access_key or secret_key:
            kwargs["aws_access_key_id"] = access_key
            kwargs["aws_secret_access_key"] = secret_key
        client = boto3.client("s3", **kwargs)
        if bucket:
            client.head_bucket(Bucket=bucket)
            return True, f"{display_name} 连接成功，桶 {bucket} 可访问"
        client.list_buckets()
        return True, f"{display_name} 连接成功（未指定桶，已验证鉴权）"
    except ImportError:
        if not endpoint:
            return False, f"缺少 Endpoint，且 boto3 未安装无法使用默认端点探测"
        target = endpoint if "//" in endpoint else f"https://{endpoint}"
        ok, msg = _http_probe(target)
        if not ok:
            parsed = urlparse(target if "//" in target else f"https://{target}")
            host = parsed.hostname or target
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            ok, msg = _tcp_probe(host, port)
        prefix = f"{display_name} 探测（boto3 未安装，降级网络探测）：{msg}" if ok else msg
        return ok, prefix
    except Exception as e:  # noqa: BLE001
        return False, f"{display_name} 连接失败：{e}"


def test_file_storage_connection(
    storage_type: str, params: dict[str, Any]
) -> tuple[bool, str]:
    """按类型分发探针。返回 (是否成功, 人类可读消息)。"""
    params = params or {}
    storage_type = (storage_type or "").strip().lower()
    if storage_type == "local":
        try:
            return _probe_local(params)
        except Exception as e:  # noqa: BLE001
            logger.exception("本地存储探针异常")
            return False, f"连接测试异常：{e}"
    if storage_type in ("minio", "s3"):
        display = "MinIO" if storage_type == "minio" else "Amazon S3"
        try:
            return _probe_s3_like(params, display)
        except Exception as e:  # noqa: BLE001
            logger.exception("对象存储探针异常 type=%s", storage_type)
            return False, f"连接测试异常：{e}"
    if storage_type == "oss":
        endpoint = (params.get("endpoint") or "").strip()
        if not endpoint:
            return False, "缺少 Endpoint"
        return _http_probe(endpoint.rstrip("/"))
    if storage_type == "cos":
        region = (params.get("region") or "").strip()
        bucket = (params.get("bucket") or "").strip()
        if not region or not bucket:
            return False, "缺少 Region 或 Bucket"
        return _http_probe(f"https://{bucket}.cos.{region}.myqcloud.com")
    if storage_type == "kodo":
        endpoint = (params.get("endpoint") or "https://upload.qiniup.com").strip()
        return _http_probe(endpoint.rstrip("/"))
    return False, f"不支持的文件存储类型: {storage_type}"

"""解析引擎连接探针：内置引擎报能力口径，远程引擎做服务可达性检查。"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

_TIMEOUT = 5


def _probe_builtin(params: dict[str, Any]) -> tuple[bool, str]:
    from foundation.domains.ai_config.parsing_engine_registry.catalog import (
        builtin_loader_catalog,
    )

    try:
        catalog = builtin_loader_catalog()
    except Exception as e:  # noqa: BLE001
        return False, f"内置 loader 注册表不可用：{e}"
    if not catalog:
        return False, "内置 loader 注册表为空（engine 未正确装配）"
    extensions = sorted({ext for item in catalog for ext in item["extensions"]})
    return True, f"内置引擎可用：{len(catalog)} 种解析方式，支持格式 {', '.join(extensions)}"


def _probe_remote(engine_type: str, params: dict[str, Any]) -> tuple[bool, str]:
    base_url = (params.get("base_url") or "").strip().rstrip("/")
    if not base_url:
        return False, "缺少服务地址（base_url）"
    if not base_url.startswith(("http://", "https://")):
        base_url = f"http://{base_url}"
    headers: dict[str, str] = {}
    if params.get("api_key"):
        headers["Authorization"] = f"Bearer {params['api_key']}"
    try:
        resp = requests.get(base_url, headers=headers, timeout=_TIMEOUT)
    except requests.exceptions.ConnectionError as e:
        return False, f"无法连接解析服务（{base_url}）：{e}"
    except Exception as e:  # noqa: BLE001
        return False, f"请求失败：{e}"
    if resp.status_code < 500:
        if resp.status_code in (401, 403):
            return True, f"服务可达（HTTP {resp.status_code}），鉴权参数将在运行时经凭据库解析"
        return True, f"解析服务可达（HTTP {resp.status_code}）"
    return False, f"解析服务异常（HTTP {resp.status_code}）"


def test_parsing_engine_connection(
    engine_type: str, params: dict[str, Any]
) -> tuple[bool, str]:
    """按引擎类型分发探针。返回 (是否成功, 人类可读消息)。"""
    params = params or {}
    engine_type = (engine_type or "").strip().lower()
    try:
        if engine_type == "builtin":
            return _probe_builtin(params)
        if engine_type in ("mineru", "paddleocr_vl", "opendataloader", "cloud_http"):
            return _probe_remote(engine_type, params)
        return False, f"不支持的解析引擎类型: {engine_type}"
    except Exception as e:  # noqa: BLE001
        logger.exception("解析引擎连接测试异常 type=%s", engine_type)
        return False, f"连接测试异常：{e}"

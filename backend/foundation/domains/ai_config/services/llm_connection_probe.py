"""LLM 配置连通性探针：为「测试连接」提供真实可达性检查（方案 B §7.2）。

探针只验证端点可达与鉴权，不产生对话补全调用（不消耗 tokens）：

1. 按 OpenAI 兼容口径请求 ``GET {base_url}/models``；
2. HTTP 200 视为「可达且鉴权通过」，401/403 视为「可达但认证失败」；
3. API Key 解析优先级与运行时一致：``api_key_cipher``（AES-256-GCM 密文）
   → ``api_key_env`` 环境变量 → provider 默认环境变量映射
   （见 ``foundation.engine.providers.vendors``）。

与 ``vector_store_registry/probes.py`` 的定位相同：只做探测，不做任何业务调用。
"""

from __future__ import annotations

import logging
import os

import requests

from foundation.infra.secrets import try_decrypt

logger = logging.getLogger(__name__)

_TIMEOUT = 5


def resolve_llm_api_key(config) -> tuple[str | None, str]:
    """解析 LLM 配置的 API Key。

    返回 ``(api_key, 来源说明)``；未解析到时 api_key 为 None，
    来源说明用于给前端可操作的提示。
    """
    cipher = getattr(config, "api_key_cipher", None)
    if cipher:
        plaintext = try_decrypt(cipher)
        if plaintext:
            return plaintext, "api_key_cipher 密文"

    env_var = (getattr(config, "api_key_env", None) or "").strip()
    if not env_var:
        from foundation.engine.providers.vendors import (
            api_key_env as _default_env_var,
        )

        env_var = _default_env_var(getattr(config, "provider", "") or "") or ""
    if not env_var:
        return None, "未配置 api_key_cipher/api_key_env，且 provider 无默认环境变量映射"

    value = (os.getenv(env_var) or "").strip()
    if not value:
        return None, f"环境变量 {env_var} 未设置或为空"
    return value, f"环境变量 {env_var}"


def test_llm_config_connection(config) -> tuple[bool, str]:
    """按配置做真实探测。返回 (是否成功, 人类可读消息)。"""
    base_url = (getattr(config, "base_url", None) or "").strip().rstrip("/")
    if not base_url:
        return False, "缺少 base_url：无法确定探测端点，请先在配置中填写 API 地址"

    api_key, key_source = resolve_llm_api_key(config)
    if not api_key:
        return False, f"未解析到 API Key（{key_source}）"

    url = f"{base_url}/models"
    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        resp = requests.get(url, headers=headers, timeout=_TIMEOUT)
    except requests.exceptions.SSLError as e:
        return False, f"TLS 校验失败：{e}"
    except requests.exceptions.ConnectionError as e:
        return False, f"无法建立连接：{e}"
    except Exception as e:  # noqa: BLE001
        return False, f"请求失败：{e}"

    if resp.status_code == 200:
        return True, f"服务可达且鉴权通过（HTTP 200，凭据来源：{key_source}）"
    if resp.status_code in (401, 403):
        return False, (
            f"服务可达但认证失败（HTTP {resp.status_code}），请检查 API Key"
            f"（凭据来源：{key_source}）"
        )
    return False, f"服务返回异常状态 HTTP {resp.status_code}（{url}）"

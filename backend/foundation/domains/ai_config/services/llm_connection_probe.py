"""LLM 配置连通性探针：为「测试连接」提供真实可达性检查（方案 B §7.2）。

探针只验证端点可达与鉴权，不产生对话补全调用（不消耗 tokens）：

1. 按 OpenAI 兼容口径请求 ``GET {base_url}/models``；
2. HTTP 200 视为「可达且鉴权通过」，401/403 视为「可达但认证失败」；
3. API Key 解析与运行时完全同链：**只认配置行 ``credential_id`` 显式绑定
   的凭据库凭据（``ai_credentials``；R4 收紧，无厂商兜底）**。配置行
   ``api_key_cipher`` 与环境变量（.env / api_key_env / provider 默认映射）
   均不是密钥来源，与 ``foundation.engine.provider.credentials`` 口径一致；
4. ``credential_id`` 显式入参（测试指定凭据场景）以该凭据为唯一密钥源，
   仅本次测试生效，不改变配置绑定。

与 ``vector_store_registry/probes.py`` 的定位相同：只做探测，不做任何业务调用。
"""

from __future__ import annotations

import logging

import requests

logger = logging.getLogger(__name__)

_TIMEOUT = 5


def resolve_llm_api_key(config) -> tuple[str | None, str]:
    """解析 LLM 配置的 API Key（凭据唯一依据，与运行时同链）。

    返回 ``(api_key, 来源说明)``；未解析到时 api_key 为 None，
    来源说明用于给前端可操作的提示。
    """
    from foundation.engine.provider.credentials import (
        resolve_runtime_api_key_with_source,
    )

    return resolve_runtime_api_key_with_source(config)


def test_llm_config_connection(config, credential_id: int | None = None) -> tuple[bool, str]:
    """按配置做真实探测。返回 (是否成功, 人类可读消息)。

    ``credential_id`` 显式指定时以该凭据为唯一密钥源（测试指定凭据场景）；
    缺省使用配置绑定的凭据（只认 credential_id，无厂商兜底）。
    """
    base_url = (getattr(config, "base_url", None) or "").strip().rstrip("/")
    if not base_url:
        return False, "缺少 base_url：无法确定探测端点，请先在配置中填写 API 地址"

    if credential_id is not None:
        from foundation.engine.provider.credentials import (
            resolve_runtime_api_key_with_source,
        )

        api_key, key_source = resolve_runtime_api_key_with_source(
            {"credential_id": credential_id}
        )
        if not api_key:
            return False, (
                f"指定凭据未解析到可用密钥（credential_id={credential_id}）："
                "请确认凭据存在、启用且可解密"
            )
    else:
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
            f"服务可达但认证失败（HTTP {resp.status_code}），请检查凭据"
            f"（凭据来源：{key_source}）"
        )
    return False, f"服务返回异常状态 HTTP {resp.status_code}（{url}）"

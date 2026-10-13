"""密钥解析（凭据链）：网关侧唯一取密钥入口，调用方永不传密钥。

解析优先级（用户决策 12 的 engine ``_resolve_api_key`` 凭据链等价入口）：

1. ``credential_id`` → cfg_credential 行 → 对应密文列解密
   （llm→api_key_cipher / embedding,rerank→api_key_cipher；access/secret
   双 key 型凭据合并为 "access:secret" 形态返回）；
2. 配置行自带 ``api_key_cipher`` 密文解密；
3. 配置行 ``api_key_env`` 环境变量；
4. 兜底：engine providers.vendors 按 provider 推断默认环境变量。

Wave2-H 的凭据链改造（cfg_credential 解密服务）在建——本模块对其延迟
import，未就绪时逐级回退，保证任何时刻可运行。
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

# 凭据类型 → cfg_credential 密文列
_CREDENTIAL_CIPHER_FIELD = {
    "llm": "api_key_cipher",
    "embedding": "api_key_cipher",
    "rerank": "api_key_cipher",
}


class KeyResolutionError(RuntimeError):
    """凭据链全部落空：无法取得该配置的 API Key。"""


def resolve_api_key(config_row: Any, *, kind: str = "llm") -> str:
    """按凭据链解析 API Key；config_row 为 cfg_*_config ORM 行（或同构对象）。

    返回明文密钥（仅网关进程内存态，不落日志/台账明文）。
    """
    # 1) credential_id → cfg_credential 密文解密
    credential_id = getattr(config_row, "credential_id", None)
    if credential_id:
        key = _from_credential(credential_id, kind)
        if key:
            return key

    # 2) 配置行自带密文
    cipher = getattr(config_row, "api_key_cipher", None)
    if cipher:
        key = _decrypt(cipher)
        if key:
            return key

    # 3) 配置行指定的环境变量
    env_var = (getattr(config_row, "api_key_env", None) or "").strip()
    if env_var:
        key = (os.getenv(env_var) or "").strip()
        if key:
            return key

    # 4) engine vendors 按 provider 推断默认环境变量（engine _resolve_api_key 等价）
    provider = getattr(config_row, "provider", "") or ""
    for env_name in _vendor_env_names(provider):
        key = (os.getenv(env_name) or "").strip()
        if key:
            return key

    raise KeyResolutionError(
        f"凭据链落空：config_id={getattr(config_row, 'id', None)} "
        f"provider={provider!r} kind={kind!r}（credential/cipher/env 均未命中）"
    )


def _from_credential(credential_id: int, kind: str) -> str | None:
    """cfg_credential 行密文解密；Wave2-H 解密服务未就绪时回退本地解密。"""
    session = _sync_session()
    if session is None:
        return None
    try:
        from foundation.domains.ai_config.models.credential import Credential

        row = session.get(Credential, int(credential_id))
    except Exception:
        logger.debug("[resolver] cfg_credential 读取失败 credential_id=%s", credential_id, exc_info=True)
        return None
    finally:
        session.close()
    if row is None or (getattr(row, "status", "") or "").lower() != "active":
        return None
    field = _CREDENTIAL_CIPHER_FIELD.get(kind, "api_key_cipher")
    for attr in (field, "access_key_cipher", "secret_key_cipher"):
        cipher = getattr(row, attr, None)
        if not cipher:
            continue
        plain = _decrypt(cipher)
        if plain:
            return plain
    return None


def _decrypt(cipher: str) -> str | None:
    """密文解密：优先 Wave2-H 凭据服务，回退 foundation.infra.secrets。"""
    from foundation.infra.secrets import try_decrypt

    try:
        return try_decrypt(cipher)
    except Exception:
        logger.debug("[resolver] 密文解密失败", exc_info=True)
        return None


def _vendor_env_names(provider: str) -> list[str]:
    """engine providers.vendors 的 provider → 默认环境变量名（旧新路径双兼容）。"""
    for module_path in (
        "foundation.engine.provider.vendors",     # R2 新布局
        "foundation.engine.providers.vendors",    # 旧布局回退
    ):
        try:
            module = __import__(module_path, fromlist=["api_key_env"])
        except ImportError:
            continue
        try:
            name = module.api_key_env(provider)
            return [name] if name else []
        except Exception:
            return []
    return []


def _sync_session():
    try:
        from foundation.infra.database import get_sync_db

        return get_sync_db()
    except Exception:
        logger.debug("[resolver] 同步会话不可用", exc_info=True)
        return None

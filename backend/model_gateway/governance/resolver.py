"""密钥解析（凭据链）：网关侧唯一取密钥入口，调用方永不传密钥。

解析优先级（与 engine 主链口径一致，凭据库唯一合法密钥源）：

1. ``credential_id`` → ai_credentials 行 → 对应密文列解密
   （llm→api_key_cipher / embedding,rerank→api_key_cipher；access/secret
   双 key 型凭据合并为 "access:secret" 形态返回）；
2. 配置行自带 ``api_key_cipher`` 密文解密。

环境变量不是密钥来源（与 engine ``_resolve_api_key`` 同口径）；存量
api_key_env 迁移用 backend/scripts/import_env_secrets.py（读真实进程
环境变量，幂等回填凭据库）。
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# 凭据类型 → ai_credentials 密文列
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
    # 1) credential_id → ai_credentials 密文解密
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

    raise KeyResolutionError(
        f"凭据链落空：config_id={getattr(config_row, 'id', None)} "
        f"provider={getattr(config_row, 'provider', '')!r} kind={kind!r}"
        f"（credential/cipher 均未命中；请到「凭据库」创建凭据并绑定，"
        f"存量 api_key_env 用 scripts/import_env_secrets.py 迁移）"
    )


def _from_credential(credential_id: int, kind: str) -> str | None:
    """ai_credentials 行密文解密；Wave2-H 解密服务未就绪时回退本地解密。"""
    session = _sync_session()
    if session is None:
        return None
    try:
        from foundation.domains.ai_config.models.credential import Credential

        row = session.get(Credential, int(credential_id))
    except Exception:
        logger.debug("[resolver] ai_credentials 读取失败 credential_id=%s", credential_id, exc_info=True)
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


def _sync_session():
    try:
        from foundation.infra.database import get_sync_db

        return get_sync_db()
    except Exception:
        logger.debug("[resolver] 同步会话不可用", exc_info=True)
        return None

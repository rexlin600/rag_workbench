"""运行时 API Key 解析（凭据优先链，R2 用户决策 #12）。

engine 层统一的密钥解析入口：LLM / Embedding / Rerank / WebSearch /
VectorDatabase 的运行时构建处全部经 ``resolve_runtime_api_key`` 收口，
不再各自直接 ``os.getenv``。

解析优先级（命中即返回，全部为空返回 ``None``——抛错口径由调用方决定）：
  a) ``credential_id`` 非空 → 查 ``cfg_credential`` 行（同步 Session，
     经注入的 session 工厂或 ``foundation.infra.database.get_sync_db``；
     刻意不 import foundation.domains 的 ORM，用 SQLAlchemy ``text`` 轻量
     只读 SQL）→ ``decrypt_secret`` 解密 ``api_key_cipher``（ak_sk 类型则
     ``access_key + ":" + secret_key`` 拼接）→ 命中即返回
  b) 配置行自带 ``api_key_cipher`` → ``try_decrypt`` 解密；解密失败
     （格式损坏 / MASTER_KEY 不匹配）静默降级到下一级，仅留 debug 日志
  c) ``api_key_env`` 显式指定的环境变量名 → ``os.getenv``
  d) provider 默认环境变量映射（``engine.provider.vendors.api_key_env``）
     → ``os.getenv``
  e) 全空 → ``None``

安全约定：
- **不做任何缓存**（密钥安全优先，单行主键查询足够轻量）；凭据轮换后
  下一次解析即拿到新值。
- 解析失败链路全部静默降级（try/except + debug 日志），绝不抛库异常
  打断模型构建——最终缺钥时报错口径仍归调用方。
- 配置对象兼容属性式（``getattr``）与映射式（``dict.get``）两种读取。
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

__all__ = ["resolve_runtime_api_key"]


def _get(config_like: Any, key: str) -> Any:
    """duck-type 字段读取：属性式优先，映射式兜底；缺失返回 None。"""
    if config_like is None:
        return None
    if isinstance(config_like, dict):
        return config_like.get(key)
    value = getattr(config_like, key, None)
    if value is None and hasattr(config_like, "get"):
        try:
            value = config_like.get(key)
        except Exception:  # noqa: BLE001
            return None
    return value


def _lookup_credential_plaintext(
    credential_id: int, session_factory: Any
) -> str | None:
    """按 id 读 cfg_credential 行并解密出明文；任何失败返回 None。"""
    from sqlalchemy import text

    from foundation.infra.secrets import decrypt_secret, try_decrypt

    stmt = text(
        """
        SELECT credential_type, api_key_cipher, access_key_cipher, secret_key_cipher
        FROM cfg_credential
        WHERE id = :credential_id AND deleted_flag = false AND status = 'active'
        """
    )
    try:
        if session_factory is not None:
            session = session_factory()
            try:
                row = session.execute(stmt, {"credential_id": int(credential_id)}).mappings().first()
            finally:
                close = getattr(session, "close", None)
                if callable(close):
                    close()
        else:
            from foundation.infra.database import get_sync_db

            session = get_sync_db()
            try:
                row = session.execute(stmt, {"credential_id": int(credential_id)}).mappings().first()
            finally:
                session.close()
    except Exception as e:  # noqa: BLE001 — 查库失败静默降级，不打断模型构建
        logger.debug("[credentials] 查询 cfg_credential 失败 id=%s: %s", credential_id, e)
        return None

    if row is None:
        logger.debug("[credentials] 凭据不存在或已归档/删除: id=%s", credential_id)
        return None

    try:
        if (row.get("credential_type") or "") == "ak_sk":
            access_key = try_decrypt(row.get("access_key_cipher"))
            secret_key = try_decrypt(row.get("secret_key_cipher"))
            if access_key and secret_key:
                return f"{access_key}:{secret_key}"
            logger.debug("[credentials] ak_sk 凭据解密不完整: id=%s", credential_id)
            return None
        plaintext = decrypt_secret(row.get("api_key_cipher"))
        if plaintext:
            return plaintext
    except Exception as e:  # noqa: BLE001 — 密文解不开走下级
        logger.debug("[credentials] 凭据解密失败 id=%s: %s", credential_id, e)
    return None


def resolve_runtime_api_key(
    config_like: Any, session_factory: Any = None
) -> str | None:
    """按「凭据优先链」解析运行时 API Key。

    Args:
        config_like: 配置对象（LLMConfig / SimpleNamespace / dict 均可），
            依次读取 ``credential_id``、``api_key_cipher``、``api_key_env``、
            ``provider`` 字段（属性式或映射式）。
        session_factory: 可选同步 Session 工厂（测试注入假工厂）；缺省用
            ``foundation.infra.database.get_sync_db``。

    Returns:
        解析出的明文 Key；全链路未命中返回 ``None``（报错口径归调用方）。
    """
    # a) credential_id → cfg_credential 解密
    credential_id = _get(config_like, "credential_id")
    if credential_id not in (None, "", 0):
        plaintext = _lookup_credential_plaintext(int(credential_id), session_factory)
        if plaintext:
            logger.debug(
                "[credentials] 命中 cfg_credential: id=%s", credential_id
            )
            return plaintext

    # b) 配置行自带 api_key_cipher
    cipher = _get(config_like, "api_key_cipher")
    if cipher:
        from foundation.infra.secrets import try_decrypt

        plaintext = try_decrypt(cipher)
        if plaintext:
            logger.debug("[credentials] 命中配置行 api_key_cipher")
            return plaintext
        logger.debug("[credentials] 配置行 api_key_cipher 解密失败，降级下一级")

    # c) api_key_env 显式环境变量名
    env_var = (_get(config_like, "api_key_env") or "").strip()
    if isinstance(env_var, str) and env_var:
        api_key = (os.getenv(env_var) or "").strip()
        if api_key:
            logger.debug("[credentials] 命中显式环境变量 %s", env_var)
            return api_key

    # d) provider 默认环境变量映射
    provider = _get(config_like, "provider") or ""
    if isinstance(provider, str) and provider:
        from foundation.engine.provider.vendors import api_key_env as _default_env

        env_var = _default_env(provider)
        if env_var:
            api_key = (os.getenv(env_var) or "").strip()
            if api_key:
                logger.debug(
                    "[credentials] 命中 provider 默认环境变量 %s (provider=%s)",
                    env_var, provider,
                )
                return api_key

    return None

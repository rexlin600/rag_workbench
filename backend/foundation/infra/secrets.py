"""密钥加密（方案 B M2d：AES-256-GCM，MASTER_KEY 单点注入，不入库不入日志）。

- 密文格式 ``v1:<base64(nonce)>:<base64(ciphertext)>``，为将来密钥轮换保留版本位
- MASTER_KEY 来源：环境变量 ``MASTER_KEY``；缺失时派生自本地开发回退密钥并告警
  （生产部署必须显式注入；回退密钥仅保证单机开发可用）
- 掩码规则：sk-***尾3位 / AK***·SK***；永不回显明文
"""

from __future__ import annotations

import base64
import logging
import os
import warnings

from foundation.infra.settings.gateway import MASTER_KEY_ENV as _MASTER_KEY_ENV

logger = logging.getLogger(__name__)
# 单机开发回退密钥（与 .env 未配置时的行为一致；生产必须显式配置）
# 与 .env.example 的 MASTER_KEY 固定默认值一致（同一明文密钥语义，保证
# 未配置 .env 时既有密文仍可解；生产替换 .env 中的值即可）
_DEV_FALLBACK_SECRET = b"rag-workbench-default-master-key-DO-NOT-USE-IN-PRODUCTION"

_active_key: bytes | None = None


def master_key() -> bytes:
    """取 32 字节 MASTER_KEY；环境变量优先，缺失回退开发密钥（告警一次）。"""
    global _active_key
    if _active_key is not None:
        return _active_key
    raw = os.environ.get(_MASTER_KEY_ENV, "").strip()
    if not raw:
        warnings.warn(
            "MASTER_KEY 未配置，使用开发回退密钥；生产部署必须显式注入", stacklevel=2
        )
        logger.warning("[secrets] MASTER_KEY 未配置，使用开发回退密钥")
        raw_bytes = _DEV_FALLBACK_SECRET
    else:
        raw_bytes = raw.encode("utf-8")
    # 归一化到 32 字节（SHA-256），避免用户传入任意长度密钥
    import hashlib

    _active_key = hashlib.sha256(raw_bytes).digest()
    return _active_key


def reset_master_key_cache() -> None:
    """测试用：清理缓存以便切换 MASTER_KEY。"""
    global _active_key
    _active_key = None


def encrypt_secret(plaintext: str) -> str:
    """AES-256-GCM 加密，返回 v1:nonce:ciphertext。"""
    if not plaintext:
        raise ValueError("加密内容不能为空")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    aes = AESGCM(master_key())
    nonce = os.urandom(12)
    ct = aes.encrypt(nonce, plaintext.encode("utf-8"), associated_data=b"rag-workbench")
    return "v1:{}:{}".format(
        base64.b64encode(nonce).decode("ascii"),
        base64.b64encode(ct).decode("ascii"),
    )


def decrypt_secret(cipher: str | None) -> str | None:
    """解密 v1:nonce:ciphertext；空值返回 None；格式损坏抛 ValueError。"""
    if not cipher:
        return None
    parts = cipher.split(":")
    if len(parts) != 3 or parts[0] != "v1":
        raise ValueError("密文格式不受支持（期望 v1:nonce:ciphertext）")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    aes = AESGCM(master_key())
    nonce = base64.b64decode(parts[1])
    ct = base64.b64decode(parts[2])
    return aes.decrypt(nonce, ct, associated_data=b"rag-workbench").decode("utf-8")


def try_decrypt(cipher: str | None) -> str | None:
    """解密失败（含 None/损坏）时返回 None 而非抛错——调用方决定回退策略。"""
    try:
        return decrypt_secret(cipher)
    except Exception:  # noqa: BLE001
        return None


def mask_secret(plaintext_or_cipher: str | None, *, keep: int = 3) -> str | None:
    """掩码显示：sk-***abc（保留尾 keep 位）；空值返回 None。"""
    text = try_decrypt(plaintext_or_cipher) or plaintext_or_cipher
    if not text:
        return None
    if len(text) <= keep:
        return "***"
    return f"{text[: min(3, max(1, len(text) - keep))]}***{text[-keep:]}"

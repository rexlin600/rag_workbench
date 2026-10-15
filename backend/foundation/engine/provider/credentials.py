"""运行时 API Key 解析（凭据库唯一合法源；credential_id 显式绑定，无厂商兜底）。

engine 层统一的密钥解析入口：LLM / Embedding / Rerank / WebSearch /
VectorDatabase 的运行时构建处全部经 ``resolve_runtime_api_key`` 收口，
**只从凭据库（``ai_credentials``）取钥，且只认配置行的 ``credential_id``
显式绑定**——配置行自带密文列与环境变量（.env / api_key_env /
<PROVIDER>_API_KEY）从来不是密钥来源，厂商自动匹配兜底已随 R4 收紧移除
（存量行由启动迁移按厂商回填 credential_id，回填不出的行在保存时被
强制绑定校验拦截，见 ``credential_binding.validate_credential_binding``）。

解析规则（唯一一条）：
  配置对象带 ``credential_id`` → 按主键直取该凭据行（未删除、active）
  → 解密（ak_sk 类型拼接 ``access_key + ":" + secret_key``）→ 命中返回
  明文；未绑定 / 凭据不存在或已归档 / 解密失败 → ``None``（报错口径由
  调用方决定，提示一律指向「绑定凭据」）。

``provider_lookup_candidates`` 厂商别名组**仅用于绑定兼容性校验**
（``credential_binding``：配置行 provider 与凭据 provider 的别名组等价
判断），不参与运行时取钥。

安全约定：
- **不做任何密钥缓存**（密钥安全优先，单列索引查询足够轻量）；凭据轮换后
  下一次解析即拿到新值。已构建的适配器实例内嵌旧钥，由
  ``invalidate_key_caches`` 在凭据变更（创建/更新/轮换/删除）后统一清空。
- 解析失败链路全部静默降级（try/except + debug 日志），绝不抛库异常
  打断模型构建——最终缺钥时报错口径仍归调用方。
- 配置对象兼容属性式（``getattr``）与映射式（``dict.get``）两种读取。
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "resolve_runtime_api_key",
    "resolve_runtime_api_key_with_source",
    "resolve_runtime_credential",
    "invalidate_key_caches",
]

# 全链路未命中时的来源说明（探针消息与运行时报错共用口径）
_MISS_SOURCE = "配置未绑定凭据（credential_id 为空或凭据不可用）：请在配置中绑定凭据库凭据（凭据库是唯一合法密钥源）"

# 同一厂商的常见拼写差异（大小写不敏感）；**仅用于绑定兼容性校验**
# （credential_binding：配置行 provider ≡ 凭据 provider 的等价判断），
# 不参与运行时取钥（取钥只认 credential_id）。
# aliyun = 阿里云百炼 DashScope 的目录规范值，与历史行值 Alibaba 同组
# （bailian/iqs = 百炼搜索的渠道别名）；z.ai = 智谱海外品牌，与 zhipu/zhipuai 同组；
# PostgreSQL = 向量库配置行的工厂风格值，注册表规范 slug 为 pgvector。
_PROVIDER_ALIAS_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"qwen", "dashscope", "alibaba", "aliyun", "bailian", "iqs"}),
    frozenset({"zhipu", "zhipuai", "z.ai"}),
    frozenset({"volcano", "volcengine"}),
    frozenset({"postgresql", "pgvector"}),
)


def provider_lookup_candidates(provider: str | None) -> list[str]:
    """厂商精确值 + 同组别名的查找候选序列（去重、保序）。"""
    key = (provider or "").strip().lower()
    if not key:
        return []
    candidates = [key]
    for group in _PROVIDER_ALIAS_GROUPS:
        if key in group:
            candidates.extend(sorted(group - {key}))
            break
    return candidates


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


_CREDENTIAL_ROW_SQL = """
SELECT id, credential_type, api_key_cipher, access_key_cipher, secret_key_cipher,
       username_cipher, password_cipher, endpoint
FROM ai_credentials
WHERE deleted_flag = false AND status = 'active'
"""


def _fetch_credential_row(where: str, params: dict, session_factory: Any):
    """按条件读一行 ai_credentials（轻量只读 SQL，刻意不 import 域 ORM）。

    查询失败静默返回 None（不打断模型构建，debug 日志留痕）。
    """
    from sqlalchemy import text

    sql = text(f"{_CREDENTIAL_ROW_SQL} AND {where}")  # noqa: S608 — where 为内部常量
    try:
        if session_factory is not None:
            session = session_factory()
            try:
                return session.execute(sql, params).mappings().first()
            finally:
                close = getattr(session, "close", None)
                if callable(close):
                    close()
        from foundation.infra.database import get_sync_db

        session = get_sync_db()
        try:
            return session.execute(sql, params).mappings().first()
        finally:
            session.close()
    except Exception as e:  # noqa: BLE001 — 查库失败静默降级，不打断模型构建
        logger.debug("[credentials] 查询 ai_credentials 失败 %s %s: %s", where, params, e)
        return None


def _lookup_credential_by_id(credential_id: Any, session_factory: Any):
    """按主键直取绑定凭据（显式绑定的唯一运行时路径；未删除、active）。"""
    try:
        cid = int(credential_id)
    except (TypeError, ValueError):
        return None
    return _fetch_credential_row("id = :cid", {"cid": cid}, session_factory)


def _row_plaintext(row) -> str | None:
    """凭据行 → api_key 语义明文（ak_sk 拼接 access:secret）。"""
    from foundation.infra.secrets import decrypt_secret, try_decrypt

    try:
        if (row.get("credential_type") or "") == "ak_sk":
            access_key = try_decrypt(row.get("access_key_cipher"))
            secret_key = try_decrypt(row.get("secret_key_cipher"))
            if access_key and secret_key:
                return f"{access_key}:{secret_key}"
            logger.debug("[credentials] ak_sk 凭据解密不完整")
            return None
        return decrypt_secret(row.get("api_key_cipher")) or None
    except Exception:  # noqa: BLE001 — 密文解不开按未命中处理
        logger.debug("[credentials] 凭据解密失败: id=%s", row.get("id"))
        return None


def _row_full_view(row) -> dict[str, str | None]:
    """凭据行 → 完整解密视图（云服务中间件等非 LLM 消费方使用）。"""
    from foundation.infra.secrets import try_decrypt

    return {
        "credential_type": row.get("credential_type"),
        "api_key": try_decrypt(row.get("api_key_cipher")),
        "access_key": try_decrypt(row.get("access_key_cipher")),
        "secret_key": try_decrypt(row.get("secret_key_cipher")),
        "username": try_decrypt(row.get("username_cipher")),
        "password": try_decrypt(row.get("password_cipher")),
        "endpoint": row.get("endpoint"),
    }


def resolve_runtime_api_key_with_source(
    config_like: Any, session_factory: Any = None
) -> tuple[str | None, str]:
    """按「credential_id 显式绑定」解析运行时 API Key（无厂商兜底）。

    Args:
        config_like: 配置对象（LLMConfig / SimpleNamespace / dict 均可），
            读取 ``credential_id``（属性式或映射式）。
        session_factory: 可选同步 Session 工厂（测试注入假工厂）；缺省用
            ``foundation.infra.database.get_sync_db``。

    Returns:
        ``(明文 Key 或 None, 来源说明)``；未命中时来源说明给出可操作提示。
    """
    credential_id = _get(config_like, "credential_id")
    if credential_id:
        row = _lookup_credential_by_id(credential_id, session_factory)
        if row is not None:
            plaintext = _row_plaintext(row)
            if plaintext:
                return plaintext, f"credential_id={credential_id} 显式绑定"
        logger.debug(
            "[credentials] 绑定凭据未解析到明文（不存在/已归档/解密失败）: credential_id=%s",
            credential_id,
        )
        return None, _MISS_SOURCE
    logger.debug("[credentials] 配置未绑定凭据（credential_id 为空），解析失败")
    return None, _MISS_SOURCE


def resolve_runtime_api_key(
    config_like: Any, session_factory: Any = None
) -> str | None:
    """按「credential_id 显式绑定」解析运行时 API Key。

    Returns:
        解析出的明文 Key；未命中返回 ``None``（报错口径归调用方）。
    """
    plaintext, _ = resolve_runtime_api_key_with_source(config_like, session_factory)
    return plaintext


def resolve_runtime_credential(
    provider_or_config: Any, session_factory: Any = None
) -> dict[str, str | None] | None:
    """按 ``credential_id`` 显式绑定取凭据完整解密视图（无厂商兜底）。

    Args:
        provider_or_config: 含 ``credential_id`` 的配置对象（属性式 / 映射式
            均可）。兼容厂商字符串入参但不会命中（仅保留签名兼容）。

    Returns:
        ``{"credential_type", "api_key", "access_key", "secret_key",
        "username", "password", "endpoint"}``（各字段可能为 None；endpoint
        为连接地址明文，非密钥）；未命中返回 ``None``。
    """
    credential_id = (
        None
        if isinstance(provider_or_config, str) or provider_or_config is None
        else _get(provider_or_config, "credential_id")
    )
    if credential_id:
        row = _lookup_credential_by_id(credential_id, session_factory)
        if row is not None:
            return _row_full_view(row)
        logger.debug("[credentials] 绑定凭据未命中: credential_id=%s", credential_id)
    return None


def invalidate_key_caches() -> None:
    """清空内嵌已解析密钥的适配器缓存（凭据创建/更新/轮换/删除后调用）。

    适配器实例（ChatModel / Embedding / Rerank / WebSearch / 向量库策略）在
    构建时解析并内嵌凭据；凭据轮换后必须清缓存，下一次构建才拿到新钥。
    全部懒导入，避免 engine 模块加载顺序耦合。
    """
    from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory
    from foundation.engine.provider.adapters.llm.factory import LLMFactory
    from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory
    from foundation.engine.provider.vector.collection.strategies.milvus_standalone import (
        MilvusStandaloneCollectionStrategy,
    )
    from foundation.engine.provider.vector.factory import (
        VectorSearchStrategyFactory,
        VectorStoreStrategyFactory,
    )
    from foundation.engine.provider.websearch.factory import WebSearchStrategyFactory

    LLMFactory.clear_cache()
    EmbeddingStrategyFactory.clear_cache()
    RerankStrategyFactory._instances.clear()
    WebSearchStrategyFactory.clear_cache()
    # 向量策略实例内嵌已解密的账号/密码；collection 侧 Milvus 另有类级客户端缓存
    VectorStoreStrategyFactory.clear_cache()
    VectorSearchStrategyFactory.clear_cache()
    MilvusStandaloneCollectionStrategy._client_cache.clear()
    logger.info("[credentials] 凭据变更 → 适配器密钥缓存已清空")

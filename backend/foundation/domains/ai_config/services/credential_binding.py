"""配置 ↔ 凭据绑定：兼容性校验、候选列举与引用反查（R3 显式绑定）。

规则（唯一硬约束，两层）：
1. 厂商兼容：配置行 provider 与凭据 provider 经别名组归一后等价
   （``provider_lookup_candidates``，如 alibaba ≡ aliyun、PostgreSQL ≡ pgvector）；
2. 能力兼容：厂商注册表 ``sync_provider_profile.capabilities`` 包含配置的 kind
   （llm / embedding / rerank / vision / asr / vector / graph / storage /
   parsing / websearch）。

绑定关系为 N 配置 → 1 凭据（配置行 ``credential_id`` 列，无外键、软引用）；
``credential_id`` 为空 = 未绑定（requires_auth=false 的本地/免鉴权厂商的合法状态；
迁移期存量行由运行时按厂商兜底解析）。R5 起图数据库同样走凭据库绑定，
自身 user/password_cipher 列仅作存量迁移期回退。

错误以 ``ValueError`` 子类抛出（foundation 不依赖 Web 层），路由映射 4xx。
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.credential import Credential
from foundation.domains.ai_config.models.provider_profile import ProviderProfile
from foundation.engine.provider.credentials import provider_lookup_candidates

logger = logging.getLogger(__name__)

__all__ = [
    "BINDING_KINDS",
    "IncompatibleCredentialError",
    "CredentialInUseError",
    "registry_profile_for",
    "validate_credential_binding",
    "list_bindable_credentials",
    "credential_usage",
]


class IncompatibleCredentialError(ValueError):
    """凭据与配置不兼容（不存在/非 active/厂商或能力不匹配）。"""


class CredentialInUseError(ValueError):
    """凭据正被配置引用，不能删除。"""


# 配置 kind → (表名, 中文名, 名称列)。名称列用于引用反查展示配置名。
BINDING_KINDS: dict[str, tuple[str, str, str]] = {
    "llm": ("ai_llm_configs", "大模型", "model_display_name"),
    "embedding": ("ai_embedding_configs", "嵌入模型", "model_display_name"),
    "rerank": ("ai_rerank_configs", "重排序模型", "model_display_name"),
    "vision": ("ai_media_model_configs", "视觉模型", "model_display_name"),
    "asr": ("ai_media_model_configs", "语音识别模型", "model_display_name"),
    "websearch": ("ai_web_search_configs", "网络搜索", "config_name"),
    "vector": ("ai_vector_databases", "向量库", "vector_db_display_name"),
    "graph": ("ai_graph_stores", "图数据库", "name"),
    "storage": ("ai_file_storages", "文件存储", "display_name"),
    "parsing": ("ai_parsing_engines", "文档解析", "display_name"),
}


async def registry_profile_for(
    session: AsyncSession, provider: str | None
) -> ProviderProfile | None:
    """按别名组顺序在注册表中查厂商档案（命中第一条即返回；未入册返回 None）。"""
    for candidate in provider_lookup_candidates(provider):
        row = (
            await session.execute(
                select(ProviderProfile).where(
                    ProviderProfile.provider == candidate,
                    ProviderProfile.deleted_flag == False,  # noqa: E712
                    ProviderProfile.status == "active",
                )
            )
        ).scalar_one_or_none()
        if row is not None:
            return row
    return None


async def validate_credential_binding(
    session: AsyncSession,
    kind: str,
    credential_id: int | None,
    provider: str | None,
) -> Credential | None:
    """保存配置时校验绑定：需鉴权厂商必须绑定，且凭据厂商/能力兼容。

    - credential_id 为空：查注册表 ``requires_auth``——true（需鉴权厂商）
      拒绝保存（强制绑定）；false（本地/免鉴权）或未入册厂商放行；
    - credential_id 非空：凭据存在且 active + 厂商别名组等价 + 能力含 kind。

    Raises:
        IncompatibleCredentialError: 未绑定需鉴权厂商 / 凭据不存在或不可用 /
            厂商或能力不匹配。
    """
    if not isinstance(credential_id, int) or not credential_id:
        if provider and str(provider).strip():
            profile = await registry_profile_for(session, str(provider).strip())
            # 未入册厂商（自部署标识等）无法判定鉴权口径，保守放行
            if profile is not None:
                requires_auth = bool(
                    (profile.provider_profile or {}).get("requires_auth", True)
                )
                if requires_auth:
                    raise IncompatibleCredentialError(
                        f"厂商「{profile.display_name or provider}」需要鉴权，"
                        "保存前必须绑定凭据（请到凭据库为该厂商建档后在配置中选择绑定）"
                    )
        return None
    cred = await session.get(Credential, int(credential_id))
    if cred is None or cred.deleted_flag or cred.status != "active":
        raise IncompatibleCredentialError(
            f"凭据不存在或不可用（id={credential_id}），请刷新后重选"
        )
    if provider and str(provider).strip():
        allowed = provider_lookup_candidates(str(provider))
        if str(cred.provider).strip().lower() not in allowed:
            raise IncompatibleCredentialError(
                f"凭据厂商「{cred.provider}」与配置厂商「{provider}」不匹配，"
                "只能绑定同一厂商的凭据"
            )
    profile = await registry_profile_for(session, cred.provider)
    if profile is not None:
        capabilities = profile.capabilities or []
        if kind not in capabilities:
            raise IncompatibleCredentialError(
                f"厂商「{cred.provider}」不提供 {kind} 能力"
                f"（能力声明：{', '.join(capabilities) or '无'}），不能绑定到本类配置"
            )
    else:
        logger.warning(
            "[绑定校验] 凭据厂商 %s 未入注册表，跳过能力校验（仅做厂商匹配）",
            cred.provider,
        )
    return cred


async def list_bindable_credentials(
    session: AsyncSession,
    kind: str,
    provider: str | None = None,
) -> list[Credential]:
    """配置绑定凭据下拉的候选集：active + （给了 provider 时）同厂商别名组
    + 注册表能力含 kind。未入册厂商的凭据不参与绑定（能力规则是硬约束）。
    """
    stmt = select(Credential).where(
        Credential.deleted_flag == False,  # noqa: E712
        Credential.status == "active",
    )
    if provider and str(provider).strip():
        stmt = stmt.where(
            Credential.provider.in_(provider_lookup_candidates(str(provider)))
        )
    rows = (
        (await session.execute(stmt.order_by(Credential.provider, Credential.id)))
        .scalars()
        .all()
    )
    allowed_providers: dict[str, bool] = {}
    result: list[Credential] = []
    for cred in rows:
        key = str(cred.provider).strip().lower()
        if key not in allowed_providers:
            profile = await registry_profile_for(session, key)
            allowed_providers[key] = bool(profile and kind in (profile.capabilities or []))
        if allowed_providers[key]:
            result.append(cred)
    return result


async def credential_usage(
    session: AsyncSession, credential_id: int
) -> dict[str, Any]:
    """凭据引用反查：跨配置表统计引用（删除保护与凭据库引用展示共用）。

    Returns:
        ``{"total": int, "items": [{"kind", "kind_label", "config_id", "name"}]}``
    """
    items: list[dict[str, Any]] = []
    for kind, (table, kind_label, name_col) in BINDING_KINDS.items():
        media_kind_clause = " AND model_kind = :media_kind" if kind in {"vision", "asr"} else ""
        rows = (
            await session.execute(
                text(
                    f"SELECT id, {name_col} AS name FROM {table} "  # noqa: S608 — 表名/列名来自白名单常量
                    "WHERE credential_id = :cid AND deleted_flag = false"
                    + media_kind_clause
                ),
                {"cid": credential_id, "media_kind": kind},
            )
        ).mappings().all()
        for row in rows:
            items.append(
                {
                    "kind": kind,
                    "kind_label": kind_label,
                    "config_id": row["id"],
                    "name": row["name"] or f"#{row['id']}",
                }
            )
    return {"total": len(items), "items": items}

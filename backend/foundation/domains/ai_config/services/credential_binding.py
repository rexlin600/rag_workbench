"""配置 ↔ 凭据绑定：兼容性校验、候选列举与引用反查（R3 显式绑定）。

规则（唯一硬约束）：**厂商同源**——配置行 provider 与凭据 provider 经
别名组归一后等价（``provider_lookup_candidates``，如 alibaba ≡ aliyun、
PostgreSQL ≡ pgvector）。

厂商能力声明（capabilities）/ 鉴权口径（requires_auth）已随内置目录同步
一并下线：厂商管理表只维护名称 / 图标 / BaseURL / 官网等基础档案，配置
与凭据是否兼容由用户自行判断——绑定改为可选，跨厂商绑定被拒绝（防止
误选），同源校验保证凭据归属正确。

绑定关系为 N 配置 → 1 凭据（配置行 ``credential_id`` 列，无外键、软引用）；
``credential_id`` 为空 = 未绑定（合法状态，用户可随时补绑）。
R5 起图数据库同样走凭据库绑定，自身 user/password_cipher 列仅作存量
迁移期回退。

错误以 ``ValueError`` 子类抛出（foundation 不依赖 Web 层），路由映射 4xx。
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.credential import Credential
from foundation.engine.provider.credentials import provider_lookup_candidates

logger = logging.getLogger(__name__)

__all__ = [
    "BINDING_KINDS",
    "IncompatibleCredentialError",
    "CredentialInUseError",
    "validate_credential_binding",
    "list_bindable_credentials",
    "credential_usage",
]


class IncompatibleCredentialError(ValueError):
    """凭据与配置不兼容（不存在/非 active/厂商不匹配）。"""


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


async def validate_credential_binding(
    session: AsyncSession,
    kind: str,
    credential_id: int | None,
    provider: str | None,
) -> Credential | None:
    """保存配置时校验绑定：凭据存在且 active，且与配置厂商同源。

    - credential_id 为空：放行（绑定可选，用户自行判断是否需要凭据）；
    - credential_id 非空：凭据存在且 active + 厂商别名组等价。

    kind 参数保留以兼容既有调用方签名（能力校验已下线，不参与判定）。

    Raises:
        IncompatibleCredentialError: 凭据不存在或不可用 / 厂商不匹配。
    """
    if not isinstance(credential_id, int) or not credential_id:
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
    return cred


async def list_bindable_credentials(
    session: AsyncSession,
    kind: str,
    provider: str | None = None,
) -> list[Credential]:
    """配置绑定凭据下拉的候选集：active + （给了 provider 时）同厂商别名组。

    kind 参数保留以兼容既有调用方签名（能力校验已下线，不参与过滤）。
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
    return list(rows)


async def credential_usage(session: AsyncSession, credential_id: int) -> dict[str, Any]:
    """凭据引用反查：跨配置表统计引用（删除保护与凭据库引用展示共用）。

    Returns:
        ``{"total": int, "items": [{"kind", "kind_label", "config_id", "name"}]}``
    """
    items: list[dict[str, Any]] = []
    for kind, (table, kind_label, name_col) in BINDING_KINDS.items():
        media_kind_clause = (
            " AND model_kind = :media_kind" if kind in {"vision", "asr"} else ""
        )
        rows = (
            (
                await session.execute(
                    text(
                        f"SELECT id, {name_col} AS name FROM {table} "  # noqa: S608 — 表名/列名来自白名单常量
                        "WHERE credential_id = :cid AND deleted_flag = false"
                        + media_kind_clause
                    ),
                    {"cid": credential_id, "media_kind": kind},
                )
            )
            .mappings()
            .all()
        )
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

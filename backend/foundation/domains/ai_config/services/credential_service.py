"""凭据库 G2 服务层：cfg_credential 的 CRUD、绑定槽位与轮换。

安全口径（方案 B §2.5 M2d / G2）：
- 明文仅存在于请求体解析瞬间，落库前一律 ``encrypt_secret``；
- 对外只出掩码（``mask_secret``），永不回显明文；
- 删除前检查 4 张配置表（llm/embedding/rerank/web_search）的 credential_id
  引用，仍被引用则由路由层转 409。

错误以 ``ValueError`` 抛出（foundation 不得依赖 Web 层），由路由映射为统一错误体。
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.credential import Credential
from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.rerank_config import RerankConfig
from foundation.domains.ai_config.models.web_search_config import WebSearchConfig
from foundation.domains.ai_config.schemas.req.credential_req import (
    CredentialBindingsUpdateReq,
    CredentialCreateReq,
    CredentialRotationReq,
    CredentialUpdateReq,
)
from foundation.domains.ai_config.schemas.resp.credential_resp import (
    CredentialBindingItem,
    CredentialItem,
)
from foundation.infra.secrets import encrypt_secret, mask_secret

logger = logging.getLogger(__name__)

# 4 张配置表的引用槽位：config_type → (模型类, 展示名取值器, 表名)
CONFIG_TABLES: dict[str, tuple[type, Callable[[object], str], str]] = {
    "llm": (
        LLMConfig,
        lambda row: row.model_display_name or row.model_name,
        "cfg_llm_config",
    ),
    "embedding": (
        EmbeddingConfig,
        lambda row: row.model_display_name or row.model_name,
        "cfg_embedding_config",
    ),
    "rerank": (
        RerankConfig,
        lambda row: row.model_display_name or row.model_name,
        "cfg_rerank_config",
    ),
    "web_search": (
        WebSearchConfig,
        lambda row: row.config_name,
        "cfg_web_search_config",
    ),
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CredentialService:
    """cfg_credential 服务层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, credential_id: int) -> Credential | None:
        row = await self.session.get(Credential, credential_id)
        if row is None or row.deleted_flag:
            return None
        return row

    async def list(
        self,
        *,
        offset: int,
        limit: int,
        provider: str | None = None,
        credential_type: str | None = None,
        sort_specs: list[tuple[str, bool]] | None = None,
    ) -> tuple[list[Credential], int]:
        """分页 + 过滤 + 排序（默认 -created_at）。"""
        stmt = select(Credential).where(Credential.deleted_flag == False)
        if provider:
            stmt = stmt.where(Credential.provider == provider)
        if credential_type:
            stmt = stmt.where(Credential.credential_type == credential_type)
        total = (
            await self.session.execute(
                select(func.count()).select_from(stmt.subquery())
            )
        ).scalar_one()
        order_cols: list = []
        for field, descending in sort_specs or [("created_at", True)]:
            column = getattr(Credential, field, None)
            if column is not None:
                order_cols.append(column.desc() if descending else column.asc())
        if not order_cols:
            order_cols = [Credential.created_at.desc()]
        stmt = stmt.order_by(*order_cols).offset(offset).limit(limit)
        rows = (await self.session.execute(stmt)).scalars().all()
        return list(rows), int(total)

    async def create(self, req: CredentialCreateReq) -> Credential:
        """创建凭据：提交即加密（写后即焚）。"""
        row = Credential(
            name=req.name,
            provider=req.provider,
            credential_type=req.credential_type,
            status="active",
        )
        self._apply_secrets(row, req.api_key, req.access_key, req.secret_key)
        self.session.add(row)
        await self.session.flush()
        await self.session.refresh(row)
        return row

    async def update(self, row: Credential, req: CredentialUpdateReq) -> Credential:
        """全量更新；密钥留空 = 不变。"""
        row.name = req.name
        row.provider = req.provider
        row.credential_type = req.credential_type
        self._apply_secrets(row, req.api_key, req.access_key, req.secret_key)
        await self.session.flush()
        await self.session.refresh(row)
        return row

    async def rotate(self, row: Credential, req: CredentialRotationReq) -> Credential:
        """密钥轮换：新密文覆盖写入，rotated_at 刷新，状态保持 active。"""
        if req.api_key and row.credential_type != "api_key":
            raise ValueError("凭据类型为 ak_sk，不接受 api_key 轮换")
        if (req.access_key or req.secret_key) and row.credential_type != "ak_sk":
            raise ValueError("凭据类型为 api_key，不接受 access_key/secret_key 轮换")
        if req.api_key:
            row.api_key_cipher = encrypt_secret(req.api_key)
        if req.access_key:
            row.access_key_cipher = encrypt_secret(req.access_key)
        if req.secret_key:
            row.secret_key_cipher = encrypt_secret(req.secret_key)
        row.rotated_at = _utcnow()
        await self.session.flush()
        await self.session.refresh(row)
        return row

    async def delete(self, row: Credential) -> list[tuple[str, int]]:
        """软删；仍被配置行引用时返回引用清单（路由转 409）。"""
        refs = await self.find_references(row.id)
        if refs:
            return refs
        row.deleted_flag = True
        await self.session.flush()
        return []

    # -------------------------------------------------------------- bindings
    async def find_references(self, credential_id: int) -> list[tuple[str, int]]:
        """4 张配置表中引用该凭据的（config_type, config_id）清单。"""
        refs: list[tuple[str, int]] = []
        for config_type, (model, _, _) in CONFIG_TABLES.items():
            stmt = select(model.id).where(
                model.credential_id == credential_id,
                model.deleted_flag == False,
            )
            refs.extend((config_type, int(rid)) for rid in (await self.session.execute(stmt)).scalars())
        return refs

    async def bound_config_ids(self, credential_id: int) -> list[int]:
        return sorted(rid for _, rid in await self.find_references(credential_id))

    async def bindings(self, credential_id: int) -> list[CredentialBindingItem]:
        """当前引用该凭据的槽位清单。"""
        items: list[CredentialBindingItem] = []
        for config_type in ("llm", "embedding", "rerank", "web_search"):
            model, name_of, _ = CONFIG_TABLES[config_type]
            stmt = select(model).where(
                model.credential_id == credential_id,
                model.deleted_flag == False,
            )
            for row in (await self.session.execute(stmt)).scalars():
                items.append(
                    CredentialBindingItem(
                        config_type=config_type,
                        config_id=int(row.id),
                        config_name=name_of(row),
                        credential_id=credential_id,
                    )
                )
        items.sort(key=lambda item: (item.config_type, item.config_id))
        return items

    async def apply_bindings(self, req: CredentialBindingsUpdateReq) -> None:
        """整体变更绑定：逐槽校验存在性后切换 credential_id FK。

        校验失败抛 ValueError（由路由映射 404/422）。
        """
        for item in req.items:
            if item.credential_id is not None:
                target = await self.get(item.credential_id)
                if target is None:
                    raise ValueError(f"目标凭据不存在: {item.credential_id}")
        for item in req.items:
            config_type = item.config_type
            if config_type not in CONFIG_TABLES:
                raise ValueError(f"未知配置表: {config_type}")
            model = CONFIG_TABLES[config_type][0]
            config_row = await self.session.get(model, item.config_id)
            if config_row is None or config_row.deleted_flag:
                raise ValueError(f"{config_type} 配置行不存在: {item.config_id}")
            config_row.credential_id = item.credential_id

    async def unbind_stale_slots(self, credential_id: int, touched: set[tuple[str, int]]) -> int:
        """整体切换口径：仍绑定该凭据、但未出现在请求体槽位中的配置行 → 解绑。"""
        count = 0
        for config_type, (model, _, _) in CONFIG_TABLES.items():
            stmt = select(model).where(
                model.credential_id == credential_id,
                model.deleted_flag == False,
            )
            for row in (await self.session.execute(stmt)).scalars():
                if (config_type, int(row.id)) not in touched:
                    row.credential_id = None
                    count += 1
        return count

    # ----------------------------------------------------------------- masks
    @staticmethod
    def to_item(row: Credential, bound_config_ids: list[int]) -> CredentialItem:
        """凭据行 → 掩码出参（永不回显明文）。"""
        if row.credential_type == "api_key":
            api_mask = mask_secret(row.api_key_cipher)
            ak_mask = sk_mask = None
        else:
            ak_mask = mask_secret(row.access_key_cipher)
            sk_mask = mask_secret(row.secret_key_cipher)
            api_mask = None
        return CredentialItem(
            id=row.id,
            name=row.name,
            provider=row.provider,
            credential_type=row.credential_type,
            api_key_masked=api_mask,
            access_key_masked=ak_mask,
            secret_key_masked=sk_mask,
            status=row.status,
            rotated_at=row.rotated_at,
            created_at=row.created_at,
            bound_config_ids=bound_config_ids,
        )

    @staticmethod
    def _apply_secrets(
        row: Credential,
        api_key: str | None,
        access_key: str | None,
        secret_key: str | None,
    ) -> None:
        """按类型校验并加密写入；留空（None/空串）= 不变。"""
        if row.credential_type == "api_key":
            if not (row.api_key_cipher or (api_key or "").strip()):
                raise ValueError("api_key 类型凭据必须提供 api_key 明文")
            if (api_key or "").strip():
                row.api_key_cipher = encrypt_secret(api_key)
        else:
            if not (
                row.access_key_cipher
                and row.secret_key_cipher
            ) and not ((access_key or "").strip() and (secret_key or "").strip()):
                raise ValueError("ak_sk 类型凭据必须同时提供 access_key 与 secret_key 明文")
            if (access_key or "").strip():
                row.access_key_cipher = encrypt_secret(access_key)
            if (secret_key or "").strip():
                row.secret_key_cipher = encrypt_secret(secret_key)

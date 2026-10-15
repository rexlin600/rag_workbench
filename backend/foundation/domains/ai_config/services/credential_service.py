"""凭据库服务层：ai_credentials 的 CRUD 与轮换（R3 显式绑定口径）。

安全口径（方案 B §2.5 M2d / G2）：
- 明文仅存在于请求体解析瞬间，落库前一律 ``encrypt_secret``；
- 列表/详情只出掩码（``mask_secret``）；唯一可回显明文的入口是
  ``reveal``（编辑页「小眼睛」查看原值）。

绑定口径（R3）：
- 展示名全局唯一（服务层校验 + 部分唯一索引兜底）；同一厂商允许多条凭据
  （生产/测试等账号隔离）；
- 配置行经 ``credential_id`` 显式绑定凭据，兼容性由厂商注册表
  ``sync_provider_profile.capabilities`` 决定（见 ``credential_binding``）；
- 被引用的凭据不可删除（``CredentialInUseError``，路由映射 409）。

错误以 ``ValueError`` 抛出（foundation 不得依赖 Web 层），其中重名以
``DuplicateCredentialNameError``、被引用以 ``CredentialInUseError`` 表达，
由路由映射为 409。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.credential import Credential
from foundation.domains.ai_config.schemas.req.credential_req import (
    CredentialCreateReq,
    CredentialRotationReq,
    CredentialUpdateReq,
)
from foundation.domains.ai_config.schemas.resp.credential_resp import CredentialItem
from foundation.domains.ai_config.services.credential_binding import (
    CredentialInUseError,
    credential_usage,
)
from foundation.infra.secrets import (
    decrypt_secret,
    encrypt_secret,
    mask_secret,
    try_decrypt,
)

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class DuplicateCredentialNameError(ValueError):
    """展示名已被占用（业务口径：名字全局唯一）。"""


def _invalidate_engine_key_caches() -> None:
    """凭据密钥变化后清空内嵌旧钥的适配器缓存（轮换/更新即刻生效）。"""
    from foundation.engine.provider.credentials import invalidate_key_caches

    invalidate_key_caches()


class CredentialService:
    """ai_credentials 服务层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, credential_id: int) -> Credential | None:
        row = await self.session.get(Credential, credential_id)
        if row is None or row.deleted_flag:
            return None
        return row

    async def find_by_provider(self, provider: str) -> Credential | None:
        """按厂商取最早一条有效凭据（迁移期运行时厂商兜底解析用；
        R3 起同厂商可有多条，绑定解析不走此方法）。"""
        stmt = (
            select(Credential)
            .where(
                Credential.provider == provider,
                Credential.deleted_flag == False,  # noqa: E712
            )
            .order_by(Credential.id)
        )
        return (await self.session.execute(stmt)).scalars().first()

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
        stmt = select(Credential).where(Credential.deleted_flag == False)  # noqa: E712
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

    async def _ensure_name_free(self, name: str, *, exclude_id: int | None = None) -> None:
        """校验展示名未被占用（软删行不占坑）；占用则抛 DuplicateCredentialNameError。"""
        stmt = select(Credential).where(
            Credential.name == name,
            Credential.deleted_flag == False,  # noqa: E712
        )
        existing = (await self.session.execute(stmt)).scalars().first()
        if existing is not None and existing.id != exclude_id:
            raise DuplicateCredentialNameError(
                f"凭据名「{name}」已存在（厂商 {existing.provider}），请换一个展示名"
            )

    async def create(self, req: CredentialCreateReq) -> Credential:
        """创建凭据：展示名唯一，同厂商允许多条；提交即加密（写后即焚）。"""
        await self._ensure_name_free(req.name)
        row = Credential(
            name=req.name,
            provider=req.provider,
            credential_type=req.credential_type,
            endpoint=(req.endpoint or "").strip() or None,
            status="active",
        )
        self._apply_secrets(row, req.api_key, req.access_key, req.secret_key, req.username, req.password)
        self.session.add(row)
        await self.session.flush()
        await self.session.refresh(row)
        _invalidate_engine_key_caches()
        return row

    async def update(self, row: Credential, req: CredentialUpdateReq) -> Credential:
        """全量更新；密钥留空 = 不变；展示名唯一性校验。"""
        if req.name != row.name:
            await self._ensure_name_free(req.name, exclude_id=row.id)
        row.name = req.name
        row.provider = req.provider
        row.credential_type = req.credential_type
        row.endpoint = (req.endpoint or "").strip() or None
        secrets_changed = self._apply_secrets(row, req.api_key, req.access_key, req.secret_key, req.username, req.password)
        await self.session.flush()
        await self.session.refresh(row)
        if secrets_changed:
            _invalidate_engine_key_caches()
        return row

    async def rotate(self, row: Credential, req: CredentialRotationReq) -> Credential:
        """密钥轮换：新密文覆盖写入，rotated_at 刷新，状态保持 active。"""
        if req.api_key and row.credential_type != "api_key":
            raise ValueError("凭据类型为 ak_sk/basic，不接受 api_key 轮换")
        if (req.access_key or req.secret_key) and row.credential_type != "ak_sk":
            raise ValueError("凭据类型为 api_key/basic，不接受 access_key/secret_key 轮换")
        if req.api_key:
            row.api_key_cipher = encrypt_secret(req.api_key)
        if req.access_key:
            row.access_key_cipher = encrypt_secret(req.access_key)
        if req.secret_key:
            row.secret_key_cipher = encrypt_secret(req.secret_key)
        row.rotated_at = _utcnow()
        await self.session.flush()
        await self.session.refresh(row)
        _invalidate_engine_key_caches()
        return row

    async def delete(self, row: Credential) -> None:
        """软删；被配置引用时拒绝（R3 删除保护，引用明细见 credential_usage）。"""
        usage = await credential_usage(self.session, int(row.id))
        if usage["total"] > 0:
            names = "、".join(
                f"{item['kind_label']}「{item['name']}」" for item in usage["items"][:5]
            )
            suffix = "等" if usage["total"] > 5 else ""
            raise CredentialInUseError(
                f"凭据「{row.name}」正被 {usage['total']} 个配置引用（{names}{suffix}），"
                "请先在相关配置中改绑其他凭据后再删除"
            )
        row.deleted_flag = True
        await self.session.flush()
        _invalidate_engine_key_caches()

    async def reveal(self, row: Credential) -> dict[str, str | None]:
        """解密出明文（编辑页「小眼睛」查看原值的唯一入口）。"""
        base: dict[str, str | None] = {"endpoint": row.endpoint}
        if row.credential_type == "api_key":
            return {
                **base,
                "api_key": decrypt_secret(row.api_key_cipher) if row.api_key_cipher else None,
                "access_key": None,
                "secret_key": None,
                "username": None,
                "password": None,
            }
        if row.credential_type == "basic":
            return {
                **base,
                "api_key": None,
                "access_key": None,
                "secret_key": None,
                "username": decrypt_secret(row.username_cipher) if row.username_cipher else None,
                "password": decrypt_secret(row.password_cipher) if row.password_cipher else None,
            }
        return {
            **base,
            "api_key": None,
            "access_key": try_decrypt(row.access_key_cipher),
            "secret_key": try_decrypt(row.secret_key_cipher),
            "username": None,
            "password": None,
        }

    # ----------------------------------------------------------------- masks
    @staticmethod
    def to_item(row: Credential) -> CredentialItem:
        """凭据行 → 掩码出参（明文仅经 reveal 回显；endpoint 为非密钥明文直出）。"""
        api_mask = ak_mask = sk_mask = username_mask = None
        if row.credential_type == "api_key":
            api_mask = mask_secret(row.api_key_cipher)
        elif row.credential_type == "basic":
            username_mask = mask_secret(row.username_cipher)
        else:
            ak_mask = mask_secret(row.access_key_cipher)
            sk_mask = mask_secret(row.secret_key_cipher)
        return CredentialItem(
            id=row.id,
            name=row.name,
            provider=row.provider,
            credential_type=row.credential_type,
            endpoint=row.endpoint,
            api_key_masked=api_mask,
            access_key_masked=ak_mask,
            secret_key_masked=sk_mask,
            username_masked=username_mask,
            status=row.status,
            rotated_at=row.rotated_at,
            created_at=row.created_at,
        )

    @staticmethod
    def _apply_secrets(
        row: Credential,
        api_key: str | None,
        access_key: str | None,
        secret_key: str | None,
        username: str | None = None,
        password: str | None = None,
    ) -> bool:
        """按类型校验并加密写入；留空（None/空串）= 不变。

        返回是否有密钥发生变化（供调用方决定是否清适配器密钥缓存）。
        """
        changed = False
        if row.credential_type == "api_key":
            if not (row.api_key_cipher or (api_key or "").strip()):
                raise ValueError("api_key 类型凭据必须提供 api_key 明文")
            if (api_key or "").strip():
                row.api_key_cipher = encrypt_secret(api_key)
                changed = True
        elif row.credential_type == "basic":
            if not (
                row.username_cipher and row.password_cipher
            ) and not ((username or "").strip() and (password or "").strip()):
                raise ValueError("basic 类型凭据必须同时提供用户名与密码明文")
            if (username or "").strip():
                row.username_cipher = encrypt_secret(username)
                changed = True
            if (password or "").strip():
                row.password_cipher = encrypt_secret(password)
                changed = True
        else:
            if not (
                row.access_key_cipher
                and row.secret_key_cipher
            ) and not ((access_key or "").strip() and (secret_key or "").strip()):
                raise ValueError("ak_sk 类型凭据必须同时提供 access_key 与 secret_key 明文")
            if (access_key or "").strip():
                row.access_key_cipher = encrypt_secret(access_key)
                changed = True
            if (secret_key or "").strip():
                row.secret_key_cipher = encrypt_secret(secret_key)
                changed = True
        return changed

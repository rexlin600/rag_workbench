"""文件存储受控迁移服务（Weknora 直配模式 · 方案 §4「存储驱动与切换」）。

切换实例只影响**新对象**默认写入位置；历史对象经 ``knowledge_operations``
（operation_type='storage_migration'）受控迁移：复制 → bytes/checksum 校验
→ 原子切换 primary location。对象位置收敛在
``document_versions.storage_locations`` JSONB（原 document_storage_objects
表已下线）：copy 追加新位置（state 'copying'→'available'），verify 二次
核对，switch 新位置 ``is_primary=true``、旧位置失主并标记 ``state='deleting'``
（旧副本清理另行走 object_cleanup operation，保留窗口内不删除）。迁移窗口
内读取按「新对象可用 → 旧对象」回退。

状态机映射：原 copying/switching → operation.status='running'（progress.phase
细分 copying/switching），verifying → 'verifying'；对外视图（_view）将
operation.status 映射回 copying/verifying/switching 的原有观感。
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.engine.provider.storage import build_storage_driver

logger = logging.getLogger(__name__)

#: 保留窗口（天）：切换主副本后旧副本保留天数，供回滚与审计
RETENTION_DAYS = 14

STORAGE_MIGRATION = "storage_migration"

#: operation.status → 对外展示状态（保持原 knowledge_storage_migrations 观感；
#: running 期间由 progress.phase 细分为 copying/switching）
_STATUS_DISPLAY = {
    "queued": "queued",
    "verifying": "verifying",
    "succeeded": "succeeded",
    "partial": "failed",
    "failed": "failed",
    "cancelled": "cancelled",
}
_ACTIVE_STATUSES = ("queued", "running", "verifying")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class KBStorageMigrationError(RuntimeError):
    pass


class KBStorageMigrationService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_migration(self, kb_id: int, target_storage_instance_id: int) -> dict[str, Any]:
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KBStorageMigrationError(f"知识库不存在：{kb_id}")
        if not kb.storage_instance_id:
            raise KBStorageMigrationError("知识库未绑定文件存储实例")
        if kb.storage_instance_id == target_storage_instance_id:
            raise KBStorageMigrationError("目标实例与当前实例相同（无需迁移）")

        active = (
            await self.session.execute(
                select(KnowledgeOperation).where(
                    KnowledgeOperation.knowledge_base_id == kb_id,
                    KnowledgeOperation.operation_type == STORAGE_MIGRATION,
                    KnowledgeOperation.status.in_(_ACTIVE_STATUSES),
                )
            )
        ).scalars().first()
        if active is not None:
            raise KBStorageMigrationError(f"已存在进行中的迁移（#{active.id}），完成后才可再次发起")

        target = await self.session.get(FileStorage, target_storage_instance_id)
        if target is None or target.deleted_flag or not target.enabled:
            raise KBStorageMigrationError(f"目标文件存储实例不可用：{target_storage_instance_id}")

        retention_until = _utcnow() + timedelta(days=RETENTION_DAYS)
        migration = KnowledgeOperation(
            knowledge_base_id=kb_id,
            operation_type=STORAGE_MIGRATION,
            status="queued",
            input_snapshot={
                "source_storage_instance_id": kb.storage_instance_id,
                "target_storage_instance_id": target_storage_instance_id,
                "retention_until": retention_until.isoformat(),
            },
            progress={},
        )
        self.session.add(migration)
        await self.session.commit()
        logger.info("[存储迁移] 已创建 kb=%s %s→%s migration=%s",
                    kb_id, kb.storage_instance_id, target_storage_instance_id, migration.id)
        return self._view(migration)

    async def cancel_migration(self, migration_id: int) -> dict[str, Any]:
        migration = await self._get(migration_id)
        if migration.status in ("succeeded", "failed", "cancelled"):
            raise KBStorageMigrationError(f"迁移已处于终态 {migration.status}")
        migration.status = "cancelled"
        migration.finished_at = _utcnow()
        await self.session.commit()
        return self._view(migration)

    async def list_migrations(self, kb_id: int) -> list[dict[str, Any]]:
        rows = (
            await self.session.execute(
                select(KnowledgeOperation)
                .where(
                    KnowledgeOperation.knowledge_base_id == kb_id,
                    KnowledgeOperation.operation_type == STORAGE_MIGRATION,
                )
                .order_by(KnowledgeOperation.id.desc())
            )
        ).scalars().all()
        return [self._view(m) for m in rows]

    async def run_migration(self, migration_id: int) -> dict[str, Any]:
        """执行迁移（由 kb_task 后台任务调用）：复制→校验→切主副本→完成。

        逐对象（每版本×角色一组位置）推进：单个对象失败记入
        progress.failures 可重试（重跑只处理未完成对象），不影响已完成切换。
        """
        migration = await self._get(migration_id)
        if migration.status in ("succeeded", "cancelled"):
            return self._view(migration)

        snapshot = dict(migration.input_snapshot or {})
        source_instance_id = int(snapshot["source_storage_instance_id"])
        target_instance_id = int(snapshot["target_storage_instance_id"])

        kb = await self.session.get(KnowledgeBase, migration.knowledge_base_id)
        source_driver = await self._driver(source_instance_id)
        target_driver = await self._driver(target_instance_id)

        groups = await self._object_groups(kb.id, exclude_state="deleted")
        pending = [
            g for g in groups
            if not any(
                loc["storage_instance_id"] == target_instance_id
                and loc.get("is_primary")
                and loc["state"] == "available"
                for loc in g["locations"]
            )
        ]
        migration.status = "running"
        migration.started_at = migration.started_at or _utcnow()
        migration.progress = {
            "phase": "copying", "total": len(pending), "copied": 0,
            "verified": 0, "switched": 0, "failures": [],
        }
        await self.session.commit()

        copied = verified = switched = 0
        failures: list[dict[str, Any]] = []
        for group in pending:
            version = await self.session.get(DocumentVersion, group["version_id"])
            # JSONB 整体赋新值前的本地副本
            locations = [dict(loc) for loc in (version.storage_locations or [])]
            primary = next(
                (loc for loc in locations if loc.get("is_primary")
                 and loc["state"] != "deleted"),
                None,
            ) or next(
                (loc for loc in locations if loc["state"] != "deleted"), None
            )
            if primary is None:
                continue
            try:
                # copy：复用既有目标副本（重跑幂等），否则追加新位置 state='copying'
                target_loc = next(
                    (
                        loc for loc in locations
                        if loc["storage_instance_id"] == target_instance_id
                        and loc["object_role"] == group["role"]
                        and loc["state"] != "deleted"
                    ),
                    None,
                )
                if target_loc is None:
                    target_loc = {
                        "storage_instance_id": target_instance_id,
                        "object_role": group["role"],
                        "object_key": primary["object_key"],
                        "checksum": primary.get("checksum"),
                        "bytes": primary.get("bytes") or 0,
                        "state": "copying",
                        "is_primary": False,
                    }
                    locations.append(target_loc)
                    version.storage_locations = locations
                    await self.session.commit()

                if not await target_driver.exists(primary["object_key"]):
                    source_key = primary["object_key"]

                    async def _stream(_key: str = source_key):
                        async for chunk in source_driver.open_stream(_key):
                            yield chunk

                    stat = await target_driver.put_stream(
                        primary["object_key"], _stream(),
                        length=primary.get("bytes"),
                    )
                    if stat.bytes != (primary.get("bytes") or 0):
                        raise KBStorageMigrationError(
                            f"复制字节数不符：{primary['object_key']}"
                            f"（期望 {primary.get('bytes')}，实际 {stat.bytes}）"
                        )
                copied += 1

                # verify：目标 stat 二次核 bytes（checksum 为登记字段随副本透传，
                # 驱动接口无 checksum 读取，bytes 为可比对的校验和代理）
                migration.status = "verifying"
                target_stat = await target_driver.stat(primary["object_key"])
                if target_stat is None or target_stat.bytes != (primary.get("bytes") or 0):
                    raise KBStorageMigrationError(f"校验失败：{primary['object_key']}")
                verified += 1

                # switch：新位置 available+primary；旧位置失主标记 deleting
                # （保留窗口内不物理删除，清理另行 object_cleanup）
                migration.status = "running"
                locations = [dict(loc) for loc in (version.storage_locations or [])]
                for loc in locations:
                    if (loc["storage_instance_id"] == target_instance_id
                            and loc["object_role"] == group["role"]
                            and loc["state"] != "deleted"):
                        loc["state"] = "available"
                        loc["is_primary"] = True
                    elif loc.get("is_primary") and loc["state"] != "deleted":
                        loc["is_primary"] = False
                        loc["state"] = "deleting"
                version.storage_locations = locations
                switched += 1
                migration.progress = {
                    "phase": "switching", "total": len(pending),
                    "copied": copied, "verified": verified,
                    "switched": switched, "failures": failures,
                }
                await self.session.commit()
            except Exception as exc:  # noqa: BLE001 - 单对象失败不阻断整批
                failures.append({"object_key": primary["object_key"], "error": str(exc)})
                logger.warning("[存储迁移] 对象失败 migration=%s key=%s 错误=%s",
                               migration_id, primary["object_key"], exc)
                migration.progress = {
                    "phase": "copying", "total": len(pending),
                    "copied": copied, "verified": verified,
                    "switched": switched, "failures": failures,
                }
                await self.session.commit()

        # 迁移完成后：KB 默认写入位置切到目标实例（新对象生效）
        if not failures:
            kb.storage_instance_id = target_instance_id
            migration.status = "succeeded"
        else:
            migration.status = "failed"
            migration.error = {"message": f"{len(failures)} 个对象迁移失败", "failures": failures[:50]}
        migration.progress = {
            "phase": "switching" if not failures else "copying",
            "total": len(pending), "copied": copied, "verified": verified,
            "switched": switched, "failures": failures,
        }
        migration.finished_at = _utcnow()
        await self.session.commit()
        return self._view(migration)

    # ---- 内部 ----

    async def _driver(self, instance_id: int):
        row = await self.session.get(FileStorage, instance_id)
        if row is None:
            raise KBStorageMigrationError(f"文件存储实例不存在：{instance_id}")
        config: dict[str, Any] = dict(row.connection_config or {})
        if row.credential_id:
            from foundation.engine.provider.credentials import (
                resolve_runtime_credential,
            )

            cred = resolve_runtime_credential({"credential_id": row.credential_id}) or {}
            for key in ("access_key", "secret_key", "api_key", "username", "password"):
                if cred.get(key):
                    config[key] = cred[key]
        return build_storage_driver(row.storage_type, row.id, config)

    async def _object_groups(
        self, kb_id: int, *, exclude_state: str
    ) -> list[dict[str, Any]]:
        """扫 ``document_versions.storage_locations`` JSONB，按（版本×角色）分组。"""
        versions = (
            await self.session.execute(
                select(DocumentVersion)
                .join(KnowledgeDocument, DocumentVersion.document_id == KnowledgeDocument.id)
                .where(
                    KnowledgeDocument.knowledge_base_id == kb_id,
                    KnowledgeDocument.deleted_flag.is_(False),
                )
            )
        ).scalars().all()
        groups: list[dict[str, Any]] = []
        for version in versions:
            by_role: dict[str, list[dict[str, Any]]] = {}
            for loc in version.storage_locations or []:
                if loc.get("state") == exclude_state:
                    continue
                by_role.setdefault(loc.get("object_role") or "source", []).append(loc)
            for role, locations in by_role.items():
                groups.append({"version_id": version.id, "role": role, "locations": locations})
        return groups

    async def _get(self, migration_id: int) -> KnowledgeOperation:
        migration = await self.session.get(KnowledgeOperation, migration_id)
        if migration is None or migration.operation_type != STORAGE_MIGRATION:
            raise KBStorageMigrationError(f"存储迁移不存在：{migration_id}")
        return migration

    @staticmethod
    def _view(m: KnowledgeOperation) -> dict[str, Any]:
        snapshot = dict(m.input_snapshot or {})
        progress = dict(m.progress or {})
        status = _STATUS_DISPLAY.get(m.status, m.status)
        if m.status == "running" and progress.get("phase") in ("copying", "switching"):
            status = progress["phase"]
        return {
            "id": m.id,
            "knowledge_base_id": m.knowledge_base_id,
            "source_storage_instance_id": snapshot.get("source_storage_instance_id"),
            "target_storage_instance_id": snapshot.get("target_storage_instance_id"),
            "status": status,
            "progress": progress,
            "error": m.error,
            "retention_until": snapshot.get("retention_until"),
            "created_at": m.created_at,
            "started_at": m.started_at,
            "finished_at": m.finished_at,
        }

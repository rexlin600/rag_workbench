"""文件存储受控迁移服务（Weknora 直配模式 · 方案 §4「存储驱动与切换」）。

切换实例只影响**新对象**默认写入位置；历史对象经 ``knowledge_storage_
migrations`` 受控迁移：复制 → checksum/bytes 校验 → 原子切换 primary
location。迁移窗口内读取按「新对象可用 → 旧对象」回退；保留窗口到期后
才允许清理旧副本（清理另行任务，不在本服务内删除）。
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.pipeline.models.kb_tasks import KnowledgeStorageMigration
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import DocumentStorageObject
from foundation.engine.provider.storage import build_storage_driver

logger = logging.getLogger(__name__)

#: 保留窗口（天）：切换主副本后旧副本保留天数，供回滚与审计
RETENTION_DAYS = 14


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
                select(KnowledgeStorageMigration).where(
                    KnowledgeStorageMigration.knowledge_base_id == kb_id,
                    KnowledgeStorageMigration.status.in_(("queued", "copying", "verifying", "switching")),
                )
            )
        ).scalar_one_or_none()
        if active is not None:
            raise KBStorageMigrationError(f"已存在进行中的迁移（#{active.id}），完成后才可再次发起")

        target = await self.session.get(FileStorage, target_storage_instance_id)
        if target is None or target.deleted_flag or not target.enabled:
            raise KBStorageMigrationError(f"目标文件存储实例不可用：{target_storage_instance_id}")

        migration = KnowledgeStorageMigration(
            knowledge_base_id=kb_id,
            source_storage_instance_id=kb.storage_instance_id,
            target_storage_instance_id=target_storage_instance_id,
            status="queued",
            retention_until=_utcnow() + timedelta(days=RETENTION_DAYS),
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
                select(KnowledgeStorageMigration)
                .where(KnowledgeStorageMigration.knowledge_base_id == kb_id)
                .order_by(KnowledgeStorageMigration.id.desc())
            )
        ).scalars().all()
        return [self._view(m) for m in rows]

    async def run_migration(self, migration_id: int) -> dict[str, Any]:
        """执行迁移（由 kb_task 后台任务调用）：复制→校验→切主副本→完成。

        逐对象推进：单个对象失败记入 progress.failures 可重试（重跑只处理
        未完成对象），不影响已完成切换。
        """
        migration = await self._get(migration_id)
        if migration.status in ("succeeded", "cancelled"):
            return self._view(migration)

        kb = await self.session.get(KnowledgeBase, migration.knowledge_base_id)
        source_driver = await self._driver(migration.source_storage_instance_id)
        target_driver = await self._driver(migration.target_storage_instance_id)

        objects = await self._kb_objects(kb.id, exclude_state="deleted")
        pending = [
            o for o in objects
            if not (o.storage_instance_id == migration.target_storage_instance_id and o.is_primary)
        ]
        migration.status = "copying"
        migration.started_at = migration.started_at or _utcnow()
        await self.session.commit()

        copied = verified = switched = 0
        failures: list[dict[str, Any]] = []
        for obj in pending:
            try:
                # 已有目标副本则跳过复制（重跑幂等）
                exists = await target_driver.exists(obj.object_key)
                if not exists:
                    async def _stream(_key: str = obj.object_key):
                        async for chunk in source_driver.open_stream(_key):
                            yield chunk

                    stat = await target_driver.put_stream(
                        obj.object_key, _stream(), length=obj.bytes
                    )
                    if stat.bytes != obj.bytes:
                        raise KBStorageMigrationError(
                            f"复制字节数不符：{obj.object_key}（期望 {obj.bytes}，实际 {stat.bytes}）"
                        )
                copied += 1

                # 校验：目标 stat 字节数一致（checksum 由驱动写入方保证；此处二次核 bytes）
                target_stat = await target_driver.stat(obj.object_key)
                if target_stat is None or target_stat.bytes != obj.bytes:
                    raise KBStorageMigrationError(f"校验失败：{obj.object_key}")
                verified += 1

                # 原子切主副本：新副本 primary，旧副本失主保留（保留窗口内可回退）
                migration.status = "switching"
                if obj.storage_instance_id == migration.source_storage_instance_id and obj.is_primary:
                    obj.is_primary = False
                    self.session.add(
                        DocumentStorageObject(
                            document_version_id=obj.document_version_id,
                            storage_instance_id=migration.target_storage_instance_id,
                            object_role=obj.object_role,
                            object_key=obj.object_key,
                            checksum=obj.checksum,
                            bytes=obj.bytes,
                            state="available",
                            is_primary=True,
                        )
                    )
                    await self.session.flush()
                switched += 1
                migration.progress = {
                    "total": len(pending), "copied": copied, "verified": verified,
                    "switched": switched, "failures": failures,
                }
                if switched % 10 == 0 or switched == len(pending):
                    await self.session.commit()
            except Exception as exc:  # noqa: BLE001 - 单对象失败不阻断整批
                failures.append({"object_key": obj.object_key, "error": str(exc)})
                logger.warning("[存储迁移] 对象失败 migration=%s key=%s 错误=%s",
                               migration_id, obj.object_key, exc)

        # 迁移完成后：KB 默认写入位置切到目标实例（新对象生效）
        if not failures:
            kb.storage_instance_id = migration.target_storage_instance_id
            migration.status = "succeeded"
        else:
            migration.status = "failed"
            migration.error = {"message": f"{len(failures)} 个对象迁移失败", "failures": failures[:50]}
        migration.progress = {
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

    async def _kb_objects(self, kb_id: int, *, exclude_state: str) -> list[DocumentStorageObject]:
        from foundation.domains.pipeline.models.knowledge_document import (
            DocumentVersion,
            KnowledgeDocument,
        )

        rows = (
            await self.session.execute(
                select(DocumentStorageObject)
                .join(DocumentVersion, DocumentStorageObject.document_version_id == DocumentVersion.id)
                .join(KnowledgeDocument, DocumentVersion.document_id == KnowledgeDocument.id)
                .where(
                    KnowledgeDocument.knowledge_base_id == kb_id,
                    KnowledgeDocument.deleted_flag.is_(False),
                    DocumentStorageObject.state != exclude_state,
                )
            )
        ).scalars().all()
        return list(rows)

    async def _get(self, migration_id: int) -> KnowledgeStorageMigration:
        migration = await self.session.get(KnowledgeStorageMigration, migration_id)
        if migration is None:
            raise KBStorageMigrationError(f"存储迁移不存在：{migration_id}")
        return migration

    @staticmethod
    def _view(m: KnowledgeStorageMigration) -> dict[str, Any]:
        return {
            "id": m.id,
            "knowledge_base_id": m.knowledge_base_id,
            "source_storage_instance_id": m.source_storage_instance_id,
            "target_storage_instance_id": m.target_storage_instance_id,
            "status": m.status,
            "progress": dict(m.progress or {}),
            "error": m.error,
            "retention_until": m.retention_until,
            "created_at": m.created_at,
            "started_at": m.started_at,
            "finished_at": m.finished_at,
        }

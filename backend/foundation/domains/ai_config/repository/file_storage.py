"""文件存储实例聚合根仓库。"""
from __future__ import annotations

from sqlalchemy import select

from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.repository.base import BaseRepository


class FileStorageRepository(BaseRepository[FileStorage]):
    model = FileStorage

    async def get_by_type_and_name(
        self, storage_type: str, storage_name: str, *, include_deleted: bool = False
    ) -> FileStorage | None:
        stmt = select(FileStorage).where(
            FileStorage.storage_type == storage_type,
            FileStorage.storage_name == storage_name,
        )
        if not include_deleted:
            stmt = stmt.where(FileStorage.deleted_flag.is_(False))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_type(self, storage_type: str | None = None) -> list[FileStorage]:
        stmt = select(FileStorage).where(FileStorage.deleted_flag.is_(False))
        if storage_type:
            stmt = stmt.where(FileStorage.storage_type == storage_type)
        stmt = stmt.order_by(FileStorage.id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

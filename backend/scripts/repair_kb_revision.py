"""一次性修复：KB 索引修订重建 + 状态纠正 + 孤儿对象清理。

背景：知识库配置行由旧版代码写入（未创建索引修订），上传在懒建阶段
失败（``没有可用的索引修订``），数据库回滚但文件已落盘，留下孤儿对象。

脚本做三件事（可 ``--dry-run`` 只看不做）：
1. ``get_config`` → ``KBDirectConfigPayload`` 回灌；缺 embedding 绑定时
   注入（role=embedding，config_id=cfg.embedding_config_id，维度取默认）；
2. ``save()`` 重建修订 r1（provisioning；配置未变指纹一致，不触发迁移）；
3. ``kb.status`` ready → draft（无文档版本时；首个文档 queryable 正常晋升），
   并清理「存储有对象、数据库无版本行」的孤儿 source 对象。

用法（需项目 venv 与 .env 环境）::

    ./.venv/bin/python -I scripts/repair_kb_revision.py 2 --dry-run
    ./.venv/bin/python -I scripts/repair_kb_revision.py 2
"""

from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import select

from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import DocumentVersion
from foundation.domains.pipeline.schemas.req.kb_direct_config_req import (
    KBDirectConfigPayload,
    KBModelBindingPayload,
)
from foundation.domains.pipeline.services.kb_direct_config_service import (
    KBDirectConfigService,
)
from foundation.engine.provider.storage import build_storage_driver
from foundation.infra.database import AsyncSessionLocal

DRY_RUN = "--dry-run" in sys.argv
KB_ID = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 0

_OBJECT_KEY_RE = re.compile(r"^knowledge-bases/(?P<kb>\d+)/documents/(?P<ver>\d+)/source/.+$")


async def _load_driver(session, kb_id: int):
    """KB 绑定的本地/对象存储驱动（connection_config 为空时落到平台默认目录）。"""
    kb = await session.get(KnowledgeBase, kb_id)
    if kb is None or not kb.storage_instance_id:
        return None, None
    storage = await session.get(FileStorage, kb.storage_instance_id)
    if storage is None:
        return None, None
    return build_storage_driver(storage.storage_type, storage.id, {}), storage


async def _collect_orphans(session, kb_id: int, driver) -> list[str]:
    """扫描该 KB 的 source 对象，返回「数据库无版本行」的 object_key 列表。"""
    root = Path(driver.root)
    prefix = root / f"knowledge-bases/{kb_id}/documents"
    if not prefix.exists():
        return []

    version_ids = {
        int(vid) for (vid,) in (await session.execute(select(DocumentVersion.id))).all()
    }

    orphans: list[str] = []
    for path in sorted(prefix.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        matched = _OBJECT_KEY_RE.match(rel)
        if not matched or int(matched.group("kb")) != kb_id:
            continue
        if int(matched.group("ver")) not in version_ids:
            orphans.append(rel)
    return orphans


async def main() -> None:
    if not KB_ID:
        raise SystemExit("用法: repair_kb_revision.py <kb_id> [--dry-run]")

    async with AsyncSessionLocal() as session:
        svc = KBDirectConfigService(session)

        # ---- 1. 配置回灌 → 重建修订 ----
        current = await svc.get_config(KB_ID)
        payload = KBDirectConfigPayload.model_validate(current)
        if not any(b.role == "embedding" for b in payload.model_bindings):
            cfg = await KnowledgeBaseConfig.get_for_kb(session, KB_ID)
            if cfg is None or cfg.embedding_config_id is None:
                raise SystemExit("配置行缺失或无 embedding 绑定，无法自动修复")
            payload.model_bindings.append(
                KBModelBindingPayload(role="embedding", config_id=cfg.embedding_config_id)
            )
            print(f"[repair] 注入 embedding 绑定 config_id={cfg.embedding_config_id}")

        existing = (
            await session.execute(
                select(KnowledgeIndexRevision).where(
                    KnowledgeIndexRevision.knowledge_base_id == KB_ID
                )
            )
        ).scalars().all()
        print(f"[repair] 现有修订数：{len(existing)}")

        if DRY_RUN:
            print("[dry-run] 跳过 save()（否则将重建索引修订）")
        else:
            result = await svc.save(KB_ID, payload)
            print(f"[repair] save() 完成：config_revision={result.config_revision}")

        # ---- 2. 状态纠正：ready → draft（无文档版本时；首个文档 queryable 晋升） ----
        kb = await session.get(KnowledgeBase, KB_ID)
        has_versions = (
            await session.execute(
                select(DocumentVersion.id).limit(1)
            )
        ).scalar_one_or_none()
        if has_versions is None and kb.status != "draft":
            print(f"[repair] 状态纠正：{kb.status} → draft（库内无文档版本）")
            if not DRY_RUN:
                kb.status = "draft"
                await session.commit()
        else:
            print(f"[repair] 状态保持 {kb.status}")

        # ---- 3. 孤儿对象清理 ----
        driver, storage = await _load_driver(session, KB_ID)
        if driver is None:
            print("[repair] 未绑定可用存储，跳过孤儿扫描")
            orphans: list[str] = []
        else:
            orphans = await _collect_orphans(session, KB_ID, driver)
        if not orphans:
            print("[repair] 无孤儿对象")
        for key in orphans:
            print(f"[repair] 孤儿对象：{key}")
        if orphans and not DRY_RUN:
            for key in orphans:
                await driver.delete(key)
            leftover = await _collect_orphans(session, KB_ID, driver)
            print(f"[repair] 已删除 {len(orphans)} 个孤儿对象，核验残留 {len(leftover)} 个")

        # ---- 4. 结果报告 ----
        if not DRY_RUN:
            revs = (
                await session.execute(
                    select(KnowledgeIndexRevision).where(
                        KnowledgeIndexRevision.knowledge_base_id == KB_ID
                    )
                )
            ).scalars().all()
            for rev in revs:
                print(
                    f"[report] 修订 r{rev.revision} id={rev.id} state={rev.state} "
                    f"manifest={rev.collection_manifest}"
                )
            kb = await session.get(KnowledgeBase, KB_ID)
            print(f"[report] KB 状态：{kb.status}")


if __name__ == "__main__":
    asyncio.run(main())

#!/usr/bin/env python3
"""存量数据一次性迁移：资源绑定改造 Phase 3。

可重复执行（幂等守卫）；重复运行不重复建数据。

步骤：
1. 连接实例补列：为历史 ai_vector_databases / ai_graph_stores 回填
   engine_type / connection_config / capabilities / enabled（以旧 parameters/uri 列为准）。
2. 运行时种子：从现有配置生成 knowledge_ingest / knowledge_graph 运行时草稿，
   校验通过后发布（v1），作为工作区推荐运行时。
3. 知识库反向补全：为每个 ready 知识库绑定加工运行时版本；
   主 Collection 回填 vector_store_id（按 studio_collection_metadata 的
   provider/vector_db_name 匹配连接实例）。
4. 待处理清单：无法自动匹配的记录输出人工确认列表。

用法::

    backend/.venv/bin/python backend/scripts/migrate_resource_binding.py [--dry-run]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

ENGINE_TYPE_BY_PROVIDER = {
    "milvus": "milvus",
    "pgvector": "pgvector",
    "postgresql": "pgvector",
    "dashvector": "dashvector",
    "chroma": "chroma",
}


def _params_to_config(parameters) -> dict:
    """旧 parameters 两种历史形态 → 平铺连接键值。"""
    config: dict = {}
    if isinstance(parameters, dict):
        config = dict(parameters)
    elif isinstance(parameters, list):
        for param in parameters:
            if isinstance(param, dict) and param.get("name"):
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                config[str(param["name"])] = value
    # 剔除 UI 渲染元数据键，只留连接语义
    return {
        k: v
        for k, v in config.items()
        if k not in ("type", "label") and v not in (None, "")
    }


async def migrate(dry_run: bool) -> int:
    from sqlmodel import select

    from foundation.domains.ai_config.models.graph_store import GraphStore
    from foundation.domains.ai_config.models.runtime_profile import (
        RuntimeProfile,
        RuntimeProfileBinding,
        RuntimeProfileVersion,
    )
    from foundation.domains.ai_config.models.vector_database import VectorDatabase
    from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
    from foundation.domains.pipeline.models.knowledge_base import (
        KnowledgeBase,
        KnowledgeBaseCollection,
    )
    from foundation.infra.database import AsyncSessionLocal
    from foundation.domains.pipeline.services.knowledge_base_runtime_service import (
        compute_runtime_fingerprint,
    )

    manual_tasks: list[str] = []
    async with AsyncSessionLocal() as session:
        # ---- 1. 连接实例补列 ----
        vector_rows = (await session.execute(select(VectorDatabase))).scalars().all()
        for row in vector_rows:
            engine_type = ENGINE_TYPE_BY_PROVIDER.get((row.provider or "").lower(), "milvus")
            changed = False
            if not getattr(row, "engine_type", None):
                row.engine_type = engine_type
                changed = True
            elif row.engine_type != engine_type and row.connection_config in (None, {},) and not row.capabilities:
                # 从未迁移过的行（新列为空默认值）：按 provider 矫正
                row.engine_type = engine_type
                changed = True
            if not row.connection_config:
                row.connection_config = _params_to_config(row.parameters)
                changed = True
            capabilities = row.capabilities or {}
            if not capabilities:
                capabilities = {"hybrid": True} if row.hybrid_support == "native" else {}
                row.capabilities = capabilities
                changed = True
            if changed:
                manual_tasks.append(f"向量实例补列: #{row.id} {row.vector_db_name} → {engine_type}")
        graph_rows = (await session.execute(select(GraphStore))).scalars().all()
        for row in graph_rows:
            changed = False
            if not getattr(row, "engine_type", None):
                row.engine_type = "neo4j"
                changed = True
            if not row.connection_config:
                row.connection_config = {"uri": row.uri, "database": row.database}
                changed = True
            if changed:
                manual_tasks.append(f"图实例补列: #{row.id} {row.name}")
        if not dry_run:
            await session.commit()

        # ---- 2. 运行时种子（幂等：按 profile 名守卫） ----
        seed_profiles: list[tuple[str, str, list[tuple[str, str, int]], dict]] = []
        primary_vector = next(
            (r for r in vector_rows if not r.deleted_flag and r.vector_db_name == "Milvus"),
            None,
        ) or next((r for r in vector_rows if not r.deleted_flag), None)
        from foundation.domains.ai_config.models.embedding_config import (
            EmbeddingConfig as EmbeddingConfigRef,
        )
        embedding = (
            await session.execute(
                select(EmbeddingConfigRef).where(
                    EmbeddingConfigRef.is_enabled == True,  # noqa: E712
                    EmbeddingConfigRef.deleted_flag == False,  # noqa: E712
                )
            )
        ).scalars().first()
        graph_store_row = next((g for g in graph_rows if not g.deleted_flag), None)

        if primary_vector is not None and embedding is not None:
            seed_profiles.append(
                (
                    "工作区推荐 · 数据加工 v1",
                    "knowledge_ingest",
                    [
                        ("embedding", "embedding_config", embedding.id),
                        ("vector_store", "vector_store", primary_vector.id),
                    ],
                    {},
                )
            )
        if graph_store_row is not None:
            seed_profiles.append(
                (
                    "工作区推荐 · 图谱 v1",
                    "knowledge_graph",
                    [("graph_store", "graph_store", graph_store_row.id)],
                    {},
                )
            )

        published_versions: dict[str, int] = {}
        for name, scope, bindings, settings in seed_profiles:
            existing = (
                await session.execute(
                    select(RuntimeProfile).where(
                        RuntimeProfile.name == name, RuntimeProfile.deleted_flag == False  # noqa: E712
                    )
                )
            ).scalars().first()
            if existing is not None and existing.current_version_id:
                published_versions[scope] = existing.current_version_id
                continue
            if existing is None:
                existing = RuntimeProfile(name=name, scope=scope, description="存量迁移自动生成")
                session.add(existing)
                await session.flush()
            version = RuntimeProfileVersion(
                profile_id=existing.id, version=1, state="published",
                settings=settings, published_at=__import__("datetime").datetime.now(),
            )
            session.add(version)
            await session.flush()
            for role, rtype, rid in bindings:
                session.add(
                    RuntimeProfileBinding(
                        version_id=version.id, role=role, resource_type=rtype, resource_id=rid
                    )
                )
            existing.current_version_id = version.id
            session.add(existing)
            published_versions[scope] = version.id
            manual_tasks.append(f"发布运行时: {name} (version #{version.id})")
        if not dry_run:
            await session.commit()

        # ---- 3. 主 Collection 回填 vector_store_id + KB 绑定运行时 ----
        vector_by_name = {
            (r.provider.lower(), r.vector_db_name): r
            for r in vector_rows
            if not r.deleted_flag
        }
        kb_bindings = (await session.execute(select(KnowledgeBaseCollection))).scalars().all()
        for binding in kb_bindings:
            if getattr(binding, "vector_store_id", None):
                continue
            meta = (
                await session.execute(
                    select(CollectionMetadata).where(
                        CollectionMetadata.id == binding.collection_metadata_id
                    )
                )
            ).scalars().first()
            if meta is None:
                continue
            match = vector_by_name.get((meta.provider.lower(), meta.vector_db_name))
            if match is None:
                # 厂商标记漂移（如 Zilliz/Milvus）：回退按向量库名精确匹配
                match = next(
                    (r for r in vector_rows
                     if not r.deleted_flag and r.vector_db_name == meta.vector_db_name),
                    None,
                )
                if match is not None:
                    manual_tasks.append(
                        f"[降级匹配] {meta.provider}/{meta.vector_db_name} → 按库名命中 #{match.id}（请人工核对）"
                    )
            if match is not None:
                binding.vector_store_id = match.id
                session.add(binding)
                manual_tasks.append(
                    f"主 Collection 回填: kb#{binding.knowledge_base_id} → 向量实例 #{match.id} {match.vector_db_name}"
                )
            else:
                manual_tasks.append(
                    f"[待人工确认] Collection {meta.provider}/{meta.vector_db_name}/{meta.collection_name} 无法匹配向量存储实例"
                )
        if not dry_run:
            await session.commit()

        if published_versions.get("knowledge_ingest"):
            kbs = (
                await session.execute(
                    select(KnowledgeBase).where(KnowledgeBase.deleted_flag == False)  # noqa: E712
                )
            ).scalars().all()
            for kb in kbs:
                if kb.ingest_runtime_version_id:
                    continue
                kb.ingest_runtime_version_id = published_versions["knowledge_ingest"]
                if embedding is not None and primary_vector is not None:
                    kb.runtime_fingerprint = compute_runtime_fingerprint(
                        embedding.id, embedding.model_name, None, None,
                        primary_vector.id, "v1", None, False, None,
                    )
                session.add(kb)
                manual_tasks.append(f"知识库绑定加工运行时: #{kb.id} {kb.name}")
        if not dry_run:
            await session.commit()

    print("=== 迁移完成 ===" if not dry_run else "=== DRY-RUN（未写库）===")
    for task in manual_tasks:
        print(" -", task)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只输出计划，不写库")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(migrate(args.dry_run)))

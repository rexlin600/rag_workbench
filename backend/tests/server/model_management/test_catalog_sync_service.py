"""目录同步服务行为测试（sync_model_catalog / sync_provider_profile）。

覆盖：不常见厂商排除、显示名中英文口径、按 provider 名称排序入库、
存量库增量对齐（英文显示名刷新 + 被排除厂商下线）与重复同步幂等。
"""

from __future__ import annotations

import re

import pytest
from sqlalchemy import select, text

from foundation.domains.ai_config.models.model_catalog import ModelCatalog
from foundation.domains.ai_config.models.provider_profile import ProviderProfile
from foundation.domains.ai_config.services.catalog_sync_service import (
    EXCLUDED_PROVIDERS,
    GENERIC_DISPLAY_NAME,
    CatalogSyncService,
    _load_builtin_docs,
    to_catalog_item,
)

pytestmark = pytest.mark.asyncio


def _builtin_provider_ids() -> list[str]:
    providers, _ = _load_builtin_docs()
    return sorted(set(providers) - EXCLUDED_PROVIDERS)


async def test_sync_excludes_uncommon_providers(db_session):
    """排除厂商不进入两表；保留厂商 = 内置定义 - EXCLUDED_PROVIDERS。"""
    stats = await CatalogSyncService(db_session).sync_catalog()
    assert stats["model_count"] > 0

    catalog_providers = {
        row.provider
        for row in (await db_session.execute(select(ModelCatalog))).scalars().all()
    }
    assert EXCLUDED_PROVIDERS.isdisjoint(catalog_providers)
    # 模型表厂商 = 保留厂商中有固定 id 模型的（generic 仅通配家族条目，不入模型表）
    _, catalog = _load_builtin_docs()
    expected = {
        provider
        for provider, entries in catalog.items()
        if provider not in EXCLUDED_PROVIDERS
        and any(e.get("id") and not e.get("deprecated") for e in entries)
    }
    assert catalog_providers == expected


async def test_profiles_sorted_by_provider_name_and_display_names(db_session):
    """档案按 provider 名称排序入库；显示名国内中文、国外英文、generic 固定文案。"""
    await CatalogSyncService(db_session).sync_catalog()

    # SQLite 自然序 = 插入序，验证「排序入库」本身
    inserted = [
        row[0]
        for row in (
            await db_session.execute(text("SELECT provider FROM sync_provider_profile"))
        ).all()
    ]
    assert inserted == sorted(_builtin_provider_ids())

    rows = {
        row.provider: row
        for row in (
            await db_session.execute(select(ProviderProfile))
        ).scalars().all()
    }
    assert EXCLUDED_PROVIDERS.isdisjoint(rows)
    assert rows["generic"].display_name == GENERIC_DISPLAY_NAME
    assert rows["aliyun"].display_name == "阿里云百炼"
    assert rows["zhipu"].display_name == "智谱"
    assert rows["deepseek"].display_name == "DeepSeek"
    assert rows["milvus"].display_name == "Milvus"
    assert rows["tavily"].display_name == "Tavily"
    assert rows["openai"].display_name == "OpenAI"
    assert rows["anthropic"].display_name == "Anthropic"
    # 所有同步档案的展示名禁止混合中文与拉丁字母；中文/英文品牌任选其一。
    assert not [
        row.display_name
        for row in rows.values()
        if re.search(r"[\u4e00-\u9fff]", row.display_name or "")
        and re.search(r"[A-Za-z]", row.display_name or "")
    ]


async def test_sync_idempotent_no_duplicates(db_session):
    """重复同步不产生重复行（档案 upsert、模型按 model_key 对齐）。"""
    service = CatalogSyncService(db_session)
    await service.sync_catalog()
    first = len((await db_session.execute(select(ProviderProfile))).scalars().all())
    await service.sync_catalog()
    second = len((await db_session.execute(select(ProviderProfile))).scalars().all())
    assert first == second == len(_builtin_provider_ids())


async def test_sync_embedding_dimensions(db_session):
    """内置目录嵌入模型维度列表随同步入库，目录出参透传（列表从大到小排序）。"""
    await CatalogSyncService(db_session).sync_catalog()

    row = (
        await db_session.execute(
            select(ModelCatalog).where(
                ModelCatalog.model_key == "aliyun/text-embedding-v4"
            )
        )
    ).scalar_one()
    assert row.output_vector_sizes == [2048, 1536, 1024, 768, 512, 256, 128, 64]

    item = to_catalog_item(row)
    assert item.dimensions == row.output_vector_sizes
    # dimension 字段保持目录默认维度（1024），与降序列表首元素（最大维度 2048）解耦
    assert row.output_vector_size == item.dimension == 1024
    assert max(item.dimensions) == 2048


async def test_ensure_seeded_refreshes_legacy_embedding_dimensions(db_session):
    """存量库（维度列表列为空）经 ensure_seeded 定向补齐，无需全量重同步。"""
    db_session.add(
        ModelCatalog(
            model_key="aliyun/text-embedding-v4",
            provider="aliyun",
            display_name="Tongyi text-embedding-v4",
            mode="embedding",
            status="active",
        )
    )
    await db_session.flush()

    await CatalogSyncService(db_session).ensure_seeded()

    row = (
        await db_session.execute(
            select(ModelCatalog).where(
                ModelCatalog.model_key == "aliyun/text-embedding-v4"
            )
        )
    ).scalar_one()
    assert row.output_vector_sizes == [2048, 1536, 1024, 768, 512, 256, 128, 64]


async def test_ensure_seeded_refreshes_legacy_channel_fields(db_session):
    """存量行缺窗口/计费/模态时经 ensure_seeded 定向补齐（不重跑全量同步）。"""
    db_session.add(
        ModelCatalog(
            model_key="aliyun/qwen3-rerank",
            provider="aliyun",
            display_name="Qwen3 Rerank",
            mode="rerank",
            status="active",
        )
    )
    db_session.add(
        ModelCatalog(
            model_key="minimax/MiniMax-M2.1-highspeed",
            provider="minimax",
            display_name="MiniMax M2.1 Highspeed",
            mode="chat",
            status="active",
        )
    )
    await db_session.flush()

    await CatalogSyncService(db_session).ensure_seeded()

    rerank = (
        await db_session.execute(
            select(ModelCatalog).where(
                ModelCatalog.model_key == "aliyun/qwen3-rerank"
            )
        )
    ).scalar_one()
    assert rerank.context_window == 4000
    assert rerank.input_modalities == ["text"]
    assert rerank.pricing_raw["cost"]["input"] == 0.1
    assert rerank.display_name == "Qwen3 Rerank"  # 本地列不被覆盖

    chat = (
        await db_session.execute(
            select(ModelCatalog).where(
                ModelCatalog.model_key == "minimax/MiniMax-M2.1-highspeed"
            )
        )
    ).scalar_one()
    assert chat.pricing_raw["cost"]["cache_read"] == 0.03


async def test_ensure_seeded_aligns_legacy_profiles(db_session):
    """存量库（英文显示名 + 被排除厂商）经 ensure_seeded 增量对齐。"""
    # 模拟旧版首灌：英文显示名、包含现被排除的 azure_openai 与其目录模型
    db_session.add(
        ProviderProfile(
            provider="azure_openai", display_name="Azure OpenAI", status="active"
        )
    )
    db_session.add(
        ProviderProfile(
            provider="aliyun", display_name="Alibaba Cloud DashScope", status="active"
        )
    )
    db_session.add(
        ModelCatalog(
            model_key="azure_openai/gpt-5.5",
            provider="azure_openai",
            display_name="GPT-5.5",
            status="active",
        )
    )
    await db_session.flush()

    await CatalogSyncService(db_session).ensure_seeded()

    rows = {
        row.provider: row
        for row in (
            await db_session.execute(select(ProviderProfile))
        ).scalars().all()
    }
    active = {pid for pid, row in rows.items() if row.status == "active"}
    assert active == set(_builtin_provider_ids())
    assert rows["azure_openai"].status == "deprecated"  # 存量行保留、标弃用
    assert rows["aliyun"].display_name == "阿里云百炼"
    assert rows["generic"].display_name == GENERIC_DISPLAY_NAME

    legacy_model = (
        await db_session.execute(
            select(ModelCatalog).where(ModelCatalog.model_key == "azure_openai/gpt-5.5")
        )
    ).scalar_one()
    assert legacy_model.status == "deprecated"

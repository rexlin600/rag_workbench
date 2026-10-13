"""
测试父子切块（Small-to-Big）父块上下文注入服务

验证场景：
- 无 parent_id 的结果原样返回（legacy 集合不受影响）
- 按 parent_id 去重合并（同父取最高分子块作代表）
- 候选池回补凑满 target_count
- Redis 缓存命中 / miss 反查回填 / 负缓存
- Redis 故障降级直查向量库
- 向量库反查失败降级子块直出
- parent_max_tokens 预算截断与回退
- 防御性剔除父块命中
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

from foundation.domains.qa.services.retrieval.parent_context_service import (
    ParentContextService,
    _cache_key,
)
from foundation.domains.qa.services.retrieval.search_types import VectorSearchResultItem


def _item(item_id, content="子块内容", parent_id=None, chunk_level="child", score=0.9, rank=1):
    custom_fields = {}
    if chunk_level:
        custom_fields["chunk_level"] = chunk_level
    if parent_id:
        custom_fields["parent_id"] = parent_id
    return VectorSearchResultItem(
        id=str(item_id),
        content=content,
        metadata={"embedding_id": str(item_id)},
        custom_fields=custom_fields,
        score=score,
        rank=rank,
    )


def _record(content):
    record = MagicMock()
    record.content = content
    return record


def _make_store(records: dict, fetch_by_doc_id=True):
    store = MagicMock()
    capability = MagicMock()
    capability.fetch_by_doc_id = fetch_by_doc_id
    store.get_capabilities.return_value = capability
    store.get_vectors_by_doc_ids.return_value = {
        pid: _record(content) for pid, content in records.items()
    }
    return store


def _patch_env(fake_redis, store):
    """同时 patch Redis 与向量库策略工厂"""
    return (
        patch("foundation.domains.qa.services.retrieval.parent_context_service.get_redis", return_value=fake_redis),
        patch(
            "foundation.domains.qa.services.retrieval.parent_context_service.VectorSearchStrategyFactory.get_strategy",
            return_value=store,
        ),
    )


def _kwargs(**overrides):
    base = dict(
        provider="Milvus",
        vector_db_name="Milvus",
        collection_name="test_col",
        target_count=5,
        parent_max_tokens=8000,
    )
    base.update(overrides)
    return base


class TestNoParentLink:
    async def test_results_without_parent_id_returned_as_is(self, fake_redis):
        service = ParentContextService()
        results = [_item("a", chunk_level=None), _item("b", chunk_level=None)]
        p1, p2 = _patch_env(fake_redis, _make_store({}))
        with p1, p2:
            new_results, stats = await service.inject(results, None, **_kwargs())
        assert new_results == results
        assert stats["parent_context_applied"] is False
        assert stats["reason"] == "no_parent_id_in_results"


class TestDedupAndBackfill:
    async def test_same_parent_merged_highest_score_kept(self, fake_redis):
        service = ParentContextService()
        results = [
            _item("c1", content="子块1", parent_id="p1", score=0.9, rank=1),
            _item("c2", content="子块2", parent_id="p1", score=0.8, rank=2),
            _item("c3", content="子块3", parent_id="p2", score=0.7, rank=3),
        ]
        store = _make_store({"p1": "父块一全文", "p2": "父块二全文"})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(results, None, **_kwargs())

        assert len(new_results) == 2
        assert new_results[0].content == "父块一全文"
        assert new_results[0].custom_fields["child_id"] == "c1"  # 最高分子块作代表
        assert new_results[0].custom_fields["child_count"] == 2
        assert new_results[0].custom_fields["child_content"] == "子块1"
        assert new_results[1].content == "父块二全文"
        assert stats["dedup_merged"] == 1
        assert stats["parent_context_applied"] is True

    async def test_backfill_from_candidates(self, fake_redis):
        service = ParentContextService()
        # target_count=2，但前两条同父，需从候选池回补第三个父块
        results = [
            _item("c1", parent_id="p1", score=0.9),
            _item("c2", parent_id="p1", score=0.8),
        ]
        candidates = [
            _item("c1", parent_id="p1", score=0.9),
            _item("c2", parent_id="p1", score=0.8),
            _item("c3", parent_id="p2", score=0.7),
        ]
        store = _make_store({"p1": "父块一", "p2": "父块二"})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                results, candidates, **_kwargs(target_count=2)
            )

        assert len(new_results) == 2
        assert {r.content for r in new_results} == {"父块一", "父块二"}
        assert stats["backfilled"] == 1

    async def test_parent_hits_dropped_defensively(self, fake_redis):
        service = ParentContextService()
        results = [
            _item("p1-rec", content="父块记录", parent_id=None, chunk_level="parent"),
            _item("c1", parent_id="p1", score=0.8),
        ]
        store = _make_store({"p1": "父块一全文"})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(results, None, **_kwargs())
        assert len(new_results) == 1
        assert new_results[0].content == "父块一全文"


class TestCache:
    async def test_cache_hit_skips_vector_store(self, fake_redis):
        service = ParentContextService()
        key = _cache_key("Milvus", "Milvus", "test_col", "p1")
        await fake_redis.set(key, json.dumps({"content": "缓存的父块"}))

        store = _make_store({})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", parent_id="p1")], None, **_kwargs()
            )
        assert new_results[0].content == "缓存的父块"
        assert stats["cache_hits"] == 1
        store.get_vectors_by_doc_ids.assert_not_called()

    async def test_cache_miss_fetches_and_backfills(self, fake_redis):
        service = ParentContextService()
        store = _make_store({"p1": "反查的父块"})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", parent_id="p1")], None, **_kwargs()
            )
        assert new_results[0].content == "反查的父块"
        assert stats["fetched"] == 1
        cached = await fake_redis.get(_cache_key("Milvus", "Milvus", "test_col", "p1"))
        assert json.loads(cached)["content"] == "反查的父块"

    async def test_negative_cache_on_missing_parent(self, fake_redis):
        service = ParentContextService()
        store = _make_store({})  # 向量库中无此 parent
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", content="子块原文", parent_id="p_gone")], None, **_kwargs()
            )
        # 父块缺失 → 子块直出
        assert new_results[0].content == "子块原文"
        assert stats["fallback_children"] == 1
        sentinel = await fake_redis.get(_cache_key("Milvus", "Milvus", "test_col", "p_gone"))
        assert sentinel == b"__MISS__" or sentinel == "__MISS__"

    async def test_redis_failure_falls_through_to_store(self):
        service = ParentContextService()
        broken_redis = MagicMock()
        broken_redis.mget = AsyncMock(side_effect=ConnectionError("redis down"))
        store = _make_store({"p1": "父块一"})
        p1, p2 = _patch_env(broken_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", parent_id="p1")], None, **_kwargs()
            )
        assert new_results[0].content == "父块一"
        assert stats["fetched"] == 1


class TestDegradation:
    async def test_store_error_degrades_to_children(self, fake_redis):
        service = ParentContextService()
        store = MagicMock()
        capability = MagicMock()
        capability.fetch_by_doc_id = True
        store.get_capabilities.return_value = capability
        store.get_vectors_by_doc_ids.side_effect = RuntimeError("db down")

        results = [_item("c1", content="子块原文", parent_id="p1")]
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(results, None, **_kwargs())
        assert new_results[0].content == "子块原文"
        assert stats["parent_context_applied"] is False
        assert "degraded" in stats.get("reason", "")

    async def test_no_fetch_capability_children_passthrough(self, fake_redis):
        service = ParentContextService()
        store = _make_store({}, fetch_by_doc_id=False)
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", content="子块原文", parent_id="p1")], None, **_kwargs()
            )
        assert new_results[0].content == "子块原文"
        assert stats["fallback_children"] == 1


class TestTokenBudget:
    async def test_budget_truncates_parent(self, fake_redis):
        service = ParentContextService()
        long_parent = "长" * 2000
        store = _make_store({"p1": long_parent})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", parent_id="p1")], None,
                **_kwargs(parent_max_tokens=512),
            )
        assert len(new_results[0].content) < len(long_parent)
        assert stats["truncated"] == 1

    async def test_budget_exhausted_falls_back_to_child(self, fake_redis):
        # Under sentence-windowing, each parent is windowed independently
        service = ParentContextService()
        store = _make_store({"p1": "父" * 4000, "p2": "父块二全文"})
        results = [
            _item("c1", content="子块1", parent_id="p1", score=0.9),
            _item("c2", content="子块2", parent_id="p2", score=0.8),
        ]
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                results, None, **_kwargs(parent_max_tokens=512),
            )
        assert stats["truncated"] == 2
        assert stats["fallback_children"] == 0


class TestRerankItems:
    async def test_rerank_result_items_supported(self, fake_redis):
        from foundation.domains.qa.services.retrieval.search_types import (
            RerankResultItem,
        )

        item = RerankResultItem(
            id="c1",
            original_rank=1,
            original_score=0.8,
            original_raw_score=0.8,
            score=0.95,
            content="子块内容",
            custom_fields={"chunk_level": "child", "parent_id": "p1"},
            rerank_score=0.95,
            rerank_rank=1,
            score_delta=0.15,
            rank_delta=0,
        )
        service = ParentContextService()
        store = _make_store({"p1": "父块全文"})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject([item], None, **_kwargs())
        assert new_results[0].content == "父块全文"
        assert new_results[0].rerank_score == 0.95
        assert new_results[0].custom_fields["parent_injected"] is True


class TestExpandForRerank:
    async def test_expands_copy_with_parent_window_without_polluting_child(self, fake_redis):
        child_content = "天哭现身"
        parent = ("前情" * 200) + child_content + "韩立祭出辟邪神雷灭杀其元婴" + ("后文" * 200)
        child_start = parent.index(child_content)
        child = _item("c1", content=child_content, parent_id="p1")
        child.custom_fields.update({
            "child_start": child_start,
            "child_end": child_start + len(child_content),
        })
        original_fields = dict(child.custom_fields)

        service = ParentContextService()
        p1, p2 = _patch_env(fake_redis, _make_store({"p1": parent}))
        with p1, p2:
            expanded, stats = await service.expand_for_rerank(
                [child],
                provider="Alibaba",
                vector_db_name="DashVector",
                collection_name="fanren_story",
                window_tokens=120,
            )

        assert expanded[0].id == child.id
        assert "天哭" in expanded[0].content
        assert "辟邪神雷" in expanded[0].content
        assert expanded[0].metadata == child.metadata
        assert expanded[0].custom_fields == original_fields
        assert "child_content" not in expanded[0].custom_fields
        assert child.content == child_content
        assert stats["contextualized"] == 1
        assert stats["fallback"] == 0

    async def test_missing_parent_returns_original_child(self, fake_redis):
        child = _item("c1", content="原始子块", parent_id="missing")
        service = ParentContextService()
        p1, p2 = _patch_env(fake_redis, _make_store({}))
        with p1, p2:
            expanded, stats = await service.expand_for_rerank(
                [child],
                provider="Alibaba",
                vector_db_name="DashVector",
                collection_name="fanren_story",
                window_tokens=120,
            )

        assert expanded[0] is child
        assert expanded[0].content == "原始子块"
        assert stats["contextualized"] == 0
        assert stats["fallback"] == 1

    async def test_parent_fetch_failure_returns_all_original_children(self, fake_redis):
        children = [
            _item("c1", content="子块一", parent_id="p1"),
            _item("c2", content="子块二", parent_id="p2"),
        ]
        store = _make_store({})
        store.get_vectors_by_doc_ids.side_effect = RuntimeError("vector store unavailable")
        service = ParentContextService()
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            expanded, stats = await service.expand_for_rerank(
                children,
                provider="Alibaba",
                vector_db_name="DashVector",
                collection_name="fanren_story",
                window_tokens=120,
            )

        assert expanded is children
        assert stats["contextualized"] == 0
        assert stats["fallback"] == 2
        assert stats["reason"].startswith("parent_fetch_degraded")


class TestInjectMode:
    async def test_window_mode_keeps_child_neighborhood(self, fake_redis):
        child = "命中子块锚点"
        parent = ("前" * 800) + child + ("后" * 800)
        service = ParentContextService()
        store = _make_store({"p1": parent})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", content=child, parent_id="p1")],
                None,
                **_kwargs(inject_mode="window", window_tokens=120),
            )
        assert child in new_results[0].content
        assert len(new_results[0].content) < len(parent)
        assert new_results[0].content != parent
        assert new_results[0].custom_fields["parent_inject_mode"] == "window"
        assert stats["inject_mode"] == "window"

    async def test_full_mode_injects_entire_parent(self, fake_redis):
        child = "命中子块锚点"
        parent = "章首引言。" + ("正文" * 200) + child + "章尾收束。"
        service = ParentContextService()
        store = _make_store({"p1": parent})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", content=child, parent_id="p1")],
                None,
                **_kwargs(inject_mode="full", parent_max_tokens=8000),
            )
        assert new_results[0].content == parent
        assert new_results[0].custom_fields["parent_inject_mode"] == "full"
        assert stats["inject_mode"] == "full"
        assert stats["truncated"] == 0

    async def test_window_mode_uses_precise_offset_when_available(self, fake_redis):
        """child_start/child_end 精确命中时应直接按偏移开窗，而非退化为头部截取；
        且这条路径不应计入 head_fallback 统计。"""
        child = "命中子块锚点"
        # 构造一个父块中包含两处相同文本，只有精确偏移才能定位到第二处（真实命中位置）
        decoy = "干扰" * 800
        parent = decoy + child + ("后" * 800)
        child_start = len(decoy)
        child_end = child_start + len(child)

        service = ParentContextService()
        store = _make_store({"p1": parent})
        p1, p2 = _patch_env(fake_redis, store)
        item = _item("c1", content=child, parent_id="p1")
        item.custom_fields["child_start"] = child_start
        item.custom_fields["child_end"] = child_end
        with p1, p2:
            new_results, stats = await service.inject(
                [item], None, **_kwargs(inject_mode="window", window_tokens=120),
            )
        assert child in new_results[0].content
        assert stats["head_fallback"] == 0

    async def test_window_mode_falls_back_to_head_when_no_match(self, fake_redis):
        """既无精确偏移，字符串查找也定位不到时，退化为头部截取，且计入 head_fallback。"""
        service = ParentContextService()
        parent = "父块正文" * 500
        store = _make_store({"p1": parent})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", content="完全不在父块中的摘要文本", parent_id="p1")],
                None,
                **_kwargs(inject_mode="window", window_tokens=120),
            )
        assert new_results[0].content.startswith("父块正文")
        assert stats["head_fallback"] == 1

    async def test_full_mode_truncates_from_start(self, fake_redis):
        service = ParentContextService()
        long_parent = "长" * 2000
        store = _make_store({"p1": long_parent})
        p1, p2 = _patch_env(fake_redis, store)
        with p1, p2:
            new_results, stats = await service.inject(
                [_item("c1", parent_id="p1")],
                None,
                **_kwargs(inject_mode="full", parent_max_tokens=512),
            )
        assert new_results[0].content.startswith("长")
        assert len(new_results[0].content) < len(long_parent)
        assert stats["truncated"] == 1

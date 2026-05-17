"""
QAConfigResolver TTL 缓存单元测试

覆盖场景：
- 首次调用命中数据库
- TTL 内第二次调用命中缓存（返回同一对象）
- invalidate_qa_config_cache() 后强制重查数据库
- TTL 过期后强制重查数据库
"""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import src.services.config.qa_config_resolver as resolver_module
from src.services.config.qa_config_resolver import (
    QAConfigResolver,
    invalidate_qa_config_cache,
)


def _make_mock_llm():
    m = MagicMock()
    m.provider = "openai"
    m.model_name = "gpt-4o"
    m.id = 1
    return m


def _make_session(llm_mock=None):
    if llm_mock is None:
        llm_mock = _make_mock_llm()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = llm_mock
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_result)
    return mock_session


def _make_qa_defaults():
    cfg = MagicMock()
    cfg.answer_llm_config = {"llm_config_id": 1, "prompt_template_mode": "custom"}
    cfg.evaluation_llm_config = {"llm_config_id": 1, "prompt_template_mode": "custom"}
    cfg.fast_llm_config = {"llm_config_id": 2}
    cfg.retrieval_config = {}
    cfg.memory_config = {}
    return cfg


class TestQAConfigCache:
    def setup_method(self):
        invalidate_qa_config_cache()

    def teardown_method(self):
        invalidate_qa_config_cache()

    @pytest.mark.asyncio
    async def test_first_call_hits_db(self):
        resolver = QAConfigResolver(_make_session())
        mock_record = _make_qa_defaults()

        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ) as mock_get:
            await resolver.resolve_active()
            assert mock_get.call_count == 1

    @pytest.mark.asyncio
    async def test_second_call_within_ttl_uses_cache(self):
        resolver = QAConfigResolver(_make_session())
        mock_record = _make_qa_defaults()

        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ) as mock_get:
            result1 = await resolver.resolve_active()
            result2 = await resolver.resolve_active()
            # DB queried only once
            assert mock_get.call_count == 1
            # Same cached object returned
            assert result1 is result2

    @pytest.mark.asyncio
    async def test_invalidate_forces_db_requery(self):
        resolver = QAConfigResolver(_make_session())
        mock_record = _make_qa_defaults()

        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ) as mock_get:
            await resolver.resolve_active()
            invalidate_qa_config_cache()
            await resolver.resolve_active()
            assert mock_get.call_count == 2

    @pytest.mark.asyncio
    async def test_ttl_expiry_forces_db_requery(self):
        resolver = QAConfigResolver(_make_session())
        mock_record = _make_qa_defaults()

        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ) as mock_get:
            base_time = 1000.0
            with patch("time.monotonic", return_value=base_time):
                await resolver.resolve_active()
            assert mock_get.call_count == 1

            expired_time = base_time + resolver_module._CACHE_TTL + 1
            with patch("time.monotonic", return_value=expired_time):
                await resolver.resolve_active()
            assert mock_get.call_count == 2

    @pytest.mark.asyncio
    async def test_cache_stores_result_after_first_call(self):
        resolver = QAConfigResolver(_make_session())
        mock_record = _make_qa_defaults()

        assert resolver_module._resolved_cache is None

        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ):
            await resolver.resolve_active()

        assert resolver_module._resolved_cache is not None
        cached_result, expire_at = resolver_module._resolved_cache
        assert expire_at > 0

    @pytest.mark.asyncio
    async def test_invalidate_clears_module_cache_variable(self):
        resolver = QAConfigResolver(_make_session())
        mock_record = _make_qa_defaults()

        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ):
            await resolver.resolve_active()

        assert resolver_module._resolved_cache is not None
        invalidate_qa_config_cache()
        assert resolver_module._resolved_cache is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

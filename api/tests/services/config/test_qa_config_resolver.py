"""Unit tests for QAConfigResolver (resolve_active, cache, and error paths)."""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.models.llm_config import LLMConfig
from src.schemas.config.qa_config_sections import (
    AnswerLLMConfig,
    FastLLMConfig,
    MemoryConfig,
    RetrievalConfig,
)
from src.services.config import qa_config_resolver as resolver_module
from src.services.config.qa_config_resolver import (
    QAConfigResolver,
    ResolvedQAConfig,
    invalidate_qa_config_cache,
)


def _mock_result(value):
    """Return a mock execute() result whose scalar_one_or_none() returns value."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _make_mock_llm(id: int = 1):
    llm = MagicMock(spec=LLMConfig)
    llm.id = id
    llm.provider = "openai"
    llm.model_name = "gpt-4"
    llm.is_enabled = True
    llm.deleted_flag = False
    return llm


def _make_qa_defaults(**overrides):
    cfg = MagicMock()
    cfg.answer_llm_config = overrides.get("answer_llm_config", {
        "llm_config_id": 1,
        "prompt_template_mode": "system",
        "prompt_template_id": 1,
        "llm_parameters": {"temperature": 1},
    })
    cfg.fast_llm_config = overrides.get("fast_llm_config", {
        "llm_config_id": 2,
        "llm_parameters": {"temperature": 0.2},
    })
    # RetrievalConfig validation: rerank_threshold >= similarity_threshold
    cfg.retrieval_config = overrides.get("retrieval_config", {
        "retrieve_n": 100,
        "top_k": 30,
        "similarity_threshold": 0.5,
        "enable_rerank": False,
        "rerank_top_n": 20,
        "rerank_threshold": 0.6,
    })
    cfg.memory_config = overrides.get("memory_config", {
        "enabled": True,
        "related_top_n": 6,
    })
    cfg.evaluation_llm_config = overrides.get("evaluation_llm_config", {
        "llm_config_id": 1,
        "prompt_template_mode": "custom",
        "llm_parameters": {"temperature": 1},
    })
    return cfg


# ---------------------------------------------------------------------------
# resolve_active - cache tests
# ---------------------------------------------------------------------------

class TestCache:
    def setup_method(self):
        invalidate_qa_config_cache()

    def teardown_method(self):
        invalidate_qa_config_cache()

    @pytest.mark.asyncio
    async def test_first_call_hits_db(self, resolver):
        mock_record = _make_qa_defaults()
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ):
            # Query order: answer_prompt, answer_llm, eval_llm, fast_llm
            resolver.session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),           # answer prompt template
                    _mock_result(_make_mock_llm(id=1)),  # answer llm
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(_make_mock_llm(id=2)),  # fast llm
                ]
            )
            await resolver.resolve_active()
            assert resolver_module._resolved_cache is not None

    @pytest.mark.asyncio
    async def test_second_call_within_ttl_uses_cache(self, resolver):
        mock_record = _make_qa_defaults()
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ) as mock_get:
            resolver.session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),
                    _mock_result(_make_mock_llm(id=1)),
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(_make_mock_llm(id=2)),
                ]
            )
            await resolver.resolve_active()
            await resolver.resolve_active()
            assert mock_get.call_count == 1

    @pytest.mark.asyncio
    async def test_invalidate_forces_db_requery(self, resolver):
        mock_record = _make_qa_defaults()
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ) as mock_get:
            resolver.session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),
                    _mock_result(_make_mock_llm(id=1)),
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(_make_mock_llm(id=2)),
                ]
            )
            await resolver.resolve_active()
            invalidate_qa_config_cache()
            resolver.session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),
                    _mock_result(_make_mock_llm(id=1)),
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(_make_mock_llm(id=2)),
                ]
            )
            await resolver.resolve_active()
            assert mock_get.call_count == 2

    @pytest.mark.asyncio
    async def test_ttl_expiry_forces_db_requery(self, resolver):
        mock_record = _make_qa_defaults()
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ) as mock_get:
            base_time = 1000.0
            with patch("time.monotonic", return_value=base_time):
                resolver.session.execute = AsyncMock(
                    side_effect=[
                        _mock_result(MagicMock()),
                        _mock_result(_make_mock_llm(id=1)),
                        _mock_result(_make_mock_llm(id=1)),  # eval llm
                        _mock_result(_make_mock_llm(id=2)),
                    ]
                )
                await resolver.resolve_active()
            assert mock_get.call_count == 1

            expired_time = base_time + resolver_module._CACHE_TTL + 1
            with patch("time.monotonic", return_value=expired_time):
                resolver.session.execute = AsyncMock(
                    side_effect=[
                        _mock_result(MagicMock()),
                        _mock_result(_make_mock_llm(id=1)),
                        _mock_result(_make_mock_llm(id=1)),  # eval llm
                        _mock_result(_make_mock_llm(id=2)),
                    ]
                )
                await resolver.resolve_active()
            assert mock_get.call_count == 2

    @pytest.mark.asyncio
    async def test_invalidate_clears_cache_variable(self, resolver):
        mock_record = _make_qa_defaults()
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ):
            resolver.session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),
                    _mock_result(_make_mock_llm(id=1)),
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(_make_mock_llm(id=2)),
                ]
            )
            await resolver.resolve_active()

        assert resolver_module._resolved_cache is not None
        invalidate_qa_config_cache()
        assert resolver_module._resolved_cache is None


# ---------------------------------------------------------------------------
# resolve_active - no active config
# ---------------------------------------------------------------------------

class TestResolveActiveNoConfig:
    def setup_method(self):
        invalidate_qa_config_cache()

    def teardown_method(self):
        invalidate_qa_config_cache()

    @pytest.mark.asyncio
    async def test_raises_when_no_active_record(self, resolver):
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=None
        ):
            with pytest.raises(ValueError, match="未找到激活的 QA 默认配置"):
                await resolver.resolve_active()


# ---------------------------------------------------------------------------
# resolve_active - answer LLM not found
# ---------------------------------------------------------------------------

class TestResolveActiveAnswerLLMMissing:
    def setup_method(self):
        invalidate_qa_config_cache()

    def teardown_method(self):
        invalidate_qa_config_cache()

    @pytest.mark.asyncio
    async def test_raises_when_answer_llm_missing(self, resolver, mock_session):
        mock_record = _make_qa_defaults()
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ):
            # prompt found, answer LLM not found
            mock_session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),  # prompt
                    _mock_result(None),          # answer LLM missing
                ]
            )

            with pytest.raises(ValueError, match="未找到或未启用应答 LLM"):
                await resolver.resolve_active()


# ---------------------------------------------------------------------------
# resolve_active - fast LLM not found
# ---------------------------------------------------------------------------

class TestResolveActiveFastLLMMissing:
    def setup_method(self):
        invalidate_qa_config_cache()

    def teardown_method(self):
        invalidate_qa_config_cache()

    @pytest.mark.asyncio
    async def test_raises_when_fast_llm_missing(self, resolver, mock_session):
        mock_record = _make_qa_defaults()
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ):
            # prompt, answer, eval found; fast LLM not found
            mock_session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),           # prompt
                    _mock_result(_make_mock_llm(id=1)),  # answer llm
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(None),                   # fast llm missing
                ]
            )

            with pytest.raises(ValueError, match="未找到或未启用快速 LLM"):
                await resolver.resolve_active()


# ---------------------------------------------------------------------------
# resolve_active - rerank missing when enabled
# ---------------------------------------------------------------------------

class TestResolveActiveRerankMissing:
    def setup_method(self):
        invalidate_qa_config_cache()

    def teardown_method(self):
        invalidate_qa_config_cache()

    @pytest.mark.asyncio
    async def test_raises_when_rerank_missing(self, resolver, mock_session):
        cfg = _make_qa_defaults(
            retrieval_config={
                "retrieve_n": 100,
                "top_k": 30,
                "similarity_threshold": 0.5,
                "enable_rerank": True,
                "rerank_model_id": 5,
                "rerank_top_n": 20,
                "rerank_threshold": 0.6,
            }
        )
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=cfg
        ):
            # Query order: prompt, answer_llm, eval_llm, rerank(missing), fast_llm
            mock_session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),           # prompt
                    _mock_result(_make_mock_llm(id=1)),  # answer llm
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(None),                   # rerank not found
                    _mock_result(_make_mock_llm(id=2)),  # fast llm (won't be reached)
                ]
            )

            with pytest.raises(ValueError, match="未找到或未启用 Rerank"):
                await resolver.resolve_active()


# ---------------------------------------------------------------------------
# resolve_active - success with all relations
# ---------------------------------------------------------------------------

class TestResolveActiveSuccess:
    def setup_method(self):
        invalidate_qa_config_cache()

    def teardown_method(self):
        invalidate_qa_config_cache()

    @pytest.mark.asyncio
    async def test_full_success_no_rerank(self, resolver, mock_session):
        mock_record = _make_qa_defaults()
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=mock_record
        ):
            # Query order: answer_prompt, answer_llm, eval_llm, fast_llm
            mock_session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),           # answer prompt
                    _mock_result(_make_mock_llm(id=1)),  # answer llm
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(_make_mock_llm(id=2)),  # fast llm
                ]
            )

            result = await resolver.resolve_active()

            assert isinstance(result, ResolvedQAConfig)
            assert result.prompt_template is not None
            assert result.answer_llm is not None
            assert result.fast_llm is not None
            assert result.rerank_model is None

    @pytest.mark.asyncio
    async def test_full_success_with_rerank(self, resolver, mock_session):
        cfg = _make_qa_defaults(
            retrieval_config={
                "retrieve_n": 100,
                "top_k": 30,
                "similarity_threshold": 0.5,
                "enable_rerank": True,
                "rerank_model_id": 5,
                "rerank_top_n": 20,
                "rerank_threshold": 0.6,
            }
        )
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=cfg
        ):
            rerank_mock = MagicMock()
            rerank_mock.id = 5
            # Query order: answer_prompt, answer_llm, eval_llm, rerank, fast_llm
            mock_session.execute = AsyncMock(
                side_effect=[
                    _mock_result(MagicMock()),           # answer prompt
                    _mock_result(_make_mock_llm(id=1)),  # answer llm
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(rerank_mock),            # rerank
                    _mock_result(_make_mock_llm(id=2)),  # fast llm
                ]
            )

            result = await resolver.resolve_active()

            assert result.rerank_model is not None
            assert result.rerank_model.id == 5

    @pytest.mark.asyncio
    async def test_custom_prompt_mode_skips_template(self, resolver, mock_session):
        cfg = _make_qa_defaults(
            answer_llm_config={
                "llm_config_id": 1,
                "prompt_template_mode": "custom",
                "llm_parameters": {"temperature": 1},
            }
        )
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=cfg
        ):
            # No prompt queries (custom mode + no eval template_id), just answer+eval+fast_llm
            mock_session.execute = AsyncMock(
                side_effect=[
                    _mock_result(_make_mock_llm(id=1)),  # answer llm
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(_make_mock_llm(id=2)),  # fast llm
                ]
            )

            result = await resolver.resolve_active()

            assert result.prompt_template is None

    @pytest.mark.asyncio
    async def test_prompt_template_type_filter(self, resolver, mock_session):
        """When prompt template not found (filtered by template_type=1), result has no template."""
        cfg = _make_qa_defaults()
        with patch.object(
            resolver, "_get_active_record", new_callable=AsyncMock, return_value=cfg
        ):
            mock_session.execute = AsyncMock(
                side_effect=[
                    _mock_result(None),                  # prompt template not found
                    _mock_result(_make_mock_llm(id=1)),  # answer llm
                    _mock_result(_make_mock_llm(id=1)),  # eval llm
                    _mock_result(_make_mock_llm(id=2)),  # fast llm
                ]
            )

            result = await resolver.resolve_active()

            assert result.prompt_template is None


# ---------------------------------------------------------------------------
# _get_active_record
# ---------------------------------------------------------------------------

class TestGetActiveRecord:
    @pytest.mark.asyncio
    async def test_found(self, resolver, mock_session):
        mock_config = MagicMock()
        mock_session.execute = AsyncMock(return_value=_mock_result(mock_config))

        result = await resolver._get_active_record()

        assert result is mock_config

    @pytest.mark.asyncio
    async def test_not_found(self, resolver, mock_session):
        mock_session.execute = AsyncMock(return_value=_mock_result(None))

        result = await resolver._get_active_record()

        assert result is None


# ---------------------------------------------------------------------------
# resolve_active - conftest fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def resolver(mock_session):
    return QAConfigResolver(mock_session)

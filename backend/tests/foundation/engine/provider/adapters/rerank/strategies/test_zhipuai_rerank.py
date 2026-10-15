import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest


def _build_strategy():
    from foundation.engine.provider.adapters.rerank.strategies.zhipuai_rerank import ZhipuRerankStrategy
    # 严格口径：密钥经凭据库解析（credential_id → ai_credentials），测试内打桩
    with patch(
        "foundation.engine.provider.credentials.resolve_runtime_api_key",
        return_value="test-zhipu-key",
    ):
        return ZhipuRerankStrategy("ZhipuAI", "rerank-2", {"credential_id": 1})


class TestZhipuRerankStrategy:
    def test_init_raises_without_api_key(self):
        with patch.dict(os.environ, {}, clear=True):
            from foundation.engine.provider.adapters.rerank.strategies.zhipuai_rerank import ZhipuRerankStrategy
            with pytest.raises(ValueError, match="API Key"):
                ZhipuRerankStrategy("ZhipuAI", "rerank-2", {})

    def test_init_success(self):
        strategy = _build_strategy()
        assert strategy.api_key == "test-zhipu-key"

    def test_rerank_impl_success(self):
        strategy = _build_strategy()

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.text = '{"results": [{"index": 1, "relevance_score": 0.85}, {"index": 0, "relevance_score": 0.7}]}'

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = AsyncMock(return_value=mock_response)

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = asyncio.run(
                strategy._rerank_impl("query", ["doc1", "doc2"])
            )

        assert len(result) == 2
        assert result[0]["index"] == 1
        assert abs(result[0]["score"] - 0.85) < 1e-6

    def test_rerank_impl_http_error_raises(self):
        strategy = _build_strategy()

        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "401", request=MagicMock(), response=mock_response
        )
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = AsyncMock(return_value=mock_response)

        with patch("httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(httpx.HTTPStatusError):
                asyncio.run(
                    strategy._rerank_impl("query", ["doc1"])
                )

    def test_rerank_impl_top_n_sent_in_payload(self):
        strategy = _build_strategy()

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.text = '{"results": [{"index": 0, "relevance_score": 0.9}]}'

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = AsyncMock(return_value=mock_response)

        with patch("httpx.AsyncClient", return_value=mock_client):
            asyncio.run(
                strategy._rerank_impl("query", ["doc1", "doc2"], top_n=1)
            )

        call_kwargs = mock_client.post.call_args
        payload = call_kwargs.kwargs.get("json") or call_kwargs[1].get("json", {})
        assert payload.get("top_n") == 1

    def test_rerank_impl_network_error_raises(self):
        strategy = _build_strategy()

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = AsyncMock(side_effect=ConnectionError("network down"))

        with patch("httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(Exception):
                asyncio.run(
                    strategy._rerank_impl("query", ["doc1"])
                )

import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest


def _build_strategy():
    from foundation.engine.provider.adapters.rerank.strategies.alibaba_rerank import AlibabaRerankStrategy
    # 严格口径：密钥经凭据库解析（credential_id → ai_credentials），测试内打桩
    with patch(
        "foundation.engine.provider.credentials.resolve_runtime_api_key",
        return_value="test-api-key",
    ):
        return AlibabaRerankStrategy("Alibaba", "gte-rerank", {"credential_id": 1})


class TestAlibabaRerankStrategy:
    def test_init_raises_without_api_key(self):
        # 凭据库未命中（打桩避免连接真实库）且无配置行密文 → 必须抛错
        with patch.dict(os.environ, {}, clear=True):
            from foundation.engine.provider.adapters.rerank.strategies.alibaba_rerank import AlibabaRerankStrategy
            with patch(
                "foundation.engine.provider.credentials.resolve_runtime_api_key",
                return_value=None,
            ), pytest.raises(ValueError, match="API Key"):
                AlibabaRerankStrategy("Alibaba", "gte-rerank", {})

    def test_init_success(self):
        strategy = _build_strategy()
        assert strategy.api_key == "test-api-key"

    def test_rerank_impl_empty_documents(self):
        strategy = _build_strategy()
        result = asyncio.run(
            strategy._rerank_impl("query", [])
        )
        assert result == []

    def test_rerank_impl_success(self):
        strategy = _build_strategy()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = '{"output": {"results": [{"index": 0, "relevance_score": 0.9}]}}'

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = AsyncMock(return_value=mock_response)

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = asyncio.run(
                strategy._rerank_impl("test query", ["doc1", "doc2"])
            )

        assert len(result) == 1
        assert result[0]["index"] == 0
        assert abs(result[0]["score"] - 0.9) < 1e-6

    def test_rerank_impl_http_error_raises(self):
        strategy = _build_strategy()

        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Server Error"
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "500", request=MagicMock(), response=mock_response
        )

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = AsyncMock(return_value=mock_response)

        with patch("httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(httpx.HTTPStatusError):
                asyncio.run(
                    strategy._rerank_impl("query", ["doc1"])
                )

    def test_rerank_impl_top_n_respected(self):
        strategy = _build_strategy()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = '{"output": {"results": [{"index": 0, "relevance_score": 0.9}]}}'

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = AsyncMock(return_value=mock_response)

        with patch("httpx.AsyncClient", return_value=mock_client):
            asyncio.run(
                strategy._rerank_impl("query", ["doc1", "doc2", "doc3"], top_n=1)
            )

        call_kwargs = mock_client.post.call_args
        payload = call_kwargs.kwargs.get("json") or call_kwargs[1].get("json") or call_kwargs[0][1]
        assert payload["parameters"]["top_n"] == 1

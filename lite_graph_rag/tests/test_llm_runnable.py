"""
Tests for lite_graph_rag.llm.runnable.LLMRunnable (all using mocks, no real API key needed)
"""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from lite_graph_rag.llm.runnable import LLMRunnable
from lite_graph_rag.llm.types import LLMResponse, StreamChunk, StreamChunkType


def make_mock_llm_config(provider="openai", model_name="gpt-4o-mini", supports_streaming=True):
    """Create a mock LLMConfig-like object."""
    config = MagicMock()
    config.id = 1
    config.provider = provider
    config.model_name = model_name
    config.model_display_name = f"Mock {model_name}"
    config.base_url = "https://api.example.com/v1"
    config.api_key_env = "MOCK_API_KEY"
    config.max_input_tokens = 128000
    config.max_output_tokens = 4096
    config.context_window = 128000
    config.supports_reasoning = False
    config.supports_streaming = supports_streaming
    config.supports_vision = False
    config.supports_function = True
    config.default_parameters = {}
    config.provider_extra = {}
    config.extra_headers = None
    return config


def make_mock_ai_message(content="Hello, world!"):
    """Create a mock AIMessage."""
    from langchain_core.messages import AIMessage
    msg = AIMessage(content=content)
    msg.usage_metadata = {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}
    return msg


def make_runnable_with_mock_chat(config, mock_chat):
    """Create LLMRunnable with a pre-built mock chat model, bypassing factory."""
    with patch("lite_graph_rag.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
        runnable = LLMRunnable(config)
    return runnable


class TestLLMRunnableAinvoke:
    async def test_llm_runnable_ainvoke_returns_content(self):
        """ainvoke should return LLMResponse with content."""
        config = make_mock_llm_config()
        mock_chat = AsyncMock()
        mock_chat.ainvoke = AsyncMock(return_value=make_mock_ai_message("Test response"))

        runnable = make_runnable_with_mock_chat(config, mock_chat)
        messages = [{"role": "user", "content": "Hello"}]
        resp = await runnable.ainvoke(messages)

        assert isinstance(resp, LLMResponse)
        assert resp.content == "Test response"
        assert resp.input_tokens >= 0
        assert resp.output_tokens >= 0

    async def test_llm_runnable_ainvoke_raises_on_api_error(self):
        """ainvoke should raise ValueError with friendly message on API error."""
        config = make_mock_llm_config()
        mock_chat = AsyncMock()
        mock_chat.ainvoke = AsyncMock(side_effect=Exception("401 Unauthorized"))
        mock_chat.bind = MagicMock(return_value=mock_chat)

        runnable = make_runnable_with_mock_chat(config, mock_chat)
        messages = [{"role": "user", "content": "Hello"}]
        with pytest.raises(ValueError) as exc_info:
            await runnable.ainvoke(messages)
        assert "认证失败" in str(exc_info.value) or "LLM" in str(exc_info.value)


class TestLLMRunnableAstreamChunks:
    async def test_llm_runnable_astream_yields_chunks(self):
        """astream_chunks should yield StreamChunk objects (fallback to ainvoke for non-streaming)."""
        config = make_mock_llm_config(supports_streaming=False)
        mock_resp = LLMResponse(
            content="Streaming response",
            model="gpt-4o-mini",
            input_tokens=10,
            output_tokens=5,
            total_tokens=15,
        )
        mock_chat = AsyncMock()

        runnable = make_runnable_with_mock_chat(config, mock_chat)

        # Override ainvoke to return our mock response
        async def mock_ainvoke(messages, **kwargs):
            return mock_resp

        runnable.ainvoke = mock_ainvoke

        messages = [{"role": "user", "content": "Hello"}]
        chunks = []
        async for chunk in runnable.astream_chunks(messages):
            chunks.append(chunk)

        assert len(chunks) > 0
        token_chunks = [c for c in chunks if c.type == StreamChunkType.TOKEN]
        assert len(token_chunks) > 0
        assert token_chunks[0].content == "Streaming response"

    async def test_llm_runnable_astream_yields_error_on_failure(self):
        """astream_chunks should yield ERROR chunk on failure (non-streaming path)."""
        config = make_mock_llm_config(supports_streaming=False)
        mock_chat = AsyncMock()

        runnable = make_runnable_with_mock_chat(config, mock_chat)

        async def mock_ainvoke(messages, **kwargs):
            raise ValueError("API error")

        runnable.ainvoke = mock_ainvoke

        messages = [{"role": "user", "content": "Hello"}]
        chunks = []
        async for chunk in runnable.astream_chunks(messages):
            chunks.append(chunk)

        error_chunks = [c for c in chunks if c.type == StreamChunkType.ERROR]
        assert len(error_chunks) == 1


class TestLLMRunnableBuildMessages:
    def test_build_messages_with_system(self):
        """build_messages should include both system and user messages."""
        config = make_mock_llm_config()
        mock_chat = MagicMock()

        runnable = make_runnable_with_mock_chat(config, mock_chat)
        messages = runnable.build_messages("You are helpful.", "What is 2+2?")

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert messages[0]["content"] == "You are helpful."
        assert messages[1]["role"] == "user"
        assert messages[1]["content"] == "What is 2+2?"

    def test_build_messages_without_system(self):
        """build_messages with None system prompt should only include user message."""
        config = make_mock_llm_config()
        mock_chat = MagicMock()

        runnable = make_runnable_with_mock_chat(config, mock_chat)
        messages = runnable.build_messages(None, "What is 2+2?")

        assert len(messages) == 1
        assert messages[0]["role"] == "user"

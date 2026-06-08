import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch


def _make_llm_config(**kwargs):
    cfg = MagicMock()
    cfg.id = 1
    cfg.provider = kwargs.get("provider", "openai")
    cfg.model_name = kwargs.get("model_name", "gpt-4o")
    cfg.base_url = None
    cfg.api_key_env = ""
    cfg.default_parameters = {}
    cfg.provider_extra = {}
    cfg.extra_headers = None
    cfg.supports_streaming = kwargs.get("supports_streaming", True)
    return cfg


class TestLLMRunnable:
    def test_build_messages_with_system(self):
        from graphrag_app.engine.llm.types import build_messages
        msgs = build_messages("You are a helper.", "Hello?")
        assert msgs[0]["role"] == "system"
        assert msgs[1]["role"] == "user"

    def test_build_messages_without_system(self):
        from graphrag_app.engine.llm.types import build_messages
        msgs = build_messages(None, "Hello?")
        assert len(msgs) == 1
        assert msgs[0]["role"] == "user"

    def test_llm_response_model(self):
        from graphrag_app.engine.llm.types import LLMResponse
        resp = LLMResponse(
            content="test",
            input_tokens=10,
            output_tokens=5,
            total_tokens=15,
            model="gpt-4o",
        )
        assert resp.content == "test"
        assert resp.total_tokens == 15
        assert resp.reasoning_content is None

    def test_stream_chunk_type_enum(self):
        from graphrag_app.engine.llm.types import StreamChunkType, StreamChunk
        chunk = StreamChunk(type=StreamChunkType.TOKEN, content="hello")
        assert chunk.type == StreamChunkType.TOKEN
        assert chunk.content == "hello"

    def test_stream_chunk_error_type(self):
        from graphrag_app.engine.llm.types import StreamChunkType, StreamChunk
        chunk = StreamChunk(type=StreamChunkType.ERROR, error="something failed")
        assert chunk.error == "something failed"

    def test_ainvoke_success(self):
        from graphrag_app.engine.llm.runnable import LLMRunnable
        from langchain_core.messages import AIMessage

        mock_chat = MagicMock()
        mock_ai_msg = AIMessage(content="answer text")
        mock_chat.ainvoke = AsyncMock(return_value=mock_ai_msg)

        cfg = _make_llm_config()
        with patch("graphrag_app.engine.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
            runnable = LLMRunnable(cfg)
            result = asyncio.get_event_loop().run_until_complete(
                runnable.ainvoke([{"role": "user", "content": "hi"}])
            )

        assert result.content == "answer text"

    def test_ainvoke_raises_translates_error(self):
        from graphrag_app.engine.llm.runnable import LLMRunnable

        mock_chat = MagicMock()
        mock_chat.ainvoke = AsyncMock(side_effect=Exception("401 Unauthorized"))

        cfg = _make_llm_config()
        with patch("graphrag_app.engine.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
            runnable = LLMRunnable(cfg)
            with pytest.raises(ValueError, match="认证失败"):
                asyncio.get_event_loop().run_until_complete(
                    runnable.ainvoke([{"role": "user", "content": "hi"}])
                )

    def test_astream_chunks_non_streaming_delegates_to_ainvoke(self):
        from graphrag_app.engine.llm.runnable import LLMRunnable
        from graphrag_app.engine.llm.types import StreamChunkType

        cfg = _make_llm_config(supports_streaming=False)

        async def _run():
            mock_chat = MagicMock()
            with patch("graphrag_app.engine.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
                runnable = LLMRunnable(cfg)
                with patch.object(runnable, "ainvoke", new_callable=AsyncMock) as mock_invoke:
                    from graphrag_app.engine.llm.types import LLMResponse
                    mock_invoke.return_value = LLMResponse(
                        content="non-stream response",
                        model="gpt-4o",
                        input_tokens=5,
                        output_tokens=3,
                        total_tokens=8,
                    )
                    chunks = []
                    async for chunk in runnable.astream_chunks([{"role": "user", "content": "hi"}]):
                        chunks.append(chunk)

            token_chunks = [c for c in chunks if c.type == StreamChunkType.TOKEN]
            assert len(token_chunks) >= 1
            assert token_chunks[0].content == "non-stream response"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_provider_property(self):
        from graphrag_app.engine.llm.runnable import LLMRunnable
        cfg = _make_llm_config(provider="deepseek")
        mock_chat = MagicMock()
        with patch("graphrag_app.engine.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
            runnable = LLMRunnable(cfg)
        assert runnable.provider == "deepseek"

    def test_is_streaming_supported_false_for_o_series(self):
        from graphrag_app.engine.llm.runnable import LLMRunnable
        cfg = _make_llm_config(model_name="o1-mini", supports_streaming=True)
        mock_chat = MagicMock()
        with patch("graphrag_app.engine.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
            runnable = LLMRunnable(cfg)
        assert runnable.is_streaming_supported is False

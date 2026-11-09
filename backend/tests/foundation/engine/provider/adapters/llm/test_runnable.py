import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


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
        from foundation.engine.provider.adapters.llm.types import build_messages
        msgs = build_messages("You are a helper.", "Hello?")
        assert msgs[0]["role"] == "system"
        assert msgs[1]["role"] == "user"

    def test_build_messages_without_system(self):
        from foundation.engine.provider.adapters.llm.types import build_messages
        msgs = build_messages(None, "Hello?")
        assert len(msgs) == 1
        assert msgs[0]["role"] == "user"

    def test_llm_response_model(self):
        from foundation.engine.provider.adapters.llm.types import LLMResponse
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
        from foundation.engine.provider.adapters.llm.types import StreamChunk, StreamChunkType
        chunk = StreamChunk(type=StreamChunkType.TOKEN, content="hello")
        assert chunk.type == StreamChunkType.TOKEN
        assert chunk.content == "hello"

    def test_stream_chunk_error_type(self):
        from foundation.engine.provider.adapters.llm.types import StreamChunk, StreamChunkType
        chunk = StreamChunk(type=StreamChunkType.ERROR, error="something failed")
        assert chunk.error == "something failed"

    def test_ainvoke_success(self):
        from langchain_core.messages import AIMessage

        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable

        mock_chat = MagicMock()
        mock_ai_msg = AIMessage(content="answer text")
        mock_chat.ainvoke = AsyncMock(return_value=mock_ai_msg)

        cfg = _make_llm_config()
        with patch("foundation.engine.provider.adapters.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
            runnable = LLMRunnable(cfg)
            result = asyncio.run(
                runnable.ainvoke([{"role": "user", "content": "hi"}])
            )

        assert result.content == "answer text"

    def test_ainvoke_raises_translates_error(self):
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable

        mock_chat = MagicMock()
        mock_chat.ainvoke = AsyncMock(side_effect=Exception("401 Unauthorized"))

        cfg = _make_llm_config()
        with patch("foundation.engine.provider.adapters.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
            runnable = LLMRunnable(cfg)
            with pytest.raises(ValueError, match="认证失败"):
                asyncio.run(
                    runnable.ainvoke([{"role": "user", "content": "hi"}])
                )

    def test_astream_chunks_non_streaming_delegates_to_ainvoke(self):
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable
        from foundation.engine.provider.adapters.llm.types import StreamChunkType

        cfg = _make_llm_config(supports_streaming=False)

        async def _run():
            mock_chat = MagicMock()
            with patch("foundation.engine.provider.adapters.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
                runnable = LLMRunnable(cfg)
                with patch.object(runnable, "ainvoke", new_callable=AsyncMock) as mock_invoke:
                    from foundation.engine.provider.adapters.llm.types import LLMResponse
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

        asyncio.run(_run())

    def test_content_blocks_extract_text_and_reasoning(self):
        from foundation.engine.provider.adapters.llm.runnable import _content_to_text, _split_content_parts

        text, reasoning = _split_content_parts([
            {"type": "reasoning", "reasoning": "先看文档"},
            {"type": "output_text", "text": "最终答案"},
        ])
        assert text == "最终答案"
        assert reasoning == "先看文档"
        assert _content_to_text([{"type": "text", "text": "正文"}]) == "正文"

    def test_content_blocks_ignore_empty_and_keep_plain_strings(self):
        from foundation.engine.provider.adapters.llm.runnable import _split_content_parts

        text, reasoning = _split_content_parts(["你好", {"type": "thinking", "thinking": "分析"}])
        assert text == "你好"
        assert reasoning == "分析"

    def test_provider_property(self):
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable
        cfg = _make_llm_config(provider="deepseek")
        mock_chat = MagicMock()
        with patch("foundation.engine.provider.adapters.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
            runnable = LLMRunnable(cfg)
        assert runnable.provider == "deepseek"

    def test_is_streaming_supported_false_for_o_series(self):
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable
        cfg = _make_llm_config(model_name="o1-mini", supports_streaming=True)
        mock_chat = MagicMock()
        with patch("foundation.engine.provider.adapters.llm.runnable._get_or_build_chat_model", return_value=mock_chat):
            runnable = LLMRunnable(cfg)
        assert runnable.is_streaming_supported is False

    def test_astream_chunks_deadline_falls_back_to_ainvoke(self):
        """流式整体超时降级：wedged 流（永不产 chunk）在期限内切换单次调用。"""
        import foundation.engine.provider.adapters.llm.runnable as run_mod
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable
        from foundation.engine.provider.adapters.llm.types import LLMResponse, StreamChunkType

        cfg = _make_llm_config(provider="Alibaba", model_name="qwen3.8-max")

        async def _wedged_stream(*a, **kw):
            # 模拟挂起的 SSE：永不产出第一个 chunk
            await asyncio.sleep(3600)
            yield MagicMock()

        async def _run():
            mock_chat = MagicMock()
            mock_chat.astream = _wedged_stream
            with patch(
                "foundation.engine.provider.adapters.llm.runnable._get_or_build_chat_model",
                return_value=mock_chat,
            ):
                runnable = LLMRunnable(cfg)
                with patch.object(runnable, "ainvoke", new_callable=AsyncMock) as mi:
                    mi.return_value = LLMResponse(
                        content="降级后的完整回答",
                        model="qwen3.8-max",
                        input_tokens=9,
                        output_tokens=6,
                        total_tokens=15,
                    )
                    with patch.object(run_mod, "_STREAM_DEADLINE_SECONDS", 0.2):
                        chunks = []
                        async for chunk in runnable.astream_chunks(
                            [{"role": "user", "content": "q"}]
                        ):
                            chunks.append(chunk)
            return chunks

        chunks = asyncio.run(_run())
        tokens = [c.content for c in chunks if c.type == StreamChunkType.TOKEN]
        errors = [c.error for c in chunks if c.type == StreamChunkType.ERROR]
        assert tokens == ["降级后的完整回答"]  # 降级成功，非报错
        assert errors == []

    def test_astream_chunks_normal_stream_unaffected(self):
        """正常流式不受期限影响：chunk 正常透传。"""
        import foundation.engine.provider.adapters.llm.runnable as run_mod
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable
        from foundation.engine.provider.adapters.llm.types import StreamChunkType

        cfg = _make_llm_config(provider="Alibaba", model_name="qwen3.8-max")

        async def _healthy_stream(*a, **kw):
            for text in ("你好", "，", "世界"):
                m = MagicMock()
                m.content = text
                m.additional_kwargs = {}
                m.usage_metadata = None
                yield m

        async def _run():
            mock_chat = MagicMock()
            mock_chat.astream = _healthy_stream
            with patch(
                "foundation.engine.provider.adapters.llm.runnable._get_or_build_chat_model",
                return_value=mock_chat,
            ):
                runnable = LLMRunnable(cfg)
                with patch.object(run_mod, "_STREAM_DEADLINE_SECONDS", 5.0):
                    chunks = []
                    async for chunk in runnable.astream_chunks(
                        [{"role": "user", "content": "q"}]
                    ):
                        chunks.append(chunk)
            return chunks

        chunks = asyncio.run(_run())
        tokens = "".join(c.content for c in chunks if c.type == StreamChunkType.TOKEN)
        assert tokens == "你好，世界"


class TestBoundReasoningEffort:
    """bind 层思考强度映射：单次请求 reasoning_effort 不得与 thinking_budget 同发（DashScope 400 根因）。"""

    def _make_runnable(self, provider: str, model: str):
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable

        cfg = _make_llm_config(provider=provider, model_name=model)
        mock_chat = MagicMock()
        mock_chat.extra_body = {}
        with patch(
            "foundation.engine.provider.adapters.llm.runnable._get_or_build_chat_model",
            return_value=mock_chat,
        ):
            return LLMRunnable(cfg), mock_chat

    def test_alibaba_bind_converts_effort_to_thinking_budget(self):
        runnable, mock_chat = self._make_runnable("dashscope", "qwen3.8-flash")
        runnable.runtime_params = {"default_parameters": {"reasoning_effort": "low"}}
        runnable._bound()
        kwargs = mock_chat.bind.call_args.kwargs
        assert "reasoning_effort" not in kwargs
        assert kwargs["extra_body"]["enable_thinking"] is True
        assert kwargs["extra_body"]["thinking_budget"] == 4096

    def test_openai_bind_keeps_effort_enum(self):
        runnable, mock_chat = self._make_runnable("openai", "gpt-4o")
        runnable.runtime_params = {"default_parameters": {"reasoning_effort": "medium"}}
        runnable._bound()
        kwargs = mock_chat.bind.call_args.kwargs
        assert kwargs["reasoning_effort"] == "medium"
        assert "extra_body" not in kwargs or "thinking_budget" not in (kwargs.get("extra_body") or {})

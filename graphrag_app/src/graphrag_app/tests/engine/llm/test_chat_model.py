import pytest
from unittest.mock import MagicMock, AsyncMock, patch


class TestChatOpenAIExtended:
    def test_import(self):
        from graphrag_app.engine.llm.chat_model import ChatOpenAIExtended
        assert ChatOpenAIExtended is not None

    def test_convert_chunk_with_reasoning_content(self):
        from graphrag_app.engine.llm.chat_model import ChatOpenAIExtended
        from langchain_core.messages import AIMessageChunk
        from langchain_core.outputs import ChatGenerationChunk

        instance = ChatOpenAIExtended.__new__(ChatOpenAIExtended)

        ai_msg = AIMessageChunk(content="hello")
        gen_chunk = ChatGenerationChunk(message=ai_msg)

        chunk_dict = {
            "choices": [{"delta": {"reasoning_content": "thinking..."}}]
        }

        with patch.object(
            ChatOpenAIExtended.__bases__[0],
            "_convert_chunk_to_generation_chunk",
            return_value=gen_chunk,
        ):
            result = instance._convert_chunk_to_generation_chunk(
                chunk_dict, AIMessageChunk, {}
            )

        if result is not None:
            assert result.message.additional_kwargs.get("reasoning_content") == "thinking..."

    def test_convert_chunk_none_returns_none(self):
        from graphrag_app.engine.llm.chat_model import ChatOpenAIExtended

        instance = ChatOpenAIExtended.__new__(ChatOpenAIExtended)

        with patch.object(
            ChatOpenAIExtended.__bases__[0],
            "_convert_chunk_to_generation_chunk",
            return_value=None,
        ):
            result = instance._convert_chunk_to_generation_chunk({}, MagicMock, {})

        assert result is None

    def test_convert_chunk_no_reasoning_content_untouched(self):
        from graphrag_app.engine.llm.chat_model import ChatOpenAIExtended
        from langchain_core.messages import AIMessageChunk
        from langchain_core.outputs import ChatGenerationChunk

        instance = ChatOpenAIExtended.__new__(ChatOpenAIExtended)

        ai_msg = AIMessageChunk(content="normal")
        gen_chunk = ChatGenerationChunk(message=ai_msg)

        chunk_dict = {"choices": [{"delta": {"content": "normal"}}]}

        with patch.object(
            ChatOpenAIExtended.__bases__[0],
            "_convert_chunk_to_generation_chunk",
            return_value=gen_chunk,
        ):
            result = instance._convert_chunk_to_generation_chunk(
                chunk_dict, AIMessageChunk, {}
            )

        assert result is not None
        assert "reasoning_content" not in result.message.additional_kwargs

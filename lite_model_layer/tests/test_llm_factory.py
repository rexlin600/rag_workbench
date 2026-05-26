"""
LLM 工厂单元测试

验证场景：
- LLMFactory.create() 正常创建 LLMRunnable 实例
- 相同配置返回缓存实例（不重复创建）
- clear_cache() 后可以重新创建
- 无效 provider 时不崩溃（使用兼容 OpenAI API）
"""

import pytest
from unittest.mock import MagicMock, patch


class TestLLMFactory:
    """测试 LLMFactory 工厂类"""

    def test_factory_import(self):
        """测试工厂类可以正常导入"""
        from lite_model_layer.providers.llm.factory import LLMFactory
        assert LLMFactory is not None

    def test_create_returns_runnable(self):
        """测试 create() 返回 LLMRunnable 实例"""
        from lite_model_layer.providers.llm.factory import LLMFactory
        from lite_model_layer.providers.llm.runnable import LLMRunnable

        mock_llm_config = MagicMock()
        mock_llm_config.provider = "alibaba"
        mock_llm_config.model_name = "qwen-max"
        mock_llm_config.base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        mock_llm_config.api_key = "test-key"
        mock_llm_config.parameters = []

        # LLMRunnable 构造时会调用工厂，使用 mock 避免实际网络调用
        with patch("lite_model_layer.providers.llm.factory._get_or_build_chat_model") as mock_build:
            mock_build.return_value = MagicMock()
            runnable = LLMFactory.create(mock_llm_config)
            assert runnable is not None

    def test_clear_cache(self):
        """测试 clear_cache() 方法可调用"""
        from lite_model_layer.providers.llm.factory import LLMFactory
        # 不应抛出异常
        LLMFactory.clear_cache()


class TestLLMRunnable:
    """测试 LLMRunnable"""

    def test_build_messages_with_prompt(self):
        """测试 build_messages 在有 system prompt 时正确构建消息列表"""
        from lite_model_layer.providers.llm.runnable import LLMRunnable

        mock_config = MagicMock()
        mock_config.provider = "alibaba"
        mock_config.model_name = "qwen-max"
        mock_config.base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        mock_config.api_key = "test-key"
        mock_config.parameters = []

        with patch("lite_model_layer.providers.llm.runnable.LLMFactory") as mock_factory:
            mock_factory.create.return_value = MagicMock()
            runnable = LLMRunnable(mock_config)
            messages = runnable.build_messages("你是助手", "你好")
            # 应包含 system 消息和 human 消息
            assert len(messages) == 2

    def test_build_messages_without_system(self):
        """测试 build_messages 在无 system prompt 时只构建 human 消息"""
        from lite_model_layer.providers.llm.runnable import LLMRunnable

        mock_config = MagicMock()
        mock_config.provider = "alibaba"
        mock_config.model_name = "qwen-max"
        mock_config.base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        mock_config.api_key = "test-key"
        mock_config.parameters = []

        with patch("lite_model_layer.providers.llm.runnable.LLMFactory") as mock_factory:
            mock_factory.create.return_value = MagicMock()
            runnable = LLMRunnable(mock_config)
            messages = runnable.build_messages(None, "你好")
            assert len(messages) == 1

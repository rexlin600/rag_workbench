"""
LLM 策略工厂

统一使用 OpenAICompatibleLLMStrategy，通过 base_url 区分不同厂商。
"""

import json
from typing import Dict, Optional

from .base import BaseLLMStrategy
from .strategies.openai_compatible_llm import OpenAICompatibleLLMStrategy


class LLMStrategyFactory:
    """LLM 策略工厂（统一 OpenAI 兼容实现）"""

    _instances: Dict[str, BaseLLMStrategy] = {}

    _provider_aliases: Dict[str, str] = {
        "openai": "OpenAI",
        "openai.com": "OpenAI",
        "z.ai": "ZhipuAI",
        "zhipuai": "ZhipuAI",
        "zhipu": "ZhipuAI",
        "bigmodel": "ZhipuAI",
        "alibaba": "Alibaba",
        "dashscope": "Alibaba",
        "bytedance": "Bytedance",
        "doubao": "Bytedance",
        "deepseek": "DeepSeek",
    }

    @classmethod
    def _get_cache_key(cls, provider: str, model_name: str, model_config: Dict) -> str:
        try:
            config_str = json.dumps(model_config, sort_keys=True)
        except Exception:
            config_str = str(id(model_config))
        return f"{provider}:{model_name}:{config_str}"

    @classmethod
    def _normalize_provider(cls, provider: str) -> str:
        provider_lower = provider.lower()
        for alias, canonical in cls._provider_aliases.items():
            if alias.lower() == provider_lower:
                return canonical
        # 如果没有别名匹配，尝试大小写不敏感
        for canonical in set(cls._provider_aliases.values()):
            if canonical.lower() == provider_lower:
                return canonical
        return provider

    @classmethod
    def create(
        cls,
        provider: str,
        model_name: str,
        model_config: Dict,
    ) -> BaseLLMStrategy:
        normalized_provider = cls._normalize_provider(provider)
        cache_key = cls._get_cache_key(provider, model_name, model_config)

        if cache_key in cls._instances:
            return cls._instances[cache_key]

        instance = OpenAICompatibleLLMStrategy(normalized_provider, model_name, model_config)
        cls._instances[cache_key] = instance
        return instance

    @classmethod
    def clear_cache(cls) -> None:
        cls._instances.clear()

"""
LLM 策略工厂
管理和创建不同的 LLM 策略实例（延迟导入 + 实例缓存）
"""

import json
from typing import Dict, Optional, Type

from .base import BaseLLMStrategy


class LLMStrategyFactory:
    """
    LLM 策略工厂

    使用延迟导入避免启动时加载重型依赖，并缓存策略实例
    """

    _strategies: Optional[Dict[str, Type[BaseLLMStrategy]]] = None
    # 实例缓存：key=f"{provider}:{model_name}:{config_hash}", value=BaseLLMStrategy
    _instances: Dict[str, BaseLLMStrategy] = {}

    # 供应商别名映射：统一使用英文标识符，数据库中应存储标准名称
    _provider_aliases: Dict[str, str] = {
        # OpenAI
        "openai": "OpenAI",
        "openai.com": "OpenAI",
        # ZhipuAI
        "z.ai": "ZhipuAI",
        "zhipuai": "ZhipuAI",
        "zhipu": "ZhipuAI",
        "bigmodel": "ZhipuAI",
        # Alibaba / DashScope
        "alibaba": "Alibaba",
        "dashscope": "Alibaba",
        # Bytedance
        "bytedance": "Bytedance",
        "doubao": "Bytedance",
        # DeepSeek
        "deepseek": "DeepSeek",
    }

    @classmethod
    def _init_strategies(cls) -> None:
        """
        延迟初始化策略注册表

        只在第一次调用 create 方法时才导入策略类，
        避免应用启动时加载重型依赖
        """
        if cls._strategies is not None:
            return

        # 延迟导入：只在需要时才加载策略类
        from src.services.pipeline.engine.llm.strategies.alibaba_llm import AlibabaLLMStrategy
        from src.services.pipeline.engine.llm.strategies.bytedance_llm import BytedanceLLMStrategy
        from src.services.pipeline.engine.llm.strategies.deepseek_llm import DeepSeekLLMStrategy
        from src.services.pipeline.engine.llm.strategies.openai_llm import OpenAILLMStrategy
        from src.services.pipeline.engine.llm.strategies.zhipuai_llm import ZhipuAILLMStrategy

        cls._strategies = {
            "Alibaba": AlibabaLLMStrategy,
            "Bytedance": BytedanceLLMStrategy,
            "DeepSeek": DeepSeekLLMStrategy,
            "OpenAI": OpenAILLMStrategy,
            "ZhipuAI": ZhipuAILLMStrategy,
        }

    @classmethod
    def _get_cache_key(cls, provider: str, model_name: str, model_config: Dict) -> str:
        """
        生成缓存键

        基于供应商、模型名称和配置内容生成唯一键

        Args:
            provider: 供应商名称
            model_name: 模型名称
            model_config: 模型配置

        Returns:
            缓存键字符串
        """
        # 过滤掉不影响连接的配置项
        # 这里简单地将配置序列化为 JSON 作为缓存键的一部分
        try:
            config_str = json.dumps(model_config, sort_keys=True)
        except Exception:
            # 如果配置无法序列化，使用 id()
            config_str = str(id(model_config))
        return f"{provider}:{model_name}:{config_str}"

    @classmethod
    def create(
        cls,
        provider: str,
        model_name: str,
        model_config: Dict
    ) -> BaseLLMStrategy:
        """
        创建或获取 LLM 策略实例（带缓存）

        Args:
            provider: 供应商标识（如 ZhipuAI, OpenAI）
            model_name: 模型名称（如 glm-4, gpt-4）
            model_config: 模型配置参数字典

        Returns:
            LLM 策略实例（缓存的或新创建的）

        Raises:
            ValueError: 不支持的供应商或配置错误
        """
        # 延迟初始化策略注册表
        cls._init_strategies()

        # 解析供应商别名
        normalized_provider = cls._normalize_provider(provider)

        # 生成缓存键（使用原始 provider 避免缓存冲突）
        cache_key = cls._get_cache_key(provider, model_name, model_config)

        # 检查缓存
        if cache_key in cls._instances:
            return cls._instances[cache_key]

        # 查找策略类
        strategy_class = cls._strategies.get(normalized_provider)

        if not strategy_class:
            supported = ", ".join(cls._strategies.keys())
            raise ValueError(
                f"不支持的 LLM 供应商: {provider} (标准化为: {normalized_provider}). "
                f"支持的供应商: {supported}"
            )

        # 创建新实例并缓存（捕获初始化错误并提供更详细的信息）
        try:
            instance = strategy_class(provider, model_name, model_config)
        except Exception as e:
            raise ValueError(
                f"创建 LLM 策略失败 (provider={provider}, model={model_name}): {str(e)}"
            ) from e

        cls._instances[cache_key] = instance
        return instance

    @classmethod
    def _normalize_provider(cls, provider: str) -> str:
        """
        标准化供应商名称

        首先检查别名映射，然后进行大小写不敏感匹配

        Args:
            provider: 原始供应商名称

        Returns:
            标准化后的供应商名称
        """
        # 先检查别名映射（大小写不敏感）
        provider_lower = provider.lower()
        for alias, canonical in cls._provider_aliases.items():
            if alias.lower() == provider_lower:
                return canonical

        # 如果没有别名匹配，直接在策略注册表中查找
        # 需要先初始化策略注册表
        cls._init_strategies()
        for key in cls._strategies:
            if key.lower() == provider_lower:
                return key

        # 未找到匹配，返回原始值（后续会抛出错误）
        return provider

    @classmethod
    def clear_cache(cls) -> None:
        """清除所有缓存的策略实例"""
        cls._instances.clear()

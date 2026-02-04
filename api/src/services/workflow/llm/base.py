"""
LLM 客户端策略基类
定义所有 LLM 策略的通用接口和功能
"""

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, AsyncGenerator, Dict, List, Optional

from pydantic import BaseModel, Field

from src.core.logging import setup_logger


class Message(BaseModel):
    """聊天消息"""
    role: str = Field(..., description="消息角色: system/user/assistant")
    content: str = Field(..., description="消息内容")


class LLMResponse(BaseModel):
    """LLM 响应"""
    content: str = Field(..., description="生成的内容")
    reasoning_content: Optional[str] = Field(None, description="思考过程内容（如果启用思考模式）")
    input_tokens: int = Field(0, description="输入 tokens")
    output_tokens: int = Field(0, description="输出 tokens")
    reasoning_tokens: Optional[int] = Field(None, description="思考过程 tokens")
    total_tokens: int = Field(0, description="总 tokens")
    model: str = Field(..., description="使用的模型")


class StreamChunkType(str, Enum):
    """流式 Chunk 类型枚举"""
    TOKEN = "token"           # 普通内容 token
    REASONING = "reasoning"   # 思考过程 token
    USAGE = "usage"           # Token 使用统计
    ERROR = "error"           # 错误信息


class StreamChunk(BaseModel):
    """流式输出 Chunk（支持思考过程）"""
    type: StreamChunkType = Field(..., description="chunk 类型")
    content: Optional[str] = Field(None, description="内容（token 或 reasoning）")
    input_tokens: Optional[int] = Field(None, description="输入 tokens")
    error: Optional[str] = Field(None, description="错误信息")


class BaseLLMStrategy(ABC):
    """
    LLM 策略基类

    所有 LLM 策略必须继承此类并实现相应方法
    """

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        """
        初始化 LLM 策略

        Args:
            provider: 供应商名称（如 ZhipuAI, OpenAI）
            model_name: 模型名称（如 glm-4, gpt-4）
            model_config: 模型配置（包含 base_url, api_key, parameters 等）
        """
        self.provider = provider
        self.model_name = model_name
        self.model_config = model_config
        self.logger = setup_logger(self.__class__.__name__)

    @abstractmethod
    async def chat(
        self,
        messages: List[Dict[str, str]],
        **kwargs
    ) -> LLMResponse:
        """
        对话生成（非流式）

        Args:
            messages: 消息列表，格式为 [{"role": "system", "content": "..."}, ...]
            **kwargs: 额外参数（temperature, top_p, max_tokens等）

        Returns:
            LLMResponse: 包含生成内容和 token 统计
        """
        pass

    @abstractmethod
    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        **kwargs
    ) -> AsyncGenerator[StreamChunk, None]:
        """
        对话生成（流式）

        Args:
            messages: 消息列表
            **kwargs: 额外参数

        Yields:
            StreamChunk: 流式数据块
        """
        pass

    def _get_config_value(self, key: str, default: Any = None) -> Any:
        """
        从配置中获取参数值

        Args:
            key: 参数名称
            default: 默认值

        Returns:
            参数值
        """
        # 先从 model_config 直接获取
        if key in self.model_config:
            return self.model_config[key]

        # 从 parameters 列表中查找
        parameters = self.model_config.get("parameters", [])
        if isinstance(parameters, list):
            for param in parameters:
                if param.get("name") == key:
                    value = param.get("value")
                    if value is None or value == "":
                        value = param.get("default")
                    return value

        return default

    def _build_messages(
        self,
        system_prompt: Optional[str],
        user_prompt: str
    ) -> List[Dict[str, str]]:
        """
        构建消息列表

        Args:
            system_prompt: 系统提示词
            user_prompt: 用户提示词

        Returns:
            消息列表
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})

        # 调试日志：记录构建的消息（截断过长的内容）
        # for msg in messages:
        #     content_preview = msg.get("content", "")[:200]
        #     self.logger.info(f"[消息构建] role={msg['role']}, content={content_preview}...")

        return messages

    # ========== 思考过程相关辅助方法（子类可覆盖） ==========

    def _extract_reasoning_delta(self, delta: Dict[str, Any]) -> Optional[str]:
        """
        从 delta 中提取思考内容（子类可覆盖）

        默认实现：OpenAI 兼容格式 (reasoning_content 字段)
        不同厂商可能使用不同的字段名或格式

        Args:
            delta: SSE 事件中的 delta 数据

        Returns:
            思考内容字符串，如果没有则返回 None
        """
        # 默认：OpenAI 兼容格式
        return delta.get("reasoning_content")

    def _extract_content_delta(self, delta: Dict[str, Any]) -> Optional[str]:
        """
        从 delta 中提取答案内容（子类可覆盖）

        Args:
            delta: SSE 事件中的 delta 数据

        Returns:
            答案内容字符串
        """
        return delta.get("content", "")

    def _is_reasoning_complete(self, delta: Dict[str, Any]) -> bool:
        """
        判断思考过程是否完成（子类可覆盖）

        默认实现：有 content 即表示思考完成
        某些厂商可能有特殊的标记来表示思考结束

        Args:
            delta: SSE 事件中的 delta 数据

        Returns:
            True 表示思考阶段结束，开始输出答案
        """
        # 默认：有 content 即表示思考完成
        return bool(delta.get("content"))

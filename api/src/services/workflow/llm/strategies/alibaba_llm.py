"""
阿里云 LLM 策略
实现阿里云（DashScope）的对话功能
"""

import os
from typing import Any, AsyncGenerator, Dict, List

import httpx

from ..base import BaseLLMStrategy, LLMResponse, StreamChunk, StreamChunkType


class AlibabaLLMStrategy(BaseLLMStrategy):
    """
    阿里云 LLM 策略

    文档: https://help.aliyun.com/zh/model-studio/sd-api
    兼容 OpenAI API 格式
    """

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        super().__init__(provider, model_name, model_config)

        # 获取 API Key（统一从环境变量获取）
        api_key = os.getenv("DASHSCOPE_API_KEY")

        if not api_key:
            raise ValueError(
                "阿里云 LLM 需要 API Key。请设置以下任一环境变量：\n"
                "  - DASHSCOPE_API_KEY\n"
                "或在模型配置中提供 api_key 参数"
            )

        self.api_key = api_key.strip() if api_key else None
        if not self.api_key:
            raise ValueError("阿里云 API Key 为空")

        # 获取其他配置
        # 阿里云的 API 端点格式: https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions
        # 注意：如果数据库配置了 base_url，必须包含完整路径 /chat/completions
        default_url = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
        configured_url = self._get_config_value("base_url")
        if configured_url:
            # 确保配置的 URL 包含完整路径
            if not configured_url.endswith("/chat/completions"):
                if configured_url.endswith("/"):
                    self.base_url = configured_url + "chat/completions"
                else:
                    self.base_url = configured_url + "/chat/completions"
            else:
                self.base_url = configured_url
        else:
            self.base_url = default_url
        self.timeout = self._get_config_value("timeout", 120.0)

        # 调试日志：显示使用的 base_url
        self.logger.debug(f"阿里云 LLM 初始化完成 (URL: {self.base_url})")

    async def chat(
        self,
        messages: List[Dict[str, str]],
        **kwargs
    ) -> LLMResponse:
        """
        对话生成（非流式）

        Args:
            messages: 消息列表
            **kwargs: 额外参数（temperature, top_p, max_tokens等）

        Returns:
            LLMResponse
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
            **kwargs
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.base_url,
                    json=payload,
                    headers=headers
                )
                response.raise_for_status()

                result = response.json()

            # 解析响应（兼容 OpenAI 格式）
            content = result["choices"][0]["message"]["content"]
            usage = result.get("usage", {})
            in_tok = usage.get("prompt_tokens", 0)
            out_tok = usage.get("completion_tokens", 0)
            self.logger.info(
                "[LLM] 调用完成 | provider=%s | model=%s | input_tokens=%d | output_tokens=%d",
                self.provider, self.model_name, in_tok, out_tok,
            )
            return LLMResponse(
                content=content,
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=usage.get("total_tokens", 0),
                model=self.model_name
            )

        except httpx.HTTPStatusError as e:
            self.logger.error("[LLM] API 错误 | provider=%s | model=%s | status=%d | body=%s",
                              self.provider, self.model_name, e.response.status_code, e.response.text)
            raise
        except Exception as e:
            self.logger.error("[LLM] 调用失败 | provider=%s | model=%s | error=%s",
                              self.provider, self.model_name, e)
            raise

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
            StreamChunk
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": True,
            **kwargs
        }

        input_tokens = 0
        output_tokens = 0
        import time
        _stream_start = time.time()
        self.logger.info("[LLM] 流式调用开始 | provider=%s | model=%s", self.provider, self.model_name)

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST",
                    self.base_url,
                    json=payload,
                    headers=headers
                ) as response:
                    response.raise_for_status()

                    # 阿里云 SSE 格式与 OpenAI 兼容: data: {...}
                    line_count = 0
                    async for line in response.aiter_lines():
                        line_count += 1
                        # 记录前几行原始数据（调试用）
                        # if line_count <= 5:
                        #     self.logger.info(f"[SSE-{line_count}] {line[:200]}")

                        if not line.startswith("data: "):
                            continue

                        data_str = line[6:]  # 移除 "data: " 前缀

                        if data_str == "[DONE]":
                            break

                        try:
                            import json
                            data = json.loads(data_str)

                            # 解析 delta
                            delta = data["choices"][0].get("delta", {})

                            # 1. 先检查思考内容（支持思考模型）
                            reasoning_content = self._extract_reasoning_delta(delta)
                            if reasoning_content:
                                yield StreamChunk(
                                    type=StreamChunkType.REASONING,
                                    content=reasoning_content
                                )

                            # 2. 再检查答案内容
                            content = self._extract_content_delta(delta)
                            if content:
                                yield StreamChunk(
                                    type=StreamChunkType.TOKEN,
                                    content=content
                                )

                            # 记录空内容的 delta（用于调试不支持思考的模型）
                            if not reasoning_content and not content:
                                self.logger.debug(f"收到空内容的 delta: {delta}")

                            # 提取 usage 信息（通常在最后一个 chunk 中）
                            usage = data.get("usage")
                            if usage:
                                input_tokens = usage.get("prompt_tokens", 0)
                                output_tokens = usage.get("completion_tokens", 0)
                                self.logger.debug(f"[阿里云流式] 收到 usage 信息: prompt_tokens={input_tokens}, total_tokens={usage.get('total_tokens', 0)}")
                                yield StreamChunk(
                                    type=StreamChunkType.USAGE,
                                    input_tokens=input_tokens
                                )
                            else:
                                # 记录没有 usage 的 chunk（用于调试）
                                if not content and not reasoning_content:
                                    self.logger.debug(f"[阿里云流式] 没有 usage 也没有 content 的 chunk: finish_reason={data['choices'][0].get('finish_reason')}")

                        except (json.JSONDecodeError, KeyError, IndexError) as e:
                            # 记录解析错误（用于调试）
                            self.logger.warning(f"解析 SSE 数据失败: {e}, data_str={data_str[:100]}")
                            continue

            _elapsed = time.time() - _stream_start
            self.logger.info(
                "[LLM] 流式调用完成 | provider=%s | model=%s | input_tokens=%d | output_tokens=%d | elapsed=%.2fs",
                self.provider, self.model_name, input_tokens, output_tokens, _elapsed,
            )
        except httpx.HTTPStatusError as e:
            # 对于 streaming 响应，需要先读取内容
            error_detail = f"{e.response.status_code}"
            try:
                error_content = await e.response.aread()
                error_detail += f" - {error_content.decode()}"
            except Exception:
                pass
            self.logger.error(f"阿里云 API 错误: {error_detail}")
            yield StreamChunk(type=StreamChunkType.ERROR, error=f"API 请求失败: {error_detail}")
        except Exception as e:
            self.logger.error(f"阿里云 LLM 流式调用失败: {str(e)}")
            yield StreamChunk(type=StreamChunkType.ERROR, error=str(e))

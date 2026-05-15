"""
字节跳动豆包 LLM 策略
实现字节跳动豆包大模型的对话功能

官方文档: https://www.volcengine.com/docs/82379/1494384
豆包 API 兼容 OpenAI 格式

重要说明：
1. 需要在火山引擎控制台创建推理接入点
2. model 参数应使用推理接入点 ID（格式如 ep-xxxxx）
3. API Key 在推理接入点页面获取
"""

import os
import traceback
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from ..base import BaseLLMStrategy, LLMResponse, StreamChunk, StreamChunkType


class BytedanceLLMStrategy(BaseLLMStrategy):
    """
    字节跳动豆包 LLM 策略

    支持豆包大模型（Doubao 系列）
    API 兼容 OpenAI 格式

    官方文档: https://www.volcengine.com/docs/82379/1494384
    Base URL: https://ark.cn-beijing.volces.com/api/v3

    重要说明：
    - 需要在火山引擎控制台创建推理接入点
    - model_name 应使用推理接入点 ID（格式如 ep-xxxxx）
    - API Key 格式：Bearer {api_key}
    """

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        super().__init__(provider, model_name, model_config)

        # 获取 API Key（统一从环境变量获取）
        api_key = os.getenv("BYTEDANCE_API_KEY")

        if not api_key:
            raise ValueError(
                "字节跳动豆包 LLM 需要 API Key。\n"
                "请在火山引擎控制台创建推理接入点后获取 API Key：\n"
                "1. 访问火山方舟控制台\n"
                "2. 创建推理接入点\n"
                "3. 在接入点详情页获取 API Key\n"
                "4. 设置环境变量 BYTEDANCE_API_KEY 或在模型配置中提供 api_key 参数"
            )

        self.api_key = api_key.strip() if api_key else None
        if not self.api_key:
            raise ValueError("字节跳动豆包 API Key 为空")

        # 获取其他配置
        # 豆包 API 端点格式: http://ark.cn-beijing.volces.com/api/v3/chat/completions
        default_url = "http://ark.cn-beijing.volces.com/api/v3/chat/completions"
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

        # 获取代理配置
        self.proxy = self._get_config_value("proxy")
        # 是否禁用 SSL 验证（仅用于调试）
        self.verify_ssl = self._get_config_value("verify_ssl", True)

        # 检查 model_name 是否为推理接入点 ID
        if not model_name.startswith("ep-"):
            self.logger.warning(
                f"模型名称 '{model_name}' 不是推理接入点 ID 格式（应以 'ep-' 开头）。"
                f"请在火山引擎控制台创建推理接入点，并使用接入点 ID 作为模型名称。"
            )

        # 调试日志
        self.logger.debug(f"字节跳动豆包 LLM 初始化完成 (URL: {self.base_url}, model: {model_name})")

    def _create_client(self) -> httpx.AsyncClient:
        """创建 httpx 客户端，禁用环境变量代理"""
        timeout = httpx.Timeout(self.timeout, connect=30.0)

        # 如果配置了代理，使用代理；否则禁用环境变量代理
        if self.proxy:
            return httpx.AsyncClient(
                timeout=timeout,
                proxy=self.proxy,
                verify=self.verify_ssl
            )
        else:
            # 默认禁用环境变量中的代理设置
            return httpx.AsyncClient(
                timeout=timeout,
                trust_env=False,
                verify=self.verify_ssl
            )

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

        # 构建基础 payload
        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
        }

        # 处理深度思考参数 thinking
        # 支持格式：{"type": "enabled"} 或直接传递 thinking 对象
        thinking_param = kwargs.pop("thinking", None)
        if thinking_param:
            if isinstance(thinking_param, dict):
                payload["thinking"] = thinking_param
            elif isinstance(thinking_param, str):
                payload["thinking"] = {"type": thinking_param}
            else:
                self.logger.warning(f"无效的 thinking 参数格式: {thinking_param}")

        # 处理推理强度参数 reasoning_effort
        # 支持的值: minimal, low, medium, high
        reasoning_effort = kwargs.pop("reasoning_effort", None)
        if reasoning_effort:
            valid_efforts = ["minimal", "low", "medium", "high"]
            if reasoning_effort in valid_efforts:
                payload["reasoning_effort"] = reasoning_effort
            else:
                self.logger.warning(f"无效的 reasoning_effort 值: {reasoning_effort}，有效值为: {valid_efforts}")

        # 添加其他参数
        payload.update(kwargs)

        # 调试日志：记录关键参数
        debug_params = []
        if "thinking" in payload:
            debug_params.append(f"thinking={payload['thinking']}")
        if "reasoning_effort" in payload:
            debug_params.append(f"reasoning_effort={payload['reasoning_effort']}")
        if debug_params:
            self.logger.debug(f"[豆包请求参数] {', '.join(debug_params)}")

        try:
            async with self._create_client() as client:
                response = await client.post(
                    self.base_url,
                    json=payload,
                    headers=headers
                )

                # 打印请求和响应信息用于调试
                self.logger.debug(f"[豆包请求] URL={self.base_url}, status={response.status_code}")

                response.raise_for_status()

                result = response.json()

            # 解析响应（OpenAI 兼容格式）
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

        except httpx.ConnectError as e:
            error_detail = f"连接失败: 无法连接到服务器 {self.base_url}"
            if self.proxy:
                error_detail += f" (代理: {self.proxy})"
            self.logger.error("[LLM] 连接错误 | provider=%s | model=%s | detail=%s",
                              self.provider, self.model_name, error_detail)
            raise ValueError(error_detail) from e
        except httpx.HTTPStatusError as e:
            error_detail = f"{e.response.status_code}"
            try:
                error_content = await e.response.aread()
                error_detail += f" - {error_content.decode()}"
            except Exception as read_err:
                error_detail += f" - (无法读取错误响应: {read_err})"

            # 针对 404 错误提供诊断提示
            if e.response.status_code == 404:
                error_detail += "\n\n404 错误可能的原因："
                error_detail += f"\n1. 推理接入点 ID '{self.model_name}' 不正确或不存在"
                error_detail += "\n2. 请检查火山引擎控制台中的接入点 ID 是否正确"
                error_detail += "\n3. 确认接入点状态为'运行中'"
                error_detail += "\n4. 确认 API Key 是该接入点的 API Key"

            self.logger.error(f"字节跳动豆包 API 错误: {error_detail}")
            raise ValueError(error_detail) from e
        except Exception as e:
            error_detail = f"{type(e).__name__}: {str(e) if str(e) else '(无错误信息)'}"
            self.logger.error(f"字节跳动豆包 LLM 调用失败: {error_detail}\n{traceback.format_exc()}")
            raise ValueError(error_detail) from e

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

        # 构建基础 payload
        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": True,
        }

        # 处理深度思考参数 thinking
        thinking_param = kwargs.pop("thinking", None)
        if thinking_param:
            if isinstance(thinking_param, dict):
                payload["thinking"] = thinking_param
            elif isinstance(thinking_param, str):
                payload["thinking"] = {"type": thinking_param}
            else:
                self.logger.warning(f"无效的 thinking 参数格式: {thinking_param}")

        # 处理推理强度参数 reasoning_effort
        reasoning_effort = kwargs.pop("reasoning_effort", None)
        if reasoning_effort:
            valid_efforts = ["minimal", "low", "medium", "high"]
            if reasoning_effort in valid_efforts:
                payload["reasoning_effort"] = reasoning_effort
            else:
                self.logger.warning(f"无效的 reasoning_effort 值: {reasoning_effort}，有效值为: {valid_efforts}")

        # 添加其他参数
        payload.update(kwargs)

        # 调试日志：记录关键参数
        debug_params = []
        if "thinking" in payload:
            debug_params.append(f"thinking={payload['thinking']}")
        if "reasoning_effort" in payload:
            debug_params.append(f"reasoning_effort={payload['reasoning_effort']}")
        if debug_params:
            self.logger.debug(f"[豆包流式请求参数] {', '.join(debug_params)}")

        input_tokens = 0
        output_tokens = 0
        import time
        _stream_start = time.time()
        self.logger.info("[LLM] 流式调用开始 | provider=%s | model=%s", self.provider, self.model_name)

        self.logger.debug(f"[豆包流式请求] URL={self.base_url}, model={self.model_name}")

        try:
            async with self._create_client() as client:
                async with client.stream(
                    "POST",
                    self.base_url,
                    json=payload,
                    headers=headers
                ) as response:
                    self.logger.debug(f"[豆包流式响应] status={response.status_code}")
                    response.raise_for_status()

                    # SSE 格式（OpenAI 兼容）
                    async for line in response.aiter_lines():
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

                            # 提取 usage 信息（通常在最后一个 chunk 中）
                            usage = data.get("usage")
                            if usage:
                                input_tokens = usage.get("prompt_tokens", 0)
                                output_tokens = usage.get("completion_tokens", 0)
                                yield StreamChunk(
                                    type=StreamChunkType.USAGE,
                                    input_tokens=input_tokens
                                )

                        except (json.JSONDecodeError, KeyError, IndexError) as e:
                            self.logger.warning(f"解析 SSE 数据失败: {e}, data_str={data_str[:100]}")
                            continue

            _elapsed = time.time() - _stream_start
            self.logger.info(
                "[LLM] 流式调用完成 | provider=%s | model=%s | input_tokens=%d | output_tokens=%d | elapsed=%.2fs",
                self.provider, self.model_name, input_tokens, output_tokens, _elapsed,
            )
        except httpx.ConnectError as e:
            error_detail = f"连接失败: 无法连接到服务器 {self.base_url}"
            if self.proxy:
                error_detail += f" (代理: {self.proxy})"
            self.logger.error(f"字节跳动豆包连接错误: {error_detail}\n{traceback.format_exc()}")
            yield StreamChunk(type=StreamChunkType.ERROR, error=error_detail)
        except httpx.HTTPStatusError as e:
            error_detail = f"{e.response.status_code}"
            try:
                error_content = await e.response.aread()
                error_detail += f" - {error_content.decode()}"
            except Exception as read_err:
                error_detail += f" - (无法读取错误响应: {read_err})"

            # 针对 404 错误提供诊断提示
            if e.response.status_code == 404:
                error_detail += "\n\n404 错误可能的原因："
                error_detail += f"\n1. 推理接入点 ID '{self.model_name}' 不正确或不存在"
                error_detail += "\n2. 请检查火山引擎控制台中的接入点 ID 是否正确"
                error_detail += "\n3. 确认接入点状态为'运行中'"
                error_detail += "\n4. 确认 API Key 是该接入点的 API Key"

            self.logger.error(f"字节跳动豆包 API 错误: {error_detail}")
            yield StreamChunk(type=StreamChunkType.ERROR, error=f"API 请求失败: {error_detail}")
        except Exception as e:
            error_detail = f"{type(e).__name__}: {str(e) if str(e) else '(无错误信息)'}"
            self.logger.error(f"字节跳动豆包 LLM 流式调用失败: {error_detail}\n{traceback.format_exc()}")
            yield StreamChunk(type=StreamChunkType.ERROR, error=error_detail)

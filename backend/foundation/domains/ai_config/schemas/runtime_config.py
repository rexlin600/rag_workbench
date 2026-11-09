"""运行时配置 dataclass（从本地 DB 读取，替代 platform HTTP client）"""

from dataclasses import dataclass
from typing import Any


@dataclass
class LLMRuntimeConfig:
    """运行时 LLM 配置快照（从本地 llm_config 表读取）。"""
    id: int | None
    provider: str
    model_name: str
    model_display_name: str
    base_url: str | None
    credential_id: int | None
    max_input_tokens: int | None
    max_output_tokens: int | None
    context_window: int | None
    supports_reasoning: bool
    supports_streaming: bool
    supports_vision: bool
    supports_function: bool
    default_parameters: dict[str, Any]
    provider_extra: dict[str, Any]
    extra_headers: dict[str, str] | None
    is_enabled: bool
    deleted_flag: bool
    tokenizer_path: str | None = None
    sort_order: int = 0


@dataclass
class RerankRuntimeConfig:
    """运行时 Rerank 配置快照（从本地 rerank_config 表读取）。"""
    id: int | None
    provider: str
    model_name: str
    model_display_name: str
    parameters: Any
    is_enabled: bool
    deleted_flag: bool
    tokenizer_path: str | None = None
    # 凭据绑定 ID（远程 rerank API 的唯一合法密钥源，随快照透传给策略层）
    credential_id: int | None = None


@dataclass
class PromptTemplateRuntime:
    """运行时提示词模板快照（从本地 prompt_template 表读取）。"""
    id: int | None
    template_code: str
    template_name: str
    template_type: int
    language: int
    version: str
    system_prompt: str | None
    user_prompt_template: str
    variables: dict[str, Any]
    example_input: dict[str, Any] | None
    example_output: str | None
    description: str | None
    is_enabled: bool
    deleted_flag: bool

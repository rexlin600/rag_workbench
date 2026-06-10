"""运行时配置 dataclass（从本地 DB 读取，替代 platform HTTP client）"""

from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class LLMRuntimeConfig:
    """运行时 LLM 配置快照（从本地 llm_config 表读取）。"""
    id: Optional[int]
    provider: str
    model_name: str
    model_display_name: str
    base_url: Optional[str]
    api_key_env: Optional[str]
    max_input_tokens: Optional[int]
    max_output_tokens: Optional[int]
    context_window: Optional[int]
    supports_reasoning: bool
    supports_streaming: bool
    supports_vision: bool
    supports_function: bool
    default_parameters: Dict[str, Any]
    provider_extra: Dict[str, Any]
    extra_headers: Optional[Dict[str, str]]
    is_enabled: bool
    deleted_flag: bool
    tokenizer_path: Optional[str] = None
    sort_order: int = 0


@dataclass
class RerankRuntimeConfig:
    """运行时 Rerank 配置快照（从本地 rerank_config 表读取）。"""
    id: Optional[int]
    provider: str
    model_name: str
    model_display_name: str
    parameters: Any
    is_enabled: bool
    deleted_flag: bool
    tokenizer_path: Optional[str] = None


@dataclass
class PromptTemplateRuntime:
    """运行时提示词模板快照（从本地 prompt_template 表读取）。"""
    id: Optional[int]
    template_code: str
    template_name: str
    template_type: int
    language: int
    version: str
    system_prompt: Optional[str]
    user_prompt_template: str
    variables: Dict[str, Any]
    example_input: Optional[Dict[str, Any]]
    example_output: Optional[str]
    description: Optional[str]
    is_enabled: bool
    deleted_flag: bool

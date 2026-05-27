"""HTTP client for fetching LLM/Rerank configs from lite_platform capability endpoints."""
import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx

from core.config import PLATFORM_BASE_URL
from services.platform.capability_auth import service_token_manager

logger = logging.getLogger(__name__)
_FETCH_TIMEOUT = httpx.Timeout(connect=5.0, read=30.0, write=10.0, pool=5.0)
_CACHE_TTL = 60  # seconds


@dataclass
class LLMRuntimeConfig:
    """运行时 LLM 配置快照（从 platform API 获取）。"""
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


@dataclass
class RerankRuntimeConfig:
    """运行时 Rerank 配置快照（从 platform API 获取）。"""
    id: Optional[int]
    provider: str
    model_name: str
    model_display_name: str
    parameters: Any
    is_enabled: bool
    deleted_flag: bool


@dataclass
class PromptTemplateRuntime:
    """运行时提示词模板快照（从 platform API 获取）。"""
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
    is_default: bool
    is_system: bool
    description: Optional[str]
    is_enabled: bool
    deleted_flag: bool


class PlatformConfigService:
    """从 lite_platform 获取 LLM/Rerank 配置的 HTTP 客户端，带 per-ID TTL 缓存。"""

    def __init__(self) -> None:
        self._llm_cache: Dict[int, tuple[LLMRuntimeConfig, float]] = {}
        self._rerank_cache: Dict[int, tuple[RerankRuntimeConfig, float]] = {}
        self._prompt_template_cache: Dict[int, tuple[PromptTemplateRuntime, float]] = {}
        self._lock = asyncio.Lock()

    async def get_llm_config(self, config_id: int) -> LLMRuntimeConfig:
        """获取 LLM 配置，带 60s TTL 缓存。"""
        now = time.monotonic()
        cached = self._llm_cache.get(config_id)
        if cached and cached[1] > now:
            return cached[0]

        async with self._lock:
            cached = self._llm_cache.get(config_id)
            if cached and cached[1] > now:
                return cached[0]

            token = await service_token_manager.get_token()
            url = f"{PLATFORM_BASE_URL}/api/v1/capability/llm-configs/{config_id}"
            headers = {"Authorization": f"Bearer {token}"}

            async with httpx.AsyncClient(timeout=_FETCH_TIMEOUT) as client:
                try:
                    resp = await client.get(url, headers=headers)
                except httpx.RequestError as exc:
                    raise RuntimeError(f"无法连接 lite_platform 获取 LLM 配置: {exc}") from exc

            if resp.status_code == 404:
                raise ValueError(f"LLM config id={config_id} 不存在或已删除")
            if resp.status_code != 200:
                raise RuntimeError(
                    f"lite_platform LLM 配置获取失败 status={resp.status_code} body={resp.text[:200]}"
                )

            data = resp.json()
            config = LLMRuntimeConfig(
                id=data.get("id"),
                provider=data.get("provider"),
                model_name=data.get("model_name"),
                model_display_name=data.get("model_display_name"),
                base_url=data.get("base_url"),
                api_key_env=data.get("api_key_env"),
                max_input_tokens=data.get("max_input_tokens"),
                max_output_tokens=data.get("max_output_tokens"),
                context_window=data.get("context_window"),
                supports_reasoning=data.get("supports_reasoning", False),
                supports_streaming=data.get("supports_streaming", False),
                supports_vision=data.get("supports_vision", False),
                supports_function=data.get("supports_function", False),
                default_parameters=dict(data.get("default_parameters") or {}),
                provider_extra=dict(data.get("provider_extra") or {}),
                extra_headers=dict(data.get("extra_headers")) if data.get("extra_headers") else None,
                is_enabled=data.get("is_enabled", False),
                deleted_flag=data.get("deleted_flag", False),
            )

            self._llm_cache[config_id] = (config, time.monotonic() + _CACHE_TTL)
            logger.debug("[PlatformConfig] cached LLM config id=%s for %ds", config_id, _CACHE_TTL)
            return config

    async def get_rerank_config(self, config_id: int) -> RerankRuntimeConfig:
        """获取 Rerank 配置，带 60s TTL 缓存。"""
        now = time.monotonic()
        cached = self._rerank_cache.get(config_id)
        if cached and cached[1] > now:
            return cached[0]

        async with self._lock:
            cached = self._rerank_cache.get(config_id)
            if cached and cached[1] > now:
                return cached[0]

            token = await service_token_manager.get_token()
            url = f"{PLATFORM_BASE_URL}/api/v1/capability/rerank-configs/{config_id}"
            headers = {"Authorization": f"Bearer {token}"}

            async with httpx.AsyncClient(timeout=_FETCH_TIMEOUT) as client:
                try:
                    resp = await client.get(url, headers=headers)
                except httpx.RequestError as exc:
                    raise RuntimeError(f"无法连接 lite_platform 获取 Rerank 配置: {exc}") from exc

            if resp.status_code == 404:
                raise ValueError(f"Rerank config id={config_id} 不存在或已删除")
            if resp.status_code != 200:
                raise RuntimeError(
                    f"lite_platform Rerank 配置获取失败 status={resp.status_code} body={resp.text[:200]}"
                )

            data = resp.json()
            config = RerankRuntimeConfig(
                id=data.get("id"),
                provider=data.get("provider"),
                model_name=data.get("model_name"),
                model_display_name=data.get("model_display_name"),
                parameters=data.get("parameters"),
                is_enabled=data.get("is_enabled", False),
                deleted_flag=data.get("deleted_flag", False),
            )

            self._rerank_cache[config_id] = (config, time.monotonic() + _CACHE_TTL)
            logger.debug("[PlatformConfig] cached Rerank config id=%s for %ds", config_id, _CACHE_TTL)
            return config

    async def validate_llm_config(self, config_id: int, label: str = "LLM") -> None:
        """验证 LLM 配置存在且启用（用于配置保存前的校验）。"""
        config = await self.get_llm_config(config_id)
        if not config.is_enabled or config.deleted_flag:
            raise ValueError(f"未找到或未启用{label}配置")

    async def validate_rerank_config(self, config_id: int) -> None:
        """验证 Rerank 配置存在且启用（用于配置保存前的校验）。"""
        config = await self.get_rerank_config(config_id)
        if not config.is_enabled or config.deleted_flag:
            raise ValueError("未找到或未启用 Rerank 配置")

    async def get_prompt_template(self, template_id: int) -> PromptTemplateRuntime:
        """获取提示词模板，带 60s TTL 缓存。"""
        now = time.monotonic()
        cached = self._prompt_template_cache.get(template_id)
        if cached and cached[1] > now:
            return cached[0]

        async with self._lock:
            cached = self._prompt_template_cache.get(template_id)
            if cached and cached[1] > now:
                return cached[0]

            token = await service_token_manager.get_token()
            url = f"{PLATFORM_BASE_URL}/api/v1/capability/prompt-templates/{template_id}"
            headers = {"Authorization": f"Bearer {token}"}

            async with httpx.AsyncClient(timeout=_FETCH_TIMEOUT) as client:
                try:
                    resp = await client.get(url, headers=headers)
                except httpx.RequestError as exc:
                    raise RuntimeError(f"无法连接 lite_platform 获取提示词模板: {exc}") from exc

            if resp.status_code == 404:
                raise ValueError(f"PromptTemplate id={template_id} 不存在或已删除")
            if resp.status_code != 200:
                raise RuntimeError(
                    f"lite_platform 提示词模板获取失败 status={resp.status_code} body={resp.text[:200]}"
                )

            data = resp.json()
            template = PromptTemplateRuntime(
                id=data.get("id"),
                template_code=data.get("template_code"),
                template_name=data.get("template_name"),
                template_type=data.get("template_type"),
                language=data.get("language", 1),
                version=data.get("version", "v1.0"),
                system_prompt=data.get("system_prompt"),
                user_prompt_template=data.get("user_prompt_template"),
                variables=dict(data.get("variables") or {}),
                example_input=data.get("example_input"),
                example_output=data.get("example_output"),
                is_default=data.get("is_default", False),
                is_system=data.get("is_system", False),
                description=data.get("description"),
                is_enabled=data.get("is_enabled", False),
                deleted_flag=data.get("deleted_flag", False),
            )

            self._prompt_template_cache[template_id] = (template, time.monotonic() + _CACHE_TTL)
            logger.debug("[PlatformConfig] cached PromptTemplate id=%s for %ds", template_id, _CACHE_TTL)
            return template

    async def validate_prompt_template(self, template_id: int, label: str = "提示词模板") -> None:
        """验证提示词模板存在且启用（用于配置保存前的校验）。"""
        template = await self.get_prompt_template(template_id)
        if not template.is_enabled or template.deleted_flag:
            raise ValueError(f"未找到或未启用{label}")


# 单例
platform_config_service = PlatformConfigService()

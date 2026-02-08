"""
QA 默认配置分区 JSONB 对象模型
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class PromptConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt_template_mode: str = Field("system", description="提示词模式: system/custom")
    prompt_template_id: Optional[int] = Field(None, description="提示词模板 ID")
    custom_system_prompt: Optional[str] = Field(None, description="自定义系统提示词")
    custom_user_prompt_template: Optional[str] = Field(None, description="自定义用户提示词模板")


class AnswerLLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_config_id: int = Field(..., description="回答 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="回答 LLM 参数")


class SummaryLLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_config_id: int = Field(..., description="摘要 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="摘要 LLM 参数")


class RetrievalConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retrieve_n: int = Field(100, ge=1, description="向量检索候选数量 N")
    top_k: int = Field(10, ge=1, description="召回数量 Top-K")
    similarity_threshold: float = Field(0.0, ge=0.0, le=1.0, description="相似度阈值")
    enable_rerank: bool = Field(False, description="是否启用 Rerank")
    rerank_model_id: Optional[int] = Field(None, description="Rerank 模型 ID")
    rerank_top_n: int = Field(5, ge=1, description="Rerank 后返回的 Top-N")
    rerank_threshold: float = Field(0.0, ge=0.0, le=1.0, description="Rerank 阈值")

    @model_validator(mode="after")
    def _validate_ranges(self):
        if self.top_k > self.retrieve_n:
            raise ValueError("retrieval_config.top_k 不得超过 retrieve_n")
        if self.rerank_top_n > self.top_k:
            raise ValueError("retrieval_config.rerank_top_n 不得超过 top_k")
        if self.rerank_threshold < self.similarity_threshold:
            raise ValueError("retrieval_config.rerank_threshold 不得低于 similarity_threshold")
        if self.enable_rerank and not self.rerank_model_id:
            raise ValueError("retrieval_config.enable_rerank=true 时必须提供 rerank_model_id")
        return self


class MemoryConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(True, description="是否启用记忆注入")
    recent_turns: int = Field(6, ge=0, description="最近 N 轮对话注入数量")
    summary_enabled: bool = Field(True, description="是否启用会话滚动摘要")
    summary_max_tokens: int = Field(600, ge=0, description="摘要最大长度")
    summary_update: str = Field("on_overflow", description="摘要更新策略: every_turn/on_overflow")

    @field_validator("summary_update")
    @classmethod
    def _validate_summary_update(cls, v: str):
        allowed = {"every_turn", "on_overflow"}
        if v not in allowed:
            raise ValueError("memory_config.summary_update 仅支持 every_turn/on_overflow")
        return v


class QAConfigSections(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt_config: PromptConfig
    answer_llm_config: AnswerLLMConfig
    summary_llm_config: SummaryLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig

"""QA 默认配置分区 JSONB 对象模型（服务层运行时内部 DTO）"""
from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class AnswerLLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_config_id: int = Field(..., description="应答 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="应答 LLM 参数")
    prompt_template_mode: str = Field("system", description="提示词模式: system")
    prompt_template_id: Optional[int] = Field(None, description="提示词模板 ID")


class FastLLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_config_id: int = Field(..., description="快速 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="快速 LLM 参数")
    prompt_template_config: list["FastPromptTemplateConfig"] = Field(
        default_factory=list, description="快速场景提示词绑定配置"
    )

    @model_validator(mode="after")
    def _validate_prompt_template_config(self):
        categories = [c.category for c in self.prompt_template_config]
        if len(categories) != len(set(categories)):
            raise ValueError("fast_llm_config.prompt_template_config 不允许重复 category")
        return self


class FastPromptTemplateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: int = Field(..., description="场景类别: 1-生成摘要, 2-查询重写")
    enabled: bool = Field(True, description="是否启用该场景")
    summary_max_tokens: Optional[int] = Field(None, ge=0, description="摘要最大长度(仅生成摘要场景)")
    summary_update: Optional[str] = Field(None, description="摘要更新策略: every_turn/on_overflow(仅生成摘要场景)")
    prompt_template_id: Optional[int] = Field(None, description="提示词模板 ID")
    prompt_template_mode: str = Field("system", description="提示词模式: system")

    @field_validator("category")
    @classmethod
    def _validate_category(cls, v: int):
        if v not in {1, 2}:
            raise ValueError("fast_llm_config.prompt_template_config.category 仅支持 1(生成摘要)/2(查询重写)")
        return v

    @field_validator("prompt_template_mode")
    @classmethod
    def _validate_prompt_mode(cls, v: str):
        if v != "system":
            raise ValueError("fast_llm_config.prompt_template_mode 仅支持 system")
        return v

    @model_validator(mode="after")
    def _validate_summary_fields(self):
        if self.category == 1:
            if self.summary_update is None:
                self.summary_update = "on_overflow"
            if self.summary_max_tokens is None:
                self.summary_max_tokens = 600
            allowed = {"every_turn", "on_overflow"}
            if self.summary_update not in allowed:
                raise ValueError("fast_llm_config.summary_update 仅支持 every_turn/on_overflow")
        else:
            self.summary_update = None
            self.summary_max_tokens = None
        return self


class RetrievalConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retrieve_n: int = Field(100, ge=1, description="向量检索候选数量 N")
    top_k: int = Field(10, ge=1, description="召回数量 Top-K")
    similarity_threshold: float = Field(0.0, ge=0.0, le=1.0, description="相似度阈值")
    enable_rerank: bool = Field(False, description="是否启用 Rerank")
    rerank_model_id: Optional[int] = Field(None, description="Rerank 模型 ID")
    rerank_top_n: int = Field(5, ge=1, le=200, description="Rerank 后返回的 Top-N")
    rerank_threshold: float = Field(0.0, ge=0.0, le=1.0, description="Rerank 阈值")
    enable_bm25: bool = Field(False, description="启用 BM25 关键词检索与向量检索 RRF 融合")
    query_expansion_enabled: bool = Field(False, description="启用查询扩展")
    query_expansion_count: int = Field(2, ge=1, le=4, description="查询扩展变体数")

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
    model_config = ConfigDict(extra="ignore")

    enabled: bool = Field(True, description="是否启用记忆注入")
    related_top_n: int = Field(3, ge=0, le=10, description="相关历史 Top-N对话注入数量（1轮=1组Q+A）")
    scan_limit_turns: int = Field(3, ge=1, le=10, description="会话历史扫描上限（轮次，1轮=1组Q+A），候选池大小")
    denoise_enabled: bool = Field(True, description="过滤低价值轮次")
    dedup_threshold: float = Field(0.9, ge=0.5, le=1.0, description="语义去重阈值 (余弦相似度 > 此值视为重复)")
    relevance_min_score: float = Field(
        0.4, ge=0.0, le=1.0,
        description=(
            "语义相关性过滤阈值。仅保留相似度高于此值的记忆轮次。"
            "embedding 模式下为 Q-Q 向量相似度（建议 0.35–0.5）；"
            "降级为 SequenceMatcher 时为字符重叠率（建议 0.1–0.2）。"
        ),
    )
    session_history_scan_enabled: bool = Field(False, description="全量会话历史扫描")
    session_history_max_messages: int = Field(2000, ge=100, le=10000, description="全量扫描的消息数上限")

    @model_validator(mode="after")
    def _validate_memory_ranges(self):
        if self.related_top_n > self.scan_limit_turns:
            raise ValueError("memory_config.related_top_n 不得超过 scan_limit_turns")
        return self


class QAConfigSections(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_llm_config: AnswerLLMConfig
    evaluation_llm_config: AnswerLLMConfig
    fast_llm_config: FastLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig

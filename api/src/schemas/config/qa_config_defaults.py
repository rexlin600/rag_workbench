"""
知识问答默认配置 Schema (DTO)
用于 API 请求和响应的数据模型（仅 JSONB 分区）
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from src.schemas.config.qa_config_sections import (
    AnswerLLMConfig,
    MemoryConfig,
    PromptConfig,
    RetrievalConfig,
    SummaryLLMConfig,
)


class QAConfigDefaultsBase(BaseModel):
    """知识问答默认配置基础模型"""

    name: str = Field(max_length=64, description="配置名称")
    description: Optional[str] = Field(default=None, description="配置描述")
    prompt_config: PromptConfig = Field(..., description="提示词配置(JSONB)")
    answer_llm_config: AnswerLLMConfig = Field(..., description="回答 LLM 配置(JSONB)")
    summary_llm_config: SummaryLLMConfig = Field(..., description="摘要 LLM 配置(JSONB)")
    retrieval_config: RetrievalConfig = Field(..., description="检索配置(JSONB)")
    memory_config: MemoryConfig = Field(..., description="记忆配置(JSONB)")
    is_active: bool = Field(default=True, description="是否为当前激活的配置")


class QAConfigDefaultsCreate(QAConfigDefaultsBase):
    """创建知识问答默认配置的请求模型"""

    pass


class QAConfigDefaultsUpdate(BaseModel):
    """更新知识问答默认配置的请求模型"""

    name: Optional[str] = Field(default=None, max_length=64, description="配置名称")
    description: Optional[str] = Field(default=None, description="配置描述")
    prompt_config: Optional[PromptConfig] = Field(default=None, description="提示词配置(JSONB)")
    answer_llm_config: Optional[AnswerLLMConfig] = Field(default=None, description="回答 LLM 配置(JSONB)")
    summary_llm_config: Optional[SummaryLLMConfig] = Field(default=None, description="摘要 LLM 配置(JSONB)")
    retrieval_config: Optional[RetrievalConfig] = Field(default=None, description="检索配置(JSONB)")
    memory_config: Optional[MemoryConfig] = Field(default=None, description="记忆配置(JSONB)")
    is_active: Optional[bool] = Field(default=None, description="是否为当前激活的配置")


class PromptTemplateInfo(BaseModel):
    """提示词模板信息（嵌套）"""

    id: int
    template_name: str
    template_type: int
    system_prompt: Optional[str] = None
    user_prompt_template: str | None = None
    is_default: bool = False
    is_enabled: bool = False


class LLMConfigInfo(BaseModel):
    """LLM 配置信息（嵌套）"""

    id: int
    provider: str
    provider_display_name: str
    model_name: str
    model_display_name: str
    description: Optional[str] = None


class RerankConfigInfo(BaseModel):
    """Rerank 配置信息（嵌套）"""

    id: int
    provider: str
    provider_display_name: str
    model_name: str
    model_display_name: str
    description: Optional[str] = None


class QAConfigDefaultsRead(QAConfigDefaultsBase):
    """知识问答默认配置响应模型"""

    id: int
    created_at: datetime
    updated_at: datetime


class QAConfigDefaultsWithRelations(QAConfigDefaultsRead):
    """带关联信息的知识问答默认配置响应模型"""

    prompt_template: Optional[PromptTemplateInfo] = None
    llm_config: Optional[LLMConfigInfo] = None
    rerank_model: Optional[RerankConfigInfo] = None

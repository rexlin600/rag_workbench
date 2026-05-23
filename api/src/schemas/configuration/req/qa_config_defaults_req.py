from typing import Optional

from pydantic import BaseModel, Field

from src.schemas.configuration.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    FastLLMConfig,
    MemoryConfig,
    RetrievalConfig,
)


class QAConfigDefaultsCreate(BaseModel):
    """创建知识问答默认配置的请求模型"""

    name: str = Field(max_length=64, description="配置名称")
    description: Optional[str] = Field(default=None, description="配置描述")
    answer_llm_config: AnswerLLMConfig = Field(..., description="应答 LLM 配置")
    evaluation_llm_config: AnswerLLMConfig = Field(..., description="评估 LLM 配置")
    retrieval_config: RetrievalConfig = Field(..., description="检索配置")
    memory_config: MemoryConfig = Field(..., description="记忆配置")
    is_active: bool = Field(default=True, description="是否为当前激活的配置")


class QAConfigDefaultsUpdate(BaseModel):
    """更新知识问答默认配置的请求模型"""

    name: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = None
    answer_llm_config: Optional[AnswerLLMConfig] = None
    evaluation_llm_config: Optional[AnswerLLMConfig] = None
    retrieval_config: Optional[RetrievalConfig] = None
    memory_config: Optional[MemoryConfig] = None
    fast_llm_config: Optional[FastLLMConfig] = Field(default=None, deprecated=True, description="旧格式兼容，建议使用 memory_config.summary_scene / retrieval_config.rewrite_scene")
    is_active: Optional[bool] = None

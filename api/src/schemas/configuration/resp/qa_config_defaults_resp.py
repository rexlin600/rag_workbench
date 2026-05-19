from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from src.schemas.configuration.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    FastLLMConfig,
    MemoryConfig,
    RetrievalConfig,
)


class PromptTemplateInfo(BaseModel):
    """提示词模板信息（嵌套）"""

    id: int
    template_name: str
    template_type: int
    system_prompt: Optional[str] = None
    user_prompt_template: Optional[str] = None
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


class QAConfigDefaultsRead(BaseModel):
    """知识问答默认配置响应模型"""

    id: int
    name: str
    description: Optional[str] = None
    answer_llm_config: AnswerLLMConfig
    evaluation_llm_config: AnswerLLMConfig
    fast_llm_config: FastLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig
    is_active: bool
    created_at: datetime
    updated_at: datetime


class QAConfigDefaultsWithRelations(QAConfigDefaultsRead):
    """带关联信息的知识问答默认配置响应模型"""

    prompt_template: Optional[PromptTemplateInfo] = None
    llm_config: Optional[LLMConfigInfo] = None
    rerank_model: Optional[RerankConfigInfo] = None

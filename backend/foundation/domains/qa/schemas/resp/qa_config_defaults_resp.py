from datetime import datetime

from pydantic import BaseModel

from foundation.domains.qa.schemas.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    RetrievalConfig,
)


class PromptTemplateInfo(BaseModel):
    """提示词模板信息（嵌套）"""

    id: int
    template_name: str
    template_type: int
    system_prompt: str | None = None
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
    description: str | None = None


class RerankConfigInfo(BaseModel):
    """Rerank 配置信息（嵌套）"""

    id: int
    provider: str
    provider_display_name: str
    model_name: str
    model_display_name: str
    description: str | None = None


class QAConfigDefaultsRead(BaseModel):
    """知识问答默认配置响应模型"""

    id: int
    name: str
    description: str | None = None
    answer_llm_config: AnswerLLMConfig
    retrieval_config: RetrievalConfig
    is_active: bool
    created_at: datetime
    updated_at: datetime


class QAConfigDefaultsWithRelations(QAConfigDefaultsRead):
    """带关联信息的知识问答默认配置响应模型"""

    prompt_template: PromptTemplateInfo | None = None
    llm_config: LLMConfigInfo | None = None
    rerank_model: RerankConfigInfo | None = None

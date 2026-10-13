from typing import Any

from pydantic import BaseModel, Field

from foundation.domains.qa.schemas.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    RetrievalConfig,
)


class QAConfigDefaultsCreate(BaseModel):
    """创建知识问答默认配置的请求模型"""

    name: str = Field(max_length=64, description="配置名称")
    description: str | None = Field(default=None, description="配置描述")
    answer_llm_config: AnswerLLMConfig = Field(..., description="应答 LLM 配置")
    retrieval_config: RetrievalConfig = Field(..., description="检索配置")
    is_active: bool = Field(default=True, description="是否为当前激活的配置")


class QAConfigDefaultsUpdate(BaseModel):
    """更新知识问答默认配置的请求模型"""

    name: str | None = Field(default=None, max_length=64)
    description: str | None = None
    answer_llm_config: AnswerLLMConfig | None = None
    retrieval_config: RetrievalConfig | None = None
    fast_llm_config: dict[str, Any] | None = Field(
        default=None,
        description="快速场景配置；包含意图识别和提示词优化节点",
    )
    rewrite_scene: dict[str, Any] | None = Field(
        default=None,
        description="规划检索节点配置",
    )
    knowledge_base: dict[str, Any] | None = Field(
        default=None,
        description="默认知识空间绑定",
    )
    is_active: bool | None = None

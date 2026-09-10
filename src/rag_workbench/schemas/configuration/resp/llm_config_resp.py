from datetime import datetime

from sqlmodel import Field

from rag_workbench.schemas.configuration.dto.llm_config_dto import LLMConfigBase


class LLMConfigRead(LLMConfigBase):
    """读取LLM配置的响应模型"""

    id: int = Field(description="物理主键")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")

from datetime import datetime

from sqlmodel import Field

from foundation.domains.ai_config.schemas.dto.rerank_config_dto import RerankConfigBase


class RerankConfigRead(RerankConfigBase):
    """读取 Rerank 模型的响应模型"""

    id: int = Field(description="物理主键")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")

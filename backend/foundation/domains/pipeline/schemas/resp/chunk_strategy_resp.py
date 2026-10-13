from datetime import datetime

from sqlmodel import Field

from foundation.domains.pipeline.schemas.dto.chunk_strategy_dto import (
    ChunkingStrategyBase,
)


class ChunkingStrategyRead(ChunkingStrategyBase):
    """读取分块策略的响应模型"""

    id: int = Field(description="物理主键")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")

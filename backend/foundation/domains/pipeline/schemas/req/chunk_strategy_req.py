from typing import Any

from sqlmodel import Field, SQLModel

from foundation.domains.pipeline.schemas.dto.chunk_strategy_dto import (
    ChunkingStrategyBase,
)


class ChunkingStrategyCreate(ChunkingStrategyBase):
    """创建分块策略的请求模型"""



class ChunkingStrategyUpdate(SQLModel):
    """更新分块策略的请求模型"""

    category: str | None = Field(default=None, max_length=50)
    display_name: str | None = Field(default=None, max_length=100)
    icon: str | None = Field(default=None, max_length=10)
    description: str | None = None
    use_cases: list[str] | None = None
    class_path: str | None = Field(default=None, max_length=255)
    parameters: list[dict[str, Any]] | None = None
    is_enable: bool | None = None

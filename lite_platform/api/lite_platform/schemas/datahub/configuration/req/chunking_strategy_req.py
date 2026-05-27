from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel

from lite_platform.schemas.datahub.configuration.dto.chunking_strategy_dto import ChunkingStrategyBase


class ChunkingStrategyCreate(ChunkingStrategyBase):
    """创建分块策略的请求模型"""

    pass


class ChunkingStrategyUpdate(SQLModel):
    """更新分块策略的请求模型"""

    category: Optional[str] = Field(default=None, max_length=50)
    display_name: Optional[str] = Field(default=None, max_length=100)
    icon: Optional[str] = Field(default=None, max_length=10)
    description: Optional[str] = None
    use_cases: Optional[List[str]] = None
    class_path: Optional[str] = Field(default=None, max_length=255)
    parameters: Optional[List[Dict[str, Any]]] = None
    is_enable: Optional[bool] = None

from typing import Any, Dict

from pydantic import BaseModel, Field


class Document(BaseModel):
    """文档模型，包含内容和元数据"""

    content: str = Field(description="文档内容")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="文档元数据")

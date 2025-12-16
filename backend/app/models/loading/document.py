"""
文档数据模型 - 基于 Pydantic
"""

from typing import Dict, Any, Optional
from pydantic import BaseModel, Field


class Document(BaseModel):
    """文档对象，包含内容和元数据"""

    content: str = Field(..., description="文档内容")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="文档元数据")

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return self.model_dump()

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Document":
        """从字典创建Document对象"""
        return cls(**data)

    class Config:
        """Pydantic 配置"""

        json_encoders = {
            # 可以添加自定义编码器
        }

"""
文档 Schema (DTO)
用于表示加载和切块后的文档
"""

from typing import Dict, Any
from pydantic import BaseModel, Field


class Document(BaseModel):
    """文档模型，包含内容和元数据"""

    content: str = Field(description="文档内容")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="文档元数据")

    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典格式

        Returns:
            Dict[str, Any]: 包含 content 和 metadata 的字典
        """
        return {
            "content": self.content,
            "metadata": self.metadata,
        }

    class Config:
        """Pydantic 配置"""

        json_encoders = {
            # 可以添加自定义编码器
        }


"""
Package-internal data models: Document, LoaderConfig, etc.
These replace the src.schemas.* imports from the original application.
"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class Document(BaseModel):
    """文档模型，包含内容和元数据"""

    content: str = Field(description="文档内容")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="文档元数据")


class LoaderConfig(BaseModel):
    """加载器配置模型"""

    id: str = Field(description="加载器ID")
    name: str = Field(description="加载器名称")
    file_types: List[str] = Field(default_factory=list, description="支持的文件类型列表")
    params: Dict[str, Any] = Field(default_factory=dict, description="加载器参数")
    enable: bool = Field(default=True, description="是否启用")
    class_path: Optional[str] = Field(default=None, description="加载器类的完整路径")
    extension_to_file_type_map: Optional[Dict[str, str]] = Field(
        default_factory=dict, description="扩展名到文件类型代码的映射"
    )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LoaderConfig":
        return cls(**data)

    model_config = ConfigDict()

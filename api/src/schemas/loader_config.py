"""
加载器配置 Schema (DTO)
用于加载器的配置信息
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class LoaderConfig(BaseModel):
    """加载器配置模型"""

    id: str = Field(description="加载器ID")
    name: str = Field(description="加载器名称")
    file_types: List[str] = Field(
        default_factory=list, description="支持的文件类型列表"
    )
    params: Dict[str, Any] = Field(default_factory=dict, description="加载器参数")
    enable: bool = Field(default=True, description="是否启用")
    class_path: Optional[str] = Field(default=None, description="加载器类的完整路径")
    extension_to_file_type_map: Optional[Dict[str, str]] = Field(
        default_factory=dict,
        description="扩展名到文件类型代码的映射，用于文件类型推断",
    )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LoaderConfig":
        """
        从字典创建配置模型

        Args:
            data: 配置字典

        Returns:
            LoaderConfig: 配置模型实例
        """
        return cls(**data)

    class Config:
        """Pydantic 配置"""

        json_encoders = {
            # 可以添加自定义编码器
        }


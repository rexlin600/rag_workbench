from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LoaderConfig(BaseModel):
    """加载器配置模型"""

    id: str = Field(description="加载器ID")
    name: str = Field(description="加载器名称")
    file_types: list[str] = Field(default_factory=list, description="支持的文件类型列表")
    params: dict[str, Any] = Field(default_factory=dict, description="加载器参数")
    enable: bool = Field(default=True, description="是否启用")
    class_path: str | None = Field(default=None, description="加载器类的完整路径")
    extension_to_file_type_map: dict[str, str] | None = Field(
        default_factory=dict, description="扩展名到文件类型代码的映射"
    )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LoaderConfig":
        return cls(**data)

    model_config = ConfigDict()

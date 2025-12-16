"""
加载器配置模型 - 基于 Pydantic
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class SplitterConfig(BaseModel):
    """切分策略配置"""

    id: str = Field(..., description="切分策略ID")
    priority: int = Field(default=1, description="优先级")
    label: Optional[str] = Field(default=None, description="标签（如：推荐）")
    reason: Optional[str] = Field(default=None, description="推荐原因")


class LoaderConfig(BaseModel):
    """加载器配置模型"""

    id: str = Field(..., description="加载器ID")
    name: str = Field(default="", description="加载器名称")
    desc: str = Field(default="", description="描述")
    icon: str = Field(default="", description="图标")
    lib: str = Field(default="", description="依赖库")
    file_types: List[str] = Field(default_factory=list, description="支持的文件类型")
    output_format: str = Field(default="text_only", description="输出格式")
    params: Dict[str, Any] = Field(default_factory=dict, description="加载器参数")
    splitters: List[SplitterConfig] = Field(
        default_factory=list, description="支持的切分策略"
    )
    enable: bool = Field(default=True, description="是否启用")
    
    class Config:
        extra = "ignore"  # 忽略额外字段（如 class_path, customizable_params 等）

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LoaderConfig":
        """从字典创建LoaderConfig对象"""
        # 创建数据副本，避免修改原始数据
        config_data = data.copy()
        
        # 处理新格式的字段映射
        # 新格式使用 display_name 和 description，需要映射到 name 和 desc
        if "display_name" in config_data:
            config_data["name"] = config_data.pop("display_name")
        if "description" in config_data:
            config_data["desc"] = config_data.pop("description")
        
        # 处理 file_type（单数）转换为 file_types（复数列表）
        # 优先从 extensions 中提取，如果没有则使用 file_type
        if "file_types" not in config_data:
            extensions = config_data.get("extensions", [])
            if extensions:
                # 从扩展名中提取文件类型（去掉点号，转换为小写）
                file_types = [ext.lstrip(".").lower() for ext in extensions if ext]
                config_data["file_types"] = file_types
            elif "file_type" in config_data:
                # 如果没有扩展名，使用 file_type 本身
                file_type = config_data.get("file_type")
                config_data["file_types"] = [file_type.lower()]
            else:
                # 如果都没有，设置为空列表
                config_data["file_types"] = []
        
        # 设置默认值
        if "name" not in config_data or not config_data["name"]:
            config_data["name"] = config_data.get("id", "")
        if "desc" not in config_data:
            config_data["desc"] = ""
        
        # 处理 splitters 列表（如果存在）
        splitters_data = config_data.get("splitters", [])
        if splitters_data:
            splitters = [
                SplitterConfig(**s) if isinstance(s, dict) else s for s in splitters_data
            ]
            config_data["splitters"] = splitters
        
        return cls(**config_data)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return self.model_dump(exclude_none=True)

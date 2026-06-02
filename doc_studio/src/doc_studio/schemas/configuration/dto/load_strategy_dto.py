from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel


class DocumentLoaderBase(SQLModel):
    """文档加载器基础模型"""

    loader_code: str = Field(max_length=100, description="业务主键", index=True, unique=True)
    display_name: str = Field(max_length=100, description="显示名称")
    description: Optional[str] = Field(default=None, max_length=255, description="描述")
    class_path: str = Field(max_length=255, description="加载器类的完整路径")
    is_enable: bool = Field(default=True, description="是否启用")
    parameters: Optional[List[Dict[str, Any]]] = Field(default=None, description="统一参数定义列表")

from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel


class ChunkingStrategyBase(SQLModel):
    """分块策略基础模型"""

    strategy_code: str = Field(max_length=50, description="业务主键", index=True, unique=True)
    category: Optional[str] = Field(default=None, max_length=50, description="策略分类")
    display_name: str = Field(max_length=100, description="显示名称")
    icon: Optional[str] = Field(default=None, max_length=10, description="图标")
    description: Optional[str] = Field(default=None, description="描述")
    use_cases: Optional[List[str]] = Field(default=None, description="使用场景列表")
    class_path: Optional[str] = Field(default=None, max_length=255, description="类路径")
    parameters: Optional[List[Dict[str, Any]]] = Field(default=None, description="统一参数定义列表")
    is_enable: bool = Field(default=True, description="是否启用")

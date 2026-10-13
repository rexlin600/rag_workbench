from typing import Any

from sqlmodel import Field, SQLModel


class ChunkingStrategyBase(SQLModel):
    """分块策略基础模型"""

    strategy_code: str = Field(max_length=50, description="业务主键", index=True, unique=True)
    category: str | None = Field(default=None, max_length=50, description="策略分类")
    display_name: str = Field(max_length=100, description="显示名称")
    icon: str | None = Field(default=None, max_length=10, description="图标")
    description: str | None = Field(default=None, description="描述")
    use_cases: list[str] | None = Field(default=None, description="使用场景列表")
    class_path: str | None = Field(default=None, max_length=255, description="类路径")
    parameters: list[dict[str, Any]] | None = Field(default=None, description="统一参数定义列表")
    is_enable: bool = Field(default=True, description="是否启用")

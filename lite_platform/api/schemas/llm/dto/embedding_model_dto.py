from typing import List, Optional

from sqlmodel import Field, SQLModel


class EmbeddingModelBase(SQLModel):
    """嵌入模型基础模型"""

    provider: str = Field(max_length=64, description="供应商标识")
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=128, description="模型技术名称")
    model_display_name: str = Field(max_length=256, description="模型显示名称")
    is_local: bool = Field(default=True, description="是否本地模型")
    description: Optional[str] = Field(default=None, description="模型描述")
    dimensions: List[int] = Field(description="支持的维度列表 (JSON数组, 第一个值为默认值)")
    max_input_length: Optional[int] = Field(default=None, description="最大输入长度 (Tokens)")
    tokenizer_path: Optional[str] = Field(default=None, max_length=512, description="Tokenizer 路径")
    is_enabled: bool = Field(default=True, description="是否启用")

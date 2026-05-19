from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel


class VectorDatabaseBase(SQLModel):
    """向量数据库基础模型"""

    provider: str = Field(max_length=64, description="供应商标识")
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    vector_db_name: str = Field(max_length=50, description="数据库标识名")
    vector_db_display_name: str = Field(max_length=100, description="展示名称")
    description: Optional[str] = Field(default=None, description="数据库描述信息")
    is_local: bool = Field(default=True, description="是否为本地数据库")
    parameters: List[Dict[str, Any]] = Field(default_factory=list, description="配置参数元数据")
    enable: bool = Field(default=True, description="数据库是否启用")

from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel

from lite_platform.schemas.datahub.configuration.dto.vector_database_dto import VectorDatabaseBase


class VectorDatabaseCreate(VectorDatabaseBase):
    """创建向量数据库的请求模型"""

    pass


class VectorDatabaseUpdate(SQLModel):
    """更新向量数据库的请求模型"""

    provider: Optional[str] = Field(default=None, max_length=64)
    provider_display_name: Optional[str] = Field(default=None, max_length=128)
    vector_db_name: Optional[str] = Field(default=None, max_length=50)
    vector_db_display_name: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = None
    is_local: Optional[bool] = None
    parameters: Optional[List[Dict[str, Any]]] = None
    enable: Optional[bool] = None

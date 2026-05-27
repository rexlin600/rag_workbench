from datetime import datetime

from sqlmodel import Field

from lite_platform.schemas.datahub.configuration.dto.vector_database_dto import VectorDatabaseBase


class VectorDatabaseRead(VectorDatabaseBase):
    """读取向量数据库的响应模型"""

    id: int = Field(description="物理主键")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")

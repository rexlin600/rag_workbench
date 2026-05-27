from typing import List

from pydantic import BaseModel, Field


class VectorDataDeleteRequest(BaseModel):
    """删除向量数据请求"""

    ids: List[str] = Field(..., description="要删除的向量 ID 列表（字符串类型）")

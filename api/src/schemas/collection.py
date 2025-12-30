from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class CollectionBase(BaseModel):
    """集合基础模型"""
    name: str = Field(..., description="集合名称")
    description: Optional[str] = Field(None, description="集合描述")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="集合特定参数")

class CollectionCreate(CollectionBase):
    """创建集合请求模型"""
    dimension: int = Field(..., description="向量维度")
    vector_type: str = Field("FLOAT", description="向量数据类型 (FLOAT, INT8)")
    metric_type: str = Field("L2", description="度量类型 (如 L2, IP, COSINE)")
    schema_fields: List[Dict[str, Any]] = Field(default_factory=list, description="Schema 定义列表，每项包含 name, type")
    # 可以根据不同数据库扩展参数

class CollectionUpdate(BaseModel):
    """更新集合请求模型"""
    description: Optional[str] = Field(None, description="集合描述")
    parameters: Optional[Dict[str, Any]] = Field(None, description="集合特定参数")

class CollectionInfo(CollectionBase):
    """集合信息响应模型"""
    dimension: int = Field(..., description="向量维度")
    vector_type: Optional[str] = Field(None, description="向量数据类型 (FLOAT, INT8)")
    metric_type: Optional[str] = Field(None, description="度量类型")
    status: Optional[str] = Field(None, description="集合状态")
    count: Optional[int] = Field(None, description="数据量")
    created_at: Optional[str] = Field(None, description="创建时间")
    fields_schema: Optional[Dict[str, str]] = Field(None, description="字段Schema定义")

class CollectionPagination(BaseModel):
    """集合分页信息"""
    page: int
    page_size: int
    total: int
    total_pages: int

class CollectionListResponse(BaseModel):
    """集合列表响应模型"""
    items: List[CollectionInfo]
    pagination: CollectionPagination

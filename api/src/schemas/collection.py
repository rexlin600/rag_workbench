from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class CollectionBase(BaseModel):
    """集合基础模型"""
    name: str = Field(
        ...,
        min_length=3,
        max_length=32,
        pattern=r'^[a-zA-Z0-9_-]+$',
        description="集合名称 (3-32位字母、数字、下划线、中划线)"
    )
    description: Optional[str] = Field(None, description="集合描述")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="集合特定参数")

class CollectionCreate(CollectionBase):
    """创建集合请求模型"""
    dimension: int = Field(..., description="向量维度")
    vector_type: str = Field("FLOAT", description="向量数据类型 (FLOAT, INT8)")
    metric_type: str = Field("COSINE", description="度量类型 (COSINE, IP, L2)")
    schema_fields: List[Dict[str, Any]] = Field(default_factory=list, description="Schema 定义列表，每项包含 name, type")
    # 嵌入模型信息（记录推荐的嵌入模型，用于文本查询时参考）
    embedding_provider: Optional[str] = Field(None, description="推荐的嵌入模型提供商")
    embedding_model: Optional[str] = Field(None, description="推荐的嵌入模型名称")
    # 可以根据不同数据库扩展参数

class CollectionInfo(CollectionBase):
    """集合信息响应模型"""
    dimension: int = Field(..., description="向量维度")
    vector_type: Optional[str] = Field(None, description="向量数据类型 (FLOAT, INT8)")
    metric_type: Optional[str] = Field(None, description="度量类型")
    index_type: Optional[str] = Field(None, description="索引类型")
    status: Optional[str] = Field(None, description="集合状态")
    count: Optional[int] = Field(None, description="数据量")
    created_at: Optional[str] = Field(None, description="创建时间")
    fields_schema: Optional[Dict[str, str]] = Field(None, description="字段Schema定义")
    # 嵌入模型信息（创建时手动指定的推荐值）
    embedding_provider: Optional[str] = Field(None, description="推荐的嵌入模型提供商")
    embedding_model: Optional[str] = Field(None, description="推荐的嵌入模型名称")
    # 嵌入模型信息（从 metadata 文件读取的实际值）
    embedding_models_used: Optional[Dict[str, Any]] = Field(None, description="实际使用的嵌入模型统计")
    recommended_query_model: Optional[Dict[str, Any]] = Field(None, description="推荐的查询模型（基于实际数据）")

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

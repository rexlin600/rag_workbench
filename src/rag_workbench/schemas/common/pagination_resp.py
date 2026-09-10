from pydantic import BaseModel, Field


class PaginationInfo(BaseModel):
    """通用分页信息模型"""

    page: int = Field(description="当前页码，从1开始")
    page_size: int = Field(description="每页数量")
    total: int = Field(description="总记录数")
    total_pages: int = Field(description="总页数")

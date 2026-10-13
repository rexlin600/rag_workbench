"""跨域基础类型（只许 pydantic + stdlib）。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class LibraryRef(BaseModel):
    """知识库组合标识（D2 口径：库 = 向量库 + collection 组合，非单一数字 id）。

    三元组唯一确定一个物理 collection；provider 为空字符串表示内置 PostgreSQL/pgvector。
    """

    provider: str = Field(default="", description="向量库供应商标识（空 = 内置 pgvector）")
    db: str = Field(default="", description="向量库数据库名")
    collection: str = Field(description="collection 名")

    def ref_key(self) -> str:
        """稳定字符串键（前端/localStorage 用）：provider::db::collection。"""
        return f"{self.provider}::{self.db}::{self.collection}"

    @classmethod
    def from_key(cls, key: str) -> "LibraryRef":
        parts = key.split("::")
        if len(parts) != 3:
            raise ValueError(f"非法 library ref key: {key!r}")
        return cls(provider=parts[0], db=parts[1], collection=parts[2])


class Document(BaseModel):
    """跨域传递的文档描述（管线产物归属的最小语义）。"""

    doc_id: str
    file_name: str
    file_type: str | None = None
    size_bytes: int | None = None


class CollectionInfo(BaseModel):
    """collection 概要（与 LibraryRef 同构的只读视图）。"""

    provider: str = ""
    db: str = ""
    collection: str
    dimension: int | None = None


class PaginationInfo(BaseModel):
    """分页请求/响应共用口径。"""

    page: int = Field(default=1, ge=1)
    size: int = Field(default=20, ge=1, le=200)
    total: int = Field(default=0, ge=0)

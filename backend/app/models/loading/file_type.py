"""
文件类型模型
对应数据库表: file_types
"""

from sqlalchemy import Column, String, Integer, JSON, BigInteger, Index
from sqlalchemy.orm import relationship
from app.models.base import BaseModel


class FileType(BaseModel):
    """
    文件类型模型

    对应表: file_types
    """

    __tablename__ = "file_types"

    # 物理主键（继承自 BaseModel）
    # id: BIGINT UNSIGNED

    # 业务唯一标识
    type_code = Column(
        String(50),
        nullable=False,
        unique=True,
        index=True,
        comment="业务主键，如 txt, csv, excel",
    )

    # 显示名称
    display_name = Column(String(100), nullable=False, comment="显示名称")

    # 扩展名列表（JSON格式）
    extensions = Column(
        JSON, nullable=False, comment='扩展名列表，如 [".xls", ".xlsx"]'
    )

    # 排序权重
    sort_order = Column(Integer, default=0, nullable=True, comment="排序权重")

    # 关联关系（逻辑关联，无物理外键）
    # 一个文件类型可以有多个加载器
    loaders = relationship(
        "DocumentLoader",
        back_populates="file_type",
        primaryjoin="FileType.type_code == DocumentLoader.file_type_code",
        foreign_keys="[DocumentLoader.file_type_code]",
        viewonly=True,  # 只读关系，因为无物理外键
    )

    # 表级索引（已在列定义中设置 unique=True，会自动创建唯一索引）
    __table_args__ = (Index("uk_type_code", "type_code", unique=True),)

    def __repr__(self):
        return f"<FileType(id={self.id}, type_code='{self.type_code}', display_name='{self.display_name}')>"

"""
文档加载器模型
对应数据库表: document_loaders
"""

from sqlalchemy import Column, String, Boolean, JSON, BigInteger, Index
from sqlalchemy.orm import relationship
from app.db.base import BaseModel


class DocumentLoader(BaseModel):
    """
    文档加载器模型

    对应表: document_loaders
    """

    __tablename__ = "document_loaders"

    # 物理主键（继承自 BaseModel）
    # id: BIGINT UNSIGNED

    # 业务唯一标识
    loader_code = Column(
        String(100),
        nullable=False,
        unique=True,
        index=True,
        comment="加载器业务代码，如 text_loader",
    )

    # 逻辑关联字段（无物理外键）
    file_type_code = Column(
        String(50),
        nullable=False,
        index=True,
        comment="所属文件类型(关联 file_types.type_code)",
    )

    # 显示名称
    display_name = Column(String(100), nullable=False, comment="显示名称")

    # 功能描述
    description = Column(String(255), nullable=True, comment="功能描述")

    # Python类路径
    class_path = Column(String(255), nullable=False, comment="Python类路径")

    # 是否启用
    is_enable = Column(Boolean, default=True, nullable=False, comment="是否启用")

    # 统一参数定义（JSON格式）
    # 包含 name, label, type, widget, default, options, children 等
    parameters = Column(JSON, nullable=True, comment="统一参数定义列表 (JSON数组)")

    # 支持的切分器ID列表（JSON格式）
    supported_splitters = Column(
        JSON, nullable=True, comment="支持的切分器ID列表 (JSON数组)"
    )

    # 关联关系（逻辑关联，无物理外键）
    file_type = relationship(
        "FileType",
        back_populates="loaders",
        primaryjoin="DocumentLoader.file_type_code == FileType.type_code",
        foreign_keys="[DocumentLoader.file_type_code]",
        viewonly=True,  # 只读关系，因为无物理外键
    )

    # 表级索引
    __table_args__ = (
        Index("uk_loader_code", "loader_code", unique=True),
        Index("idx_file_type", "file_type_code"),
    )

    def __repr__(self):
        return f"<DocumentLoader(id={self.id}, loader_code='{self.loader_code}', file_type_code='{self.file_type_code}')>"

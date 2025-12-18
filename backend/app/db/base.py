"""
数据库模型基类
提供通用的模型字段和方法
"""

from datetime import datetime
from sqlalchemy import Column, BigInteger, TIMESTAMP
from sqlalchemy.ext.declarative import declared_attr
from sqlalchemy.sql import func
from app.config import Base


class BaseModel(Base):
    """
    基础模型类
    所有模型都应该继承此类
    """

    __abstract__ = True

    # 主键ID (BIGINT UNSIGNED)
    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)

    # 创建时间 (TIMESTAMP)
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=False,
        comment="创建时间",
    )

    # 更新时间 (TIMESTAMP)
    updated_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
        nullable=False,
        comment="更新时间",
    )

    @declared_attr
    def __tablename__(cls):
        """
        自动生成表名
        将类名转换为下划线命名（如：UserModel -> user_model）
        """
        import re

        # 将驼峰命名转换为下划线命名
        name = re.sub(r"(?<!^)(?=[A-Z])", "_", cls.__name__).lower()
        # 移除 _model 后缀（如果存在）
        if name.endswith("_model"):
            name = name[:-6]
        return name

    def to_dict(self):
        """
        将模型转换为字典
        """
        result = {}
        for column in self.__table__.columns:
            value = getattr(self, column.name)
            if isinstance(value, datetime):
                value = value.isoformat()
            result[column.name] = value
        return result

    def __repr__(self):
        return f"<{self.__class__.__name__}(id={self.id})>"

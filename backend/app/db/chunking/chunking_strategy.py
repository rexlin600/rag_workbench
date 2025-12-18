"""
文档分块策略模型
对应数据库表: chunking_strategies
"""

from sqlalchemy import Column, String, Boolean, Text, JSON, BigInteger, Index
from app.db.base import BaseModel


class ChunkingStrategy(BaseModel):
    """
    文档分块策略模型

    对应表: chunking_strategies
    """

    __tablename__ = "chunking_strategies"

    # 物理主键（继承自 BaseModel）
    # id: BIGINT UNSIGNED

    # 业务唯一标识
    strategy_code = Column(
        String(50),
        nullable=False,
        unique=True,
        index=True,
        comment="策略业务代码，如 smart, simple",
    )

    # 分类
    category = Column(
        String(50), nullable=True, comment="分类：basic, precise_control, experimental"
    )

    # 显示名称
    display_name = Column(String(100), nullable=False, comment="显示名称")

    # Emoji图标
    icon = Column(String(10), nullable=True, comment="Emoji图标")

    # 描述
    description = Column(Text, nullable=True, comment="策略描述")

    # JSON 配置字段
    use_cases = Column(JSON, nullable=True, comment="适用场景说明 (JSON数组)")

    # 统一参数定义（JSON格式）
    # 包含 name, label, type, widget, default, options, children 等
    parameters = Column(JSON, nullable=True, comment="统一参数定义列表 (JSON数组)")

    # 是否启用
    is_enable = Column(Boolean, default=True, nullable=False, comment="是否启用")

    # 表级索引
    __table_args__ = (Index("uk_strategy_code", "strategy_code", unique=True),)

    def __repr__(self):
        return f"<ChunkingStrategy(id={self.id}, strategy_code='{self.strategy_code}', display_name='{self.display_name}')>"

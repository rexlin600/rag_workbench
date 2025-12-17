"""
文档分块策略配置服务
提供策略列表查询和启用/禁用功能
"""

from typing import Dict, Any, List
from sqlalchemy.orm import Session
from app.models.chunking import ChunkingStrategy
from app.utils.logger import setup_logger

logger = setup_logger(__name__)


class ChunkConfigService:
    """
    文档分块策略配置服务类
    提供策略列表查询和启用/禁用功能
    """

    def __init__(self, db: Session):
        """
        初始化服务

        Args:
            db: SQLAlchemy 数据库会话
        """
        self.db = db

    def get_strategies_by_category(
        self, include_disabled: bool = False
    ) -> Dict[str, Any]:
        """
        获取按分类分组的策略列表

        返回格式与前端页面期望的格式一致：
        {
            "chunking_strategies": [
                {
                    "id": "strategy_code",
                    "name": "strategy_code",  # 兼容性字段
                    "display_name": "...",
                    "description": "...",
                    "category": "basic|precise_control|experimental",
                    "use_cases": [...],
                    "parameters": [...],  # 从 parameters_def 转换
                    "enable": true/false
                }
            ]
        }

        Args:
            include_disabled: 是否包含禁用的配置

        Returns:
            Dict[str, Any]: 策略配置
        """
        try:
            query = self.db.query(ChunkingStrategy)

            if not include_disabled:
                query = query.filter(ChunkingStrategy.is_enable == True)

            strategies = query.order_by(ChunkingStrategy.id).all()

            # 转换为前端期望的格式
            formatted_strategies = []
            for strategy in strategies:
                formatted_strategy = {
                    "id": strategy.strategy_code,
                    "name": strategy.strategy_code,  # 兼容性字段
                    "display_name": strategy.display_name,
                    "description": strategy.description,
                    "category": strategy.category or "general",
                    "use_cases": strategy.use_cases or [],
                    "parameters": strategy.parameters_def
                    or [],  # parameters_def 对应前端的 parameters
                    "enable": strategy.is_enable,
                }
                formatted_strategies.append(formatted_strategy)

            result = {
                "chunking_strategies": formatted_strategies,
            }

            return result
        except Exception as e:
            logger.error(f"获取策略列表失败: {str(e)}")
            raise

    def toggle_strategy_enable(
        self, strategy_code: str, enable: bool
    ) -> Dict[str, Any]:
        """
        启用/禁用文档分块策略

        Args:
            strategy_code: 策略代码
            enable: 是否启用

        Returns:
            Dict[str, Any]: 更新后的策略信息

        Raises:
            ValueError: 如果策略不存在
        """
        try:
            strategy = (
                self.db.query(ChunkingStrategy)
                .filter(ChunkingStrategy.strategy_code == strategy_code)
                .first()
            )
            if not strategy:
                raise ValueError(f"文档分块策略不存在: {strategy_code}")

            strategy.is_enable = enable
            self.db.commit()
            self.db.refresh(strategy)
            logger.info(
                f"{'启用' if enable else '禁用'}文档分块策略成功: strategy_code={strategy_code}"
            )

            # 转换为字典格式
            return {
                "id": strategy.id,
                "strategy_code": strategy.strategy_code,
                "category": strategy.category,
                "display_name": strategy.display_name,
                "icon": strategy.icon,
                "description": strategy.description,
                "use_cases": strategy.use_cases,
                "parameters_def": strategy.parameters_def,
                "parameters": strategy.parameters_def,  # 兼容性字段
                "is_enable": strategy.is_enable,
                "enable": strategy.is_enable,  # 兼容性字段
            }
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"启用/禁用文档分块策略失败: strategy_code={strategy_code}, error={str(e)}"
            )
            raise

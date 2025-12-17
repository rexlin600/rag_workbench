"""
文档分块策略配置服务
提供策略的 CRUD 和启用/禁用功能
"""

from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.models.chunking import ChunkingStrategy
from app.utils.logger import setup_logger

logger = setup_logger(__name__)


class ChunkConfigService:
    """
    文档分块策略配置服务类
    提供策略的 CRUD 和启用/禁用功能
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

    def get_all_chunking_strategies(
        self,
        category: Optional[str] = None,
        include_disabled: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        获取所有文档分块策略

        Args:
            category: 可选，按分类过滤
            include_disabled: 是否包含禁用的配置

        Returns:
            List[Dict[str, Any]]: 文档分块策略列表
        """
        try:
            query = self.db.query(ChunkingStrategy)

            if category:
                query = query.filter(ChunkingStrategy.category == category)

            if not include_disabled:
                query = query.filter(ChunkingStrategy.is_enable == True)

            strategies = query.order_by(ChunkingStrategy.id).all()
            return [
                self._chunking_strategy_to_dict(strategy) for strategy in strategies
            ]
        except Exception as e:
            logger.error(f"获取文档分块策略列表失败: {str(e)}")
            raise

    def get_chunking_strategy(self, strategy_code: str) -> Optional[Dict[str, Any]]:
        """
        获取指定文档分块策略

        Args:
            strategy_code: 策略代码

        Returns:
            Optional[Dict[str, Any]]: 文档分块策略信息，不存在返回 None
        """
        try:
            strategy = (
                self.db.query(ChunkingStrategy)
                .filter(ChunkingStrategy.strategy_code == strategy_code)
                .first()
            )
            if strategy:
                return self._chunking_strategy_to_dict(strategy)
            return None
        except Exception as e:
            logger.error(
                f"获取文档分块策略失败: strategy_code={strategy_code}, error={str(e)}"
            )
            raise

    def get_chunking_strategies_by_codes(
        self, strategy_codes: List[str], include_disabled: bool = False
    ) -> List[Dict[str, Any]]:
        """
        根据策略代码列表批量获取文档分块策略

        Args:
            strategy_codes: 策略代码列表
            include_disabled: 是否包含禁用的策略

        Returns:
            List[Dict[str, Any]]: 文档分块策略列表
        """
        try:
            if not strategy_codes:
                return []

            query = self.db.query(ChunkingStrategy).filter(
                ChunkingStrategy.strategy_code.in_(strategy_codes)
            )

            if not include_disabled:
                query = query.filter(ChunkingStrategy.is_enable == True)

            strategies = query.order_by(ChunkingStrategy.id).all()
            return [
                self._chunking_strategy_to_dict(strategy) for strategy in strategies
            ]
        except Exception as e:
            logger.error(
                f"批量获取文档分块策略失败: strategy_codes={strategy_codes}, error={str(e)}"
            )
            raise

    def create_chunking_strategy(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        创建文档分块策略

        Args:
            data: 文档分块策略数据
                - strategy_code: 策略代码（必需）
                - display_name: 显示名称（必需）
                - category: 分类（可选）
                - icon: Emoji图标（可选）
                - description: 策略描述（可选）
                - use_cases: 适用场景说明（可选）
                - parameters_def: 策略参数的UI定义与默认值（可选）
                - is_enable: 是否启用（可选，默认True）

        Returns:
            Dict[str, Any]: 创建的文档分块策略信息

        Raises:
            ValueError: 如果策略代码已存在
        """
        try:
            # 检查是否已存在
            existing = (
                self.db.query(ChunkingStrategy)
                .filter(ChunkingStrategy.strategy_code == data["strategy_code"])
                .first()
            )
            if existing:
                raise ValueError(f"策略代码已存在: {data['strategy_code']}")

            strategy = ChunkingStrategy(
                strategy_code=data["strategy_code"],
                category=data.get("category"),
                display_name=data["display_name"],
                icon=data.get("icon"),
                description=data.get("description"),
                use_cases=data.get("use_cases"),
                parameters_def=data.get("parameters_def"),
                is_enable=data.get("is_enable", True),
            )
            self.db.add(strategy)
            self.db.commit()
            self.db.refresh(strategy)
            logger.info(f"创建文档分块策略成功: strategy_code={data['strategy_code']}")
            return self._chunking_strategy_to_dict(strategy)
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"创建文档分块策略失败: strategy_code={data.get('strategy_code')}, error={str(e)}"
            )
            raise

    def update_chunking_strategy(
        self, strategy_code: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        更新文档分块策略

        Args:
            strategy_code: 策略代码
            data: 要更新的数据

        Returns:
            Dict[str, Any]: 更新后的文档分块策略信息

        Raises:
            ValueError: 如果文档分块策略不存在
        """
        try:
            strategy = (
                self.db.query(ChunkingStrategy)
                .filter(ChunkingStrategy.strategy_code == strategy_code)
                .first()
            )
            if not strategy:
                raise ValueError(f"文档分块策略不存在: {strategy_code}")

            # 更新字段
            if "category" in data:
                strategy.category = data["category"]
            if "display_name" in data:
                strategy.display_name = data["display_name"]
            if "icon" in data:
                strategy.icon = data["icon"]
            if "description" in data:
                strategy.description = data["description"]
            if "use_cases" in data:
                strategy.use_cases = data["use_cases"]
            if "parameters_def" in data:
                strategy.parameters_def = data["parameters_def"]
            if "is_enable" in data:
                strategy.is_enable = data["is_enable"]

            self.db.commit()
            self.db.refresh(strategy)
            logger.info(f"更新文档分块策略成功: strategy_code={strategy_code}")
            return self._chunking_strategy_to_dict(strategy)
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"更新文档分块策略失败: strategy_code={strategy_code}, error={str(e)}"
            )
            raise

    def delete_chunking_strategy(self, strategy_code: str) -> None:
        """
        删除文档分块策略

        Args:
            strategy_code: 策略代码

        Raises:
            ValueError: 如果文档分块策略不存在
        """
        try:
            strategy = (
                self.db.query(ChunkingStrategy)
                .filter(ChunkingStrategy.strategy_code == strategy_code)
                .first()
            )
            if not strategy:
                raise ValueError(f"文档分块策略不存在: {strategy_code}")

            self.db.delete(strategy)
            self.db.commit()
            logger.info(f"删除文档分块策略成功: strategy_code={strategy_code}")
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"删除文档分块策略失败: strategy_code={strategy_code}, error={str(e)}"
            )
            raise

    # ============================================================================
    # 辅助方法：模型转字典
    # ============================================================================

    def _chunking_strategy_to_dict(self, strategy: ChunkingStrategy) -> Dict[str, Any]:
        """将 ChunkingStrategy 模型转换为字典"""
        return {
            "id": strategy.id,
            "strategy_code": strategy.strategy_code,
            "category": strategy.category,
            "display_name": strategy.display_name,
            "icon": strategy.icon,
            "description": strategy.description,
            "use_cases": strategy.use_cases,
            "parameters_def": strategy.parameters_def,
            "is_enable": strategy.is_enable,
            "created_at": (
                strategy.created_at.isoformat() if strategy.created_at else None
            ),
            "updated_at": (
                strategy.updated_at.isoformat() if strategy.updated_at else None
            ),
        }

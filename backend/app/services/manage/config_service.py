"""
配置管理服务：从数据库读取和管理配置
"""

from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.models.loading import FileType, DocumentLoader
from app.models.chunking import ChunkingStrategy
from app.utils.logger import setup_logger

logger = setup_logger(__name__)


class ConfigService:
    """
    配置管理服务类
    提供从数据库读取和管理配置的功能（文件类型、文档加载器、分块策略）
    """

    def __init__(self, db: Session):
        """
        初始化配置管理服务

        Args:
            db: SQLAlchemy 数据库会话
        """
        self.db = db

    # ============================================================================
    # 文件类型管理
    # ============================================================================

    def get_all_file_types(
        self, include_disabled: bool = False
    ) -> List[Dict[str, Any]]:
        """
        获取所有文件类型

        Args:
            include_disabled: 是否包含禁用的配置

        Returns:
            List[Dict[str, Any]]: 文件类型列表
        """
        try:
            file_types = (
                self.db.query(FileType).order_by(FileType.sort_order, FileType.id).all()
            )
            return [self._file_type_to_dict(ft) for ft in file_types]
        except Exception as e:
            logger.error(f"获取文件类型列表失败: {str(e)}")
            raise

    def get_file_type(self, type_code: str) -> Optional[Dict[str, Any]]:
        """
        获取指定文件类型

        Args:
            type_code: 文件类型代码

        Returns:
            Optional[Dict[str, Any]]: 文件类型信息，不存在返回 None
        """
        try:
            file_type = (
                self.db.query(FileType).filter(FileType.type_code == type_code).first()
            )
            if file_type:
                return self._file_type_to_dict(file_type)
            return None
        except Exception as e:
            logger.error(f"获取文件类型失败: type_code={type_code}, error={str(e)}")
            raise

    def create_file_type(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        创建文件类型

        Args:
            data: 文件类型数据
                - type_code: 文件类型代码（必需）
                - display_name: 显示名称（必需）
                - extensions: 扩展名列表（必需）
                - sort_order: 排序权重（可选）

        Returns:
            Dict[str, Any]: 创建的文件类型信息

        Raises:
            ValueError: 如果文件类型代码已存在
        """
        try:
            # 检查是否已存在
            existing = (
                self.db.query(FileType)
                .filter(FileType.type_code == data["type_code"])
                .first()
            )
            if existing:
                raise ValueError(f"文件类型代码已存在: {data['type_code']}")

            file_type = FileType(
                type_code=data["type_code"],
                display_name=data["display_name"],
                extensions=data["extensions"],
                sort_order=data.get("sort_order", 0),
            )
            self.db.add(file_type)
            self.db.commit()
            self.db.refresh(file_type)
            logger.info(f"创建文件类型成功: type_code={data['type_code']}")
            return self._file_type_to_dict(file_type)
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"创建文件类型失败: type_code={data.get('type_code')}, error={str(e)}"
            )
            raise

    def update_file_type(self, type_code: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        更新文件类型

        Args:
            type_code: 文件类型代码
            data: 要更新的数据

        Returns:
            Dict[str, Any]: 更新后的文件类型信息

        Raises:
            ValueError: 如果文件类型不存在
        """
        try:
            file_type = (
                self.db.query(FileType).filter(FileType.type_code == type_code).first()
            )
            if not file_type:
                raise ValueError(f"文件类型不存在: {type_code}")

            # 更新字段
            if "display_name" in data:
                file_type.display_name = data["display_name"]
            if "extensions" in data:
                file_type.extensions = data["extensions"]
            if "sort_order" in data:
                file_type.sort_order = data["sort_order"]

            self.db.commit()
            self.db.refresh(file_type)
            logger.info(f"更新文件类型成功: type_code={type_code}")
            return self._file_type_to_dict(file_type)
        except Exception as e:
            self.db.rollback()
            logger.error(f"更新文件类型失败: type_code={type_code}, error={str(e)}")
            raise

    def delete_file_type(self, type_code: str) -> None:
        """
        删除文件类型

        Args:
            type_code: 文件类型代码

        Raises:
            ValueError: 如果文件类型不存在或有关联的加载器
        """
        try:
            file_type = (
                self.db.query(FileType).filter(FileType.type_code == type_code).first()
            )
            if not file_type:
                raise ValueError(f"文件类型不存在: {type_code}")

            # 检查是否有关联的加载器
            loaders_count = (
                self.db.query(DocumentLoader)
                .filter(DocumentLoader.file_type_code == type_code)
                .count()
            )
            if loaders_count > 0:
                raise ValueError(
                    f"无法删除文件类型 {type_code}，存在 {loaders_count} 个关联的加载器"
                )

            self.db.delete(file_type)
            self.db.commit()
            logger.info(f"删除文件类型成功: type_code={type_code}")
        except Exception as e:
            self.db.rollback()
            logger.error(f"删除文件类型失败: type_code={type_code}, error={str(e)}")
            raise

    # ============================================================================
    # 文档加载器管理
    # ============================================================================

    def get_all_document_loaders(
        self,
        file_type_code: Optional[str] = None,
        include_disabled: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        获取所有文档加载器

        Args:
            file_type_code: 可选，按文件类型过滤
            include_disabled: 是否包含禁用的配置

        Returns:
            List[Dict[str, Any]]: 文档加载器列表
        """
        try:
            query = self.db.query(DocumentLoader)

            if file_type_code:
                query = query.filter(DocumentLoader.file_type_code == file_type_code)

            if not include_disabled:
                query = query.filter(DocumentLoader.is_enable == True)

            loaders = query.order_by(DocumentLoader.id).all()
            return [self._document_loader_to_dict(loader) for loader in loaders]
        except Exception as e:
            logger.error(f"获取文档加载器列表失败: {str(e)}")
            raise

    def get_document_loader(self, loader_code: str) -> Optional[Dict[str, Any]]:
        """
        获取指定文档加载器

        Args:
            loader_code: 加载器代码

        Returns:
            Optional[Dict[str, Any]]: 文档加载器信息，不存在返回 None
        """
        try:
            loader = (
                self.db.query(DocumentLoader)
                .filter(DocumentLoader.loader_code == loader_code)
                .first()
            )
            if loader:
                return self._document_loader_to_dict(loader)
            return None
        except Exception as e:
            logger.error(
                f"获取文档加载器失败: loader_code={loader_code}, error={str(e)}"
            )
            raise

    def create_document_loader(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        创建文档加载器

        Args:
            data: 文档加载器数据
                - loader_code: 加载器代码（必需）
                - file_type_code: 文件类型代码（必需）
                - display_name: 显示名称（必需）
                - class_path: Python类路径（必需）
                - description: 功能描述（可选）
                - is_enable: 是否启用（可选，默认True）
                - default_params: 默认参数配置（可选）
                - supported_chunk_strategy: 支持的切分器策略列表（可选）

        Returns:
            Dict[str, Any]: 创建的文档加载器信息

        Raises:
            ValueError: 如果加载器代码已存在或文件类型不存在
        """
        try:
            # 检查是否已存在
            existing = (
                self.db.query(DocumentLoader)
                .filter(DocumentLoader.loader_code == data["loader_code"])
                .first()
            )
            if existing:
                raise ValueError(f"加载器代码已存在: {data['loader_code']}")

            # 检查文件类型是否存在
            file_type = (
                self.db.query(FileType)
                .filter(FileType.type_code == data["file_type_code"])
                .first()
            )
            if not file_type:
                raise ValueError(f"文件类型不存在: {data['file_type_code']}")

            loader = DocumentLoader(
                loader_code=data["loader_code"],
                file_type_code=data["file_type_code"],
                display_name=data["display_name"],
                description=data.get("description"),
                class_path=data["class_path"],
                is_enable=data.get("is_enable", True),
                default_params=data.get("default_params"),
                supported_chunk_strategy=data.get("supported_chunk_strategy"),
            )
            self.db.add(loader)
            self.db.commit()
            self.db.refresh(loader)
            logger.info(f"创建文档加载器成功: loader_code={data['loader_code']}")
            return self._document_loader_to_dict(loader)
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"创建文档加载器失败: loader_code={data.get('loader_code')}, error={str(e)}"
            )
            raise

    def update_document_loader(
        self, loader_code: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        更新文档加载器

        Args:
            loader_code: 加载器代码
            data: 要更新的数据

        Returns:
            Dict[str, Any]: 更新后的文档加载器信息

        Raises:
            ValueError: 如果文档加载器不存在
        """
        try:
            loader = (
                self.db.query(DocumentLoader)
                .filter(DocumentLoader.loader_code == loader_code)
                .first()
            )
            if not loader:
                raise ValueError(f"文档加载器不存在: {loader_code}")

            # 如果更新 file_type_code，需要验证文件类型是否存在
            if "file_type_code" in data:
                file_type = (
                    self.db.query(FileType)
                    .filter(FileType.type_code == data["file_type_code"])
                    .first()
                )
                if not file_type:
                    raise ValueError(f"文件类型不存在: {data['file_type_code']}")

            # 更新字段
            if "file_type_code" in data:
                loader.file_type_code = data["file_type_code"]
            if "display_name" in data:
                loader.display_name = data["display_name"]
            if "description" in data:
                loader.description = data["description"]
            if "class_path" in data:
                loader.class_path = data["class_path"]
            if "is_enable" in data:
                loader.is_enable = data["is_enable"]
            if "default_params" in data:
                loader.default_params = data["default_params"]
            if "supported_chunk_strategy" in data:
                loader.supported_chunk_strategy = data["supported_chunk_strategy"]

            self.db.commit()
            self.db.refresh(loader)
            logger.info(f"更新文档加载器成功: loader_code={loader_code}")
            return self._document_loader_to_dict(loader)
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"更新文档加载器失败: loader_code={loader_code}, error={str(e)}"
            )
            raise

    def delete_document_loader(self, loader_code: str) -> None:
        """
        删除文档加载器

        Args:
            loader_code: 加载器代码

        Raises:
            ValueError: 如果文档加载器不存在
        """
        try:
            loader = (
                self.db.query(DocumentLoader)
                .filter(DocumentLoader.loader_code == loader_code)
                .first()
            )
            if not loader:
                raise ValueError(f"文档加载器不存在: {loader_code}")

            self.db.delete(loader)
            self.db.commit()
            logger.info(f"删除文档加载器成功: loader_code={loader_code}")
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"删除文档加载器失败: loader_code={loader_code}, error={str(e)}"
            )
            raise

    def toggle_document_loader_enable(
        self, loader_code: str, enable: bool
    ) -> Dict[str, Any]:
        """
        启用/禁用文档加载器

        Args:
            loader_code: 加载器代码
            enable: 是否启用

        Returns:
            Dict[str, Any]: 更新后的文档加载器信息

        Raises:
            ValueError: 如果文档加载器不存在
        """
        try:
            loader = (
                self.db.query(DocumentLoader)
                .filter(DocumentLoader.loader_code == loader_code)
                .first()
            )
            if not loader:
                raise ValueError(f"文档加载器不存在: {loader_code}")

            loader.is_enable = enable
            self.db.commit()
            self.db.refresh(loader)
            logger.info(
                f"{'启用' if enable else '禁用'}文档加载器成功: loader_code={loader_code}"
            )
            return self._document_loader_to_dict(loader)
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"启用/禁用文档加载器失败: loader_code={loader_code}, error={str(e)}"
            )
            raise

    # ============================================================================
    # 文档分块策略管理
    # ============================================================================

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

    def toggle_chunking_strategy_enable(
        self, strategy_code: str, enable: bool
    ) -> Dict[str, Any]:
        """
        启用/禁用文档分块策略

        Args:
            strategy_code: 策略代码
            enable: 是否启用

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

            strategy.is_enable = enable
            self.db.commit()
            self.db.refresh(strategy)
            logger.info(
                f"{'启用' if enable else '禁用'}文档分块策略成功: strategy_code={strategy_code}"
            )
            return self._chunking_strategy_to_dict(strategy)
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"启用/禁用文档分块策略失败: strategy_code={strategy_code}, error={str(e)}"
            )
            raise

    # ============================================================================
    # 综合查询方法
    # ============================================================================

    def get_all_configs(
        self, include_disabled: bool = True
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        获取所有配置（文件类型、加载器、策略）

        Args:
            include_disabled: 是否包含禁用的配置

        Returns:
            Dict[str, List[Dict[str, Any]]]: 包含所有配置的字典
                {
                    "file_types": [...],
                    "document_loaders": [...],
                    "chunking_strategies": [...]
                }
        """
        try:
            return {
                "file_types": self.get_all_file_types(include_disabled),
                "document_loaders": self.get_all_document_loaders(include_disabled),
                "chunking_strategies": self.get_all_chunking_strategies(
                    include_disabled
                ),
            }
        except Exception as e:
            logger.error(f"获取所有配置失败: {str(e)}")
            raise

    def get_loading_config_from_db(
        self, include_disabled: bool = False
    ) -> Dict[str, Any]:
        """
        从数据库获取文档加载配置，转换为前端期望的格式

        返回格式与 ConfigService.get_loading_config() 兼容：
        {
            "loaders": [...],  # 扁平化的加载器列表
            "document_loaders": [...],  # 按文件类型分组的加载器
            "text_splitters": [...]  # 切分器模板（需要从 YAML 读取，因为切分器还未迁移到数据库）
        }

        Args:
            include_disabled: 是否包含禁用的配置

        Returns:
            Dict[str, Any]: 文档加载配置
        """
        try:
            # 获取所有文件类型
            file_types = self.get_all_file_types(include_disabled)

            # 获取所有加载器
            all_loaders = self.get_all_document_loaders(include_disabled)

            # 按文件类型分组构建 document_loaders
            document_loaders = []
            for file_type in file_types:
                type_code = file_type["type_code"]

                # 获取该文件类型的所有加载器
                type_loaders = [
                    loader
                    for loader in all_loaders
                    if loader["file_type_code"] == type_code
                ]

                # 转换加载器格式为前端期望的格式
                formatted_loaders = []
                for loader in type_loaders:
                    # 将 supported_chunk_strategy 转换为 splitters 格式
                    splitters = []
                    if loader.get("supported_chunk_strategy"):
                        for strategy_code in loader["supported_chunk_strategy"]:
                            splitters.append({"id": strategy_code})

                    formatted_loader = {
                        "id": loader["loader_code"],
                        "display_name": loader["display_name"],
                        "description": loader["description"],
                        "class_path": loader["class_path"],
                        "enable": loader["is_enable"],
                        "params": loader.get("default_params") or {},
                        "param_comments": {},  # 数据库模型中没有注释字段，暂时为空
                        "splitters": splitters,
                    }
                    formatted_loaders.append(formatted_loader)

                # 构建文件类型配置
                file_type_config = {
                    "file_type": type_code,
                    "display_name": file_type["display_name"],
                    "extensions": file_type["extensions"],
                    "loaders": formatted_loaders,
                }
                document_loaders.append(file_type_config)

            # 扁平化加载器列表（用于兼容性）
            flat_loaders = []
            for loader in all_loaders:
                # 获取对应的文件类型信息
                file_type = next(
                    (
                        ft
                        for ft in file_types
                        if ft["type_code"] == loader["file_type_code"]
                    ),
                    None,
                )

                # 转换 supported_chunk_strategy 为 splitters
                splitters = []
                if loader.get("supported_chunk_strategy"):
                    for strategy_code in loader["supported_chunk_strategy"]:
                        splitters.append({"id": strategy_code})

                flat_loader = {
                    "id": loader["loader_code"],
                    "name": loader["loader_code"],
                    "display_name": loader["display_name"],
                    "description": loader["description"],
                    "class_path": loader["class_path"],
                    "enable": loader["is_enable"],
                    "file_type": loader["file_type_code"],
                    "file_type_display_name": (
                        file_type["display_name"]
                        if file_type
                        else loader["file_type_code"]
                    ),
                    "extensions": file_type["extensions"] if file_type else [],
                    "params": loader.get("default_params") or {},
                    "param_comments": {},  # 需要从 YAML 或单独存储中读取
                }
                flat_loaders.append(flat_loader)

            # 注意：text_splitters 暂时还需要从 YAML 读取
            # 因为切分器模板还未迁移到数据库
            # 这里返回空列表，由调用方从 YAML 补充
            result = {
                "loaders": flat_loaders,
                "document_loaders": document_loaders,
                "text_splitters": [],  # 需要从 YAML 补充
                "splitters": [],  # 兼容性别名
                "chunking_strategies": [],  # 兼容性别名
            }

            return result
        except Exception as e:
            logger.error(f"从数据库获取文档加载配置失败: {str(e)}")
            raise

    # ============================================================================
    # 辅助方法：模型转字典
    # ============================================================================

    def _file_type_to_dict(self, file_type: FileType) -> Dict[str, Any]:
        """将 FileType 模型转换为字典"""
        return {
            "id": file_type.id,
            "type_code": file_type.type_code,
            "display_name": file_type.display_name,
            "extensions": file_type.extensions,
            "sort_order": file_type.sort_order,
            "created_at": (
                file_type.created_at.isoformat() if file_type.created_at else None
            ),
            "updated_at": (
                file_type.updated_at.isoformat() if file_type.updated_at else None
            ),
        }

    def _document_loader_to_dict(self, loader: DocumentLoader) -> Dict[str, Any]:
        """将 DocumentLoader 模型转换为字典"""
        return {
            "id": loader.id,
            "loader_code": loader.loader_code,
            "file_type_code": loader.file_type_code,
            "display_name": loader.display_name,
            "description": loader.description,
            "class_path": loader.class_path,
            "is_enable": loader.is_enable,
            "default_params": loader.default_params,
            "supported_chunk_strategy": loader.supported_chunk_strategy,
            "created_at": loader.created_at.isoformat() if loader.created_at else None,
            "updated_at": loader.updated_at.isoformat() if loader.updated_at else None,
        }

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

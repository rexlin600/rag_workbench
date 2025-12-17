"""
文档加载配置服务
提供加载器列表查询和启用/禁用功能
"""

from typing import Dict, Any, List
from sqlalchemy.orm import Session
from app.models.loading import FileType, DocumentLoader
from app.utils.logger import setup_logger

logger = setup_logger(__name__)


class LoadConfigService:
    """
    文档加载配置服务类
    提供加载器列表查询和启用/禁用功能
    """

    def __init__(self, db: Session):
        """
        初始化服务

        Args:
            db: SQLAlchemy 数据库会话
        """
        self.db = db

    def get_loaders_by_file_type(
        self, include_disabled: bool = False
    ) -> Dict[str, Any]:
        """
        获取按文件类型分组的加载器列表

        返回格式与前端页面期望的格式一致：
        {
            "loaders": [...],  # 扁平化的加载器列表
            "document_loaders": [...],  # 按文件类型分组的加载器
            "text_splitters": []  # 切分器模板（需要从 YAML 读取）
        }

        Args:
            include_disabled: 是否包含禁用的配置

        Returns:
            Dict[str, Any]: 加载器配置
        """
        try:
            # 获取所有文件类型
            file_types = (
                self.db.query(FileType).order_by(FileType.sort_order, FileType.id).all()
            )

            # 获取所有加载器
            query = self.db.query(DocumentLoader)
            if not include_disabled:
                query = query.filter(DocumentLoader.is_enable == True)
            all_loaders = query.order_by(DocumentLoader.id).all()

            # 按文件类型分组构建 document_loaders
            document_loaders = []
            for file_type in file_types:
                type_code = file_type.type_code

                # 获取该文件类型的所有加载器
                type_loaders = [
                    loader
                    for loader in all_loaders
                    if loader.file_type_code == type_code
                ]

                # 转换加载器格式为前端期望的格式
                formatted_loaders = []
                for loader in type_loaders:
                    # 将 supported_chunk_strategy 转换为 splitters 格式
                    splitters = []
                    if loader.supported_chunk_strategy:
                        for strategy_code in loader.supported_chunk_strategy:
                            splitters.append({"id": strategy_code})

                    formatted_loader = {
                        "id": loader.loader_code,
                        "name": loader.loader_code,  # 兼容性字段
                        "display_name": loader.display_name,
                        "description": loader.description,
                        "class_path": loader.class_path,
                        "enable": loader.is_enable,
                        "params": loader.default_params or {},
                        "param_comments": {},  # 数据库模型中没有注释字段，暂时为空
                        "splitters": splitters,
                    }
                    formatted_loaders.append(formatted_loader)

                # 构建文件类型配置
                file_type_config = {
                    "file_type": type_code,
                    "display_name": file_type.display_name,
                    "extensions": file_type.extensions,
                    "loaders": formatted_loaders,
                }
                document_loaders.append(file_type_config)

            # 扁平化加载器列表（用于兼容性）
            flat_loaders = []
            for loader in all_loaders:
                # 获取对应的文件类型信息
                file_type = next(
                    (ft for ft in file_types if ft.type_code == loader.file_type_code),
                    None,
                )

                # 转换 supported_chunk_strategy 为 splitters
                splitters = []
                if loader.supported_chunk_strategy:
                    for strategy_code in loader.supported_chunk_strategy:
                        splitters.append({"id": strategy_code})

                flat_loader = {
                    "id": loader.loader_code,
                    "name": loader.loader_code,
                    "display_name": loader.display_name,
                    "description": loader.description,
                    "class_path": loader.class_path,
                    "enable": loader.is_enable,
                    "file_type": loader.file_type_code,
                    "file_type_display_name": (
                        file_type.display_name if file_type else loader.file_type_code
                    ),
                    "extensions": file_type.extensions if file_type else [],
                    "params": loader.default_params or {},
                    "param_comments": {},  # 需要从 YAML 或单独存储中读取
                }
                flat_loaders.append(flat_loader)

            result = {
                "loaders": flat_loaders,
                "document_loaders": document_loaders,
                "text_splitters": [],  # 需要从 YAML 补充
                "splitters": [],  # 兼容性别名
                "chunking_strategies": [],  # 兼容性别名
            }

            return result
        except Exception as e:
            logger.error(f"获取加载器列表失败: {str(e)}")
            raise

    def toggle_loader_enable(self, loader_code: str, enable: bool) -> Dict[str, Any]:
        """
        启用/禁用文档加载器

        Args:
            loader_code: 加载器代码
            enable: 是否启用

        Returns:
            Dict[str, Any]: 更新后的加载器信息

        Raises:
            ValueError: 如果加载器不存在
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

            # 转换为字典格式
            return {
                "id": loader.id,
                "loader_code": loader.loader_code,
                "file_type_code": loader.file_type_code,
                "display_name": loader.display_name,
                "description": loader.description,
                "class_path": loader.class_path,
                "is_enable": loader.is_enable,
                "enable": loader.is_enable,  # 兼容性字段
                "default_params": loader.default_params,
                "supported_chunk_strategy": loader.supported_chunk_strategy,
            }
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"启用/禁用文档加载器失败: loader_code={loader_code}, error={str(e)}"
            )
            raise

    def update_loader_params(
        self, loader_code: str, params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        更新加载器参数

        Args:
            loader_code: 加载器代码
            params: 要更新的参数

        Returns:
            Dict[str, Any]: 更新后的加载器信息

        Raises:
            ValueError: 如果加载器不存在
        """
        try:
            loader = (
                self.db.query(DocumentLoader)
                .filter(DocumentLoader.loader_code == loader_code)
                .first()
            )
            if not loader:
                raise ValueError(f"文档加载器不存在: {loader_code}")

            loader.default_params = params
            self.db.commit()
            self.db.refresh(loader)
            logger.info(f"更新加载器参数成功: loader_code={loader_code}")

            # 转换为字典格式
            return {
                "id": loader.id,
                "loader_code": loader.loader_code,
                "file_type_code": loader.file_type_code,
                "display_name": loader.display_name,
                "description": loader.description,
                "class_path": loader.class_path,
                "is_enable": loader.is_enable,
                "enable": loader.is_enable,  # 兼容性字段
                "default_params": loader.default_params,
                "supported_chunk_strategy": loader.supported_chunk_strategy,
            }
        except Exception as e:
            self.db.rollback()
            logger.error(
                f"更新加载器参数失败: loader_code={loader_code}, error={str(e)}"
            )
            raise

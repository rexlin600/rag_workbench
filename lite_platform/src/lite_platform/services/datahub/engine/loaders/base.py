"""
加载器基类 - 定义所有加载器必须实现的接口
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List
import logging

from lite_platform.schemas.datahub.pipeline.dto.document_structure_dto import Document
from lite_platform.schemas.datahub.pipeline.dto.loader_config_dto import LoaderConfig


logger = logging.getLogger(__name__)


class BaseLoader(ABC):
    """加载器基类，所有加载器实现必须继承此类"""

    def __init__(self, loader_id: str, loader_config: LoaderConfig):
        """
        初始化加载器

        Args:
            loader_id: 加载器ID
            loader_config: 加载器配置（Pydantic模型）
        """
        self.loader_id = loader_id
        self.loader_config = loader_config
        self.logger = logging.getLogger(self.__class__.__name__)

    @property
    def name(self) -> str:
        """加载器名称"""
        return self.loader_config.name

    @classmethod
    def file_types(cls) -> List[str]:
        """支持的文件类型"""
        raise NotImplementedError("Subclasses must implement file_types")

    @property
    def params(self) -> Dict[str, Any]:
        """加载器参数"""
        return self.loader_config.params

    @property
    def extension_to_file_type_map(self) -> Dict[str, str]:
        """扩展名到文件类型代码的映射"""
        return self.loader_config.extension_to_file_type_map or {}

    def load(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载文档并返回文档列表

        此方法封装了文件校验、类型检查等通用逻辑，子类应实现 _load_impl 方法

        Args:
            file_path: 文件路径
            **kwargs: 额外的加载参数（会合并 self.params）

        Returns:
            List[Document]: 文档列表
        """
        # 1. 文件校验
        path = Path(file_path)
        if not (path.exists() and path.is_file() and path.stat().st_size > 0):
            raise FileNotFoundError(f"文件不存在或无法读取: {file_path}")

        # 2. 文件类型检查
        ext = path.suffix.lstrip(".").lower()
        supported_types = self.file_types()
        if not (f".{ext}" in supported_types or ext in supported_types):
            raise ValueError(f"加载器 {self.loader_id} 不支持文件类型: {ext}")

        # 3. 合并参数
        params = {**self.params, **kwargs}

        # 4. 处理参数中的转义字符
        params = self._unescape_params(params)

        # 5. 调用子类实现
        return self._load_impl(file_path, **params)

    @abstractmethod
    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载文档的具体实现（子类必须实现）

        Args:
            file_path: 文件路径
            **kwargs: 合并后的参数

        Returns:
            List[Document]: 文档列表
        """
        pass

    def _unescape_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        处理参数字典中的字符串转义字符

        Args:
            params: 参数字典

        Returns:
            Dict[str, Any]: 处理后的参数字典
        """
        if not isinstance(params, dict):
            return params

        result = {}
        for key, value in params.items():
            if isinstance(value, str):
                try:
                    unescaped_value = value.encode("latin-1").decode("unicode_escape")
                    result[key] = unescaped_value
                except (UnicodeDecodeError, UnicodeEncodeError):
                    result[key] = value
            elif isinstance(value, dict):
                result[key] = self._unescape_params(value)
            elif isinstance(value, list):
                result[key] = []
                for item in value:
                    if isinstance(item, str):
                        try:
                            unescaped_item = item.encode("latin-1").decode("unicode_escape")
                            result[key].append(unescaped_item)
                        except (UnicodeDecodeError, UnicodeEncodeError):
                            result[key].append(item)
                    elif isinstance(item, dict):
                        result[key].append(self._unescape_params(item))
                    else:
                        result[key].append(item)
            else:
                result[key] = value

        return result

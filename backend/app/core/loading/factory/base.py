"""
加载器基类 - 定义所有加载器必须实现的接口
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any
from pathlib import Path
from app.models.loading.document import Document
from app.models.loading.loader_config import LoaderConfig
from app.utils.splitter_utils import SplitterUtils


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

    @property
    def name(self) -> str:
        """加载器名称"""
        return self.loader_config.name

    @property
    def file_types(self) -> List[str]:
        """支持的文件类型"""
        return self.loader_config.file_types

    @property
    def params(self) -> Dict[str, Any]:
        """加载器参数"""
        return self.loader_config.params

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
        if ext not in self.file_types:
            raise ValueError(f"加载器 {self.loader_id} 不支持文件类型: {ext}")

        # 3. 合并参数
        params = {**self.params, **kwargs}

        # 4. 调用子类实现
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

    def split(
        self,
        documents: List[Document],
        splitter_id: str,
        splitter_params: Dict[str, Any],
        loading_config: Dict[str, Any],
    ) -> List[Document]:
        """
        根据切分策略对文档进行切分（默认实现，使用 SplitterUtils）

        Args:
            documents: 文档列表
            splitter_id: 切分策略ID
            splitter_params: 切分策略参数
            loading_config: 加载配置（包含 text_splitters，用于获取模板参数）

        Returns:
            List[Document]: 切分后的文档列表（chunks）
        """
        # 获取 text_splitters 配置，合并模板参数和传入参数
        text_splitters = loading_config.get("text_splitters", [])
        template_params = {}

        if text_splitters:
            splitter_config = next(
                (s for s in text_splitters if s.get("id") == splitter_id), None
            )
            if splitter_config:
                template_params = splitter_config.get("template_params", {}).copy()

        # 合并模板参数和传入参数（传入参数优先）
        final_params = {**template_params, **splitter_params}

        # 使用 SplitterUtils 进行切分
        return SplitterUtils.split_documents(
            documents,
            splitter_id,
            final_params,
        )

    def supports(self, file_path: str) -> bool:
        """
        检查是否支持该文件类型（基于 file_types 配置）

        Args:
            file_path: 文件路径

        Returns:
            bool: 是否支持
        """
        ext = Path(file_path).suffix.lstrip(".").lower()
        return ext in self.file_types

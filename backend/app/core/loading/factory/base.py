"""
加载器基类 - 定义所有加载器必须实现的接口
"""

import json
from abc import ABC, abstractmethod
from typing import List, Dict, Any
from pathlib import Path
from app.models.loading.document import Document
from app.models.loading.loader_config import LoaderConfig
from app.utils.splitter_utils import SplitterUtils
from app.utils.logger import setup_logger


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
        self.logger = setup_logger(self.__class__.__name__)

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

        # 4. 处理参数中的转义字符（默认去除转义）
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

    def _unescape_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        处理参数字典中的字符串转义字符

        将字符串中的转义序列（如 \\n, \\t, \\" 等）转换为对应的字符
        例如：
        - "\\n" -> 换行符
        - "\\t" -> 制表符
        - '\\"' -> 双引号
        - "\\\\" -> 单个反斜杠

        此方法会递归处理嵌套字典和列表中的字符串。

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
                # 使用 unicode_escape 处理转义序列
                # 这样可以正确处理 \\n, \\t 等转义序列
                try:
                    # 先编码为 bytes，再使用 unicode_escape 解码
                    unescaped_value = value.encode("latin-1").decode("unicode_escape")
                    result[key] = unescaped_value
                except (UnicodeDecodeError, UnicodeEncodeError):
                    # 如果解码失败，保持原值
                    result[key] = value
            elif isinstance(value, dict):
                # 递归处理嵌套字典
                result[key] = self._unescape_params(value)
            elif isinstance(value, list):
                # 处理列表中的元素
                result[key] = []
                for item in value:
                    if isinstance(item, str):
                        # 处理字符串中的转义序列
                        try:
                            unescaped_item = item.encode("latin-1").decode(
                                "unicode_escape"
                            )
                            result[key].append(unescaped_item)
                        except (UnicodeDecodeError, UnicodeEncodeError):
                            result[key].append(item)
                    elif isinstance(item, dict):
                        # 递归处理嵌套字典
                        result[key].append(self._unescape_params(item))
                    else:
                        # 其他类型保持原值
                        result[key].append(item)
            else:
                # 其他类型保持原值
                result[key] = value

        return result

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

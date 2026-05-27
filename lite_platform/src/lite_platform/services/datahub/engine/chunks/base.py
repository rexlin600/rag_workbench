"""
切块策略基类 - 定义所有切块策略必须实现的接口
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List
import logging

from lite_platform.schemas.datahub.pipeline.dto.document_structure_dto import Document


class BaseChunkStrategy(ABC):
    """切块策略基类，所有切块策略实现必须继承此类"""

    def __init__(self, strategy_code: str, strategy_config: Dict[str, Any]):
        """
        初始化切块策略

        Args:
            strategy_code: 策略代码
            strategy_config: 策略配置（字典）
        """
        self.strategy_code = strategy_code
        self.strategy_config = strategy_config
        self.logger = logging.getLogger(self.__class__.__name__)

    @property
    def name(self) -> str:
        """策略名称"""
        return self.strategy_config.get("name", self.strategy_code)

    @property
    def params(self) -> Dict[str, Any]:
        """策略参数"""
        return self.strategy_config.get("params", {})

    def chunk(
        self,
        documents: List[Document],
        chunk_strategy_params: Dict[str, Any],
    ) -> List[Document]:
        """
        对文档进行切块

        Args:
            documents: 文档列表
            chunk_strategy_params: 切块策略参数

        Returns:
            List[Document]: 切块后的文档列表（chunks）
        """
        params = {**self.params, **chunk_strategy_params}
        params = self._unescape_params(params)
        return self._chunk_impl(documents, **params)

    @abstractmethod
    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        切块的具体实现（子类必须实现）

        Args:
            documents: 文档列表
            **kwargs: 合并后的参数

        Returns:
            List[Document]: 切块后的文档列表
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

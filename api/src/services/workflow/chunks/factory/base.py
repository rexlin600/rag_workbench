"""
切块策略基类 - 定义所有切块策略必须实现的接口
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List

from src.core.logging import setup_logger
from src.schemas.common.document import Document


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
        self.logger = setup_logger(self.__class__.__name__)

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

        此方法封装了参数处理等通用逻辑，子类应实现 _chunk_impl 方法

        Args:
            documents: 文档列表
            chunk_strategy_params: 切块策略参数

        Returns:
            List[Document]: 切块后的文档列表（chunks）
        """
        # 1. 合并参数
        params = {**self.params, **chunk_strategy_params}

        # 2. 处理参数中的转义字符（默认去除转义）
        params = self._unescape_params(params)
        self.logger.info(
            f"切块策略最终参数: strategy_code={self.strategy_code}, "
            f"转义处理后参数={params}"
        )

        # 3. 调用子类实现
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

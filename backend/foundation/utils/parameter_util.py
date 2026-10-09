"""
参数处理工具
用于处理参数定义、提取默认值、验证参数等通用功能
"""

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def extract_default_values(
    parameters: Optional[List[Dict[str, Any]]],
) -> Dict[str, Any]:
    """
    从参数定义列表中提取默认值

    Args:
        parameters: 参数定义列表

    Returns:
        Dict[str, Any]: 包含参数名和默认值的字典
    """
    if not parameters:
        return {}

    default_values = {}
    for param in parameters:
        name = param.get("name")
        if not name:
            continue

        # 如果有 children（嵌套参数），递归处理
        if "children" in param and isinstance(param["children"], list):
            children_defaults = extract_default_values(param["children"])
            if children_defaults:
                default_values[name] = children_defaults
        else:
            if "default" in param:
                default_values[name] = param["default"]

    return default_values


def parameters_to_dict(parameters: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """将 UI 存储的参数列表转换为平铺的字典。"""
    if not parameters:
        return {}

    result = {}
    for param in parameters:
        name = param.get("name")
        value = param.get("value")
        if name is not None:
            result[name] = value

    return result

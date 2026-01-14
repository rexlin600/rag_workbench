"""
参数处理工具
用于处理参数定义、提取默认值、验证参数等通用功能
"""

from typing import Any, Dict, List, Optional, Tuple

from src.core.logging import setup_logger

logger = setup_logger(__name__)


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
            # 普通参数，使用 default 值
            if "default" in param:
                default_values[name] = param["default"]

    return default_values


def validate_parameter_value(
    param_def: Dict[str, Any], value: Any
) -> Tuple[bool, Optional[str]]:
    """
    验证参数值是否符合参数定义的要求

    Args:
        param_def: 参数定义
        value: 参数值

    Returns:
        Tuple[bool, Optional[str]]: (是否有效, 错误信息)
    """
    param_name = param_def.get("name", "")
    param_type = param_def.get("type", "string")
    required = param_def.get("required", False)
    validation = param_def.get("validation", {})

    # 必填验证
    if required and (value is None or value == ""):
        return False, f"{param_def.get('label', param_name)} 是必填项"

    # 如果值为空且不是必填，直接通过
    if value is None or value == "":
        return True, None

    # 类型验证
    if param_type == "number":
        if not isinstance(value, (int, float)) or (
            isinstance(value, float) and value != value
        ):  # NaN check
            return False, f"{param_def.get('label', param_name)} 必须是数字"
        # 范围验证
        if "min" in param_def and value < param_def["min"]:
            return (
                False,
                f"{param_def.get('label', param_name)} 不能小于 {param_def['min']}",
            )
        if "max" in param_def and value > param_def["max"]:
            return (
                False,
                f"{param_def.get('label', param_name)} 不能大于 {param_def['max']}",
            )
    elif param_type == "boolean":
        if not isinstance(value, bool):
            return False, f"{param_def.get('label', param_name)} 必须是布尔值"
    elif param_type == "array":
        if not isinstance(value, list):
            return False, f"{param_def.get('label', param_name)} 必须是数组"
    elif param_type == "object":
        if not isinstance(value, dict):
            return False, f"{param_def.get('label', param_name)} 必须是对象"

    # 正则表达式验证
    if validation.get("pattern") and isinstance(value, str):
        import re

        try:
            pattern = re.compile(validation["pattern"])
            if not pattern.match(value):
                return (
                    False,
                    validation.get("message")
                    or f"{param_def.get('label', param_name)} 格式不正确",
                )
        except re.error as e:
            logger.warning(f"正则表达式错误: {validation['pattern']}, {str(e)}")

    return True, None

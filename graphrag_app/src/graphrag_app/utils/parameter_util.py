"""
参数处理工具
"""
from typing import Any, Dict, List, Optional


def parameters_to_dict(parameters: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """
    将 UI 存储的参数列表转换为平铺的字典
    
    Args:
        parameters: 参数列表，格式如 [{"name": "host", "value": "localhost"}, ...]
        
    Returns:
        Dict[str, Any]: 平铺的字典，如 {"host": "localhost"}
    """
    if not parameters:
        return {}
    
    result = {}
    for param in parameters:
        name = param.get("name")
        value = param.get("value")
        if name is not None:
            result[name] = value
            
    return result

"""
嵌入策略实现模块

注意：具体策略类已移至延迟导入，避免启动时加载 torch、transformers 等重型依赖。
如需使用具体策略类，请通过工厂类创建实例。
"""

# 只导出基础类，具体策略类由工厂延迟导入
from ..factory.base import BaseEmbeddingStrategy

__all__ = [
    "BaseEmbeddingStrategy",
]

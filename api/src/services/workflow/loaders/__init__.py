"""
文档加载器模块
使用延迟导入策略，避免模块加载时的性能开销。
"""

# 只导出工厂类，不导入具体的 loader 类
# 具体的 loader 类会在首次使用时由 LoaderFactory 延迟导入
from src.services.workflow.loaders.factory import BaseLoader, LoaderFactory

__all__ = [
    "BaseLoader",
    "LoaderFactory",
]

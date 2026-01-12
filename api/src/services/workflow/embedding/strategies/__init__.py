"""
嵌入策略实现模块
"""

from .alibaba_cloud_embedding import AlibabaCloudEmbeddingStrategy
from .huggingface_embedding import HuggingFaceEmbeddingStrategy

__all__ = [
    "HuggingFaceEmbeddingStrategy",
    "AlibabaCloudEmbeddingStrategy",
]

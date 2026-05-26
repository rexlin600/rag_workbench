"""共享基础服务类 — 委托给 lite_model_layer。"""
from lite_model_layer.services.base_service import BaseService, SoftDeleteMixin

__all__ = ["BaseService", "SoftDeleteMixin"]

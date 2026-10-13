"""qa 工作台服务层领域错误（由路由层映射为统一错误体，foundation 不依赖 server）。"""

from __future__ import annotations

from typing import Any


class QaNotFoundError(LookupError):
    """资源不存在（路由层映射 404 not_found）。"""

    def __init__(self, resource: str, ident: Any):
        super().__init__(f"{resource} 不存在: {ident}")
        self.resource = resource
        self.ident = ident


class QaInvalidRequestError(ValueError):
    """请求参数/配置不合法（路由层映射 422 invalid_request）。"""

    def __init__(self, message: str, *, detail: Any | None = None):
        super().__init__(message)
        self.detail = detail
        self.message = message


class QaConfigMissingError(RuntimeError):
    """问答编排配置缺失/不可用（路由层映射 503）。"""

    def __init__(self, message: str = "问答编排配置不可用，请先完成问答配置"):
        super().__init__(message)
        self.message = message


class QaSystemPresetReadonlyError(Exception):
    """系统预置模版不可编辑/删除（路由层映射 409 system_preset_readonly）。"""

    def __init__(self, preset_name: str, preset_id: int):
        super().__init__(f"系统预置模版「{preset_name}」不可修改或删除")
        self.preset_name = preset_name
        self.preset_id = preset_id

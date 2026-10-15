"""解析引擎类型目录。

两部分目录：
- **内置引擎**（engine_type=builtin）：本地代码解析能力，逐 loader 建行
  （engine_name=loader_id），``supported_formats`` 来自 engine loader 注册表
  （含各 loader 支持的扩展名），用于「区分文档格式 / 解析方式」；
  ``builtin_loader_catalog()`` 提供该视图，行数据由 bootstrap 幂等灌入。
- **远程引擎**：MinerU / PaddleOCR-VL / OpenDataLoader / 通用云解析服务，
  各类型带 ``connection_fields``（base_url、api_key 敏感字段经凭据库托管），
  可注册多实例（同一类型多套部署）。

执行边界：本包只承载「管理平面」（目录/校验/连通性）；远程引擎的真实
解析执行接线（异步任务提交、进度回收）为后续施工项，内置引擎的执行
链路为 ``foundation.engine.processing.loader``（doc_parsing 服务复用）。
"""

from __future__ import annotations

import threading
from typing import Any

BUILTIN_ENGINE_TYPE = "builtin"

# 引擎新布局 → 旧布局回退（与 doc_parsing.registry 同口径）
_LOADER_FACTORY_PATHS = (
    "foundation.engine.processing.loader.factory",
    "foundation.engine.loader.factory",
)

_FIELD_DEFAULTS = {
    "type": "string",
    "required": False,
    "sensitive": False,
}


def _field(name: str, **kw: Any) -> dict[str, Any]:
    field = {"name": name, **_FIELD_DEFAULTS}
    field.update(kw)
    return field


def _loader_factory():
    for module_path in _LOADER_FACTORY_PATHS:
        try:
            return __import__(module_path, fromlist=["LoaderFactory"]).LoaderFactory
        except ImportError:
            continue
    raise ImportError("engine LoaderFactory 不可用（新旧路径均未找到）")


def builtin_loader_catalog() -> list[dict[str, Any]]:
    """内置解析能力目录：[{loader_id, name, extensions}]（extensions 无点小写）。

    与 doc_parsing.registry.loader_catalog 同源（engine loader 注册表），
    foundation 侧不能 import doc_parsing（依赖方向：doc_parsing → foundation），
    故此处直接读注册表。
    """
    factory = _loader_factory()
    catalog: list[dict[str, Any]] = []
    for loader_id in factory.list_loaders():
        loader_cls = factory.get_loader_class(loader_id)
        if loader_cls is None:
            continue
        try:
            extensions = sorted({
                str(ext).lower().lstrip(".")
                for ext in (loader_cls.file_types() or [])
            })
        except Exception:
            extensions = []
        catalog.append({
            "loader_id": loader_id,
            "name": getattr(loader_cls, "loader_name", None) or loader_cls.__name__,
            "extensions": extensions,
        })
    catalog.sort(key=lambda item: item["loader_id"])
    return catalog


def _remote_types() -> list[dict[str, Any]]:
    """远程解析引擎类型（管理平面目录；runtime_ready=执行接线是否已适配）。"""
    return [
        {
            "type": "mineru",
            "display_name": "MinerU",
            "builtin": False,
            "runtime_ready": False,
            "description": "MinerU 文档解析服务（PDF/图片 高保真结构化，支持自建与云 API）。",
            "connection_fields": [
                _field("base_url", required=True, description="服务地址（自建部署或云 API 网关）"),
                _field("api_key", required=False, sensitive=True,
                       description="API Key（托管凭据库）"),
                _field("timeout_seconds", type="number", required=False, default=300,
                       description="单文件解析超时（秒）"),
            ],
            "supported_formats": [
                {"extension": "pdf"}, {"extension": "png"}, {"extension": "jpg"},
                {"extension": "jpeg"},
            ],
        },
        {
            "type": "paddleocr_vl",
            "display_name": "PaddleOCR-VL",
            "builtin": False,
            "runtime_ready": False,
            "description": "PaddleOCR-VL 版面解析服务（扫描件/图片 OCR 与版面还原）。",
            "connection_fields": [
                _field("base_url", required=True, description="服务地址（PaddleServer / 自建推理服务）"),
                _field("api_key", required=False, sensitive=True,
                       description="API Key（托管凭据库）"),
                _field("timeout_seconds", type="number", required=False, default=300,
                       description="单文件解析超时（秒）"),
            ],
            "supported_formats": [
                {"extension": "pdf"}, {"extension": "png"}, {"extension": "jpg"},
                {"extension": "jpeg"}, {"extension": "bmp"},
            ],
        },
        {
            "type": "opendataloader",
            "display_name": "OpenDataLoader",
            "builtin": False,
            "runtime_ready": False,
            "description": "OpenDataLoader 文档解析服务（PDF 转 Markdown/结构化）。",
            "connection_fields": [
                _field("base_url", required=True, description="服务地址"),
                _field("api_key", required=False, sensitive=True,
                       description="API Key（托管凭据库）"),
                _field("timeout_seconds", type="number", required=False, default=300,
                       description="单文件解析超时（秒）"),
            ],
            "supported_formats": [
                {"extension": "pdf"}, {"extension": "docx"}, {"extension": "pptx"},
            ],
        },
        {
            "type": "cloud_http",
            "display_name": "云厂商解析服务",
            "builtin": False,
            "runtime_ready": False,
            "description": "通用 HTTP 文档解析服务（阿里云/腾讯云等文档智能，按厂商 OpenAPI 对接）。",
            "connection_fields": [
                _field("base_url", required=True, description="服务 OpenAPI 接入点"),
                _field("api_key", required=False, sensitive=True,
                       description="AccessKey / API Key（托管凭据库）"),
                _field("secret_key", required=False, sensitive=True,
                       description="SecretKey（签名用，托管凭据库）"),
                _field("timeout_seconds", type="number", required=False, default=300,
                       description="单文件解析超时（秒）"),
            ],
            "supported_formats": [
                {"extension": "pdf"}, {"extension": "docx"}, {"extension": "xlsx"},
            ],
        },
    ]


class ParsingEngineCatalogService:
    """解析引擎类型目录（进程内单例；内置 loader 目录动态读取）。"""

    def __init__(self) -> None:
        self._remote_types: list[dict[str, Any]] = _remote_types()
        self._by_type: dict[str, dict[str, Any]] = {
            t["type"]: t for t in self._remote_types
        }

    def list_types(self) -> list[dict[str, Any]]:
        """引擎类型清单（内置在前，随后为可注册的远程类型）。"""
        builtin = {
            "type": BUILTIN_ENGINE_TYPE,
            "display_name": "内置解析引擎",
            "builtin": True,
            "runtime_ready": True,
            "description": "本地代码解析能力（engine loader 注册表），按文档格式/解析方式区分，"
                           "随服务自动注册，无需配置连接。",
            "connection_fields": [],
        }
        return [builtin] + [dict(t) for t in self._remote_types]

    def get_type(self, type_name: str | None) -> dict[str, Any] | None:
        if not type_name:
            return None
        type_name = type_name.strip().lower()
        if type_name == BUILTIN_ENGINE_TYPE:
            return self.list_types()[0]
        return self._by_type.get(type_name)

    def is_builtin_type(self, type_name: str | None) -> bool:
        return (type_name or "").strip().lower() == BUILTIN_ENGINE_TYPE

    def loader_catalog(self) -> list[dict[str, Any]]:
        """内置 loader 目录（读取失败时返回空列表，不阻塞管理面）。"""
        try:
            return builtin_loader_catalog()
        except Exception:  # noqa: BLE001
            return []

    def sensitive_field_names(self, type_name: str | None) -> set[str]:
        """该类型标记 ``sensitive`` 的字段名集合（敏感参数只准经凭据库托管）。"""
        entry = self.get_type(type_name)
        if not entry:
            return set()
        return {
            str(field["name"])
            for field in entry.get("connection_fields") or []
            if isinstance(field, dict) and field.get("sensitive") and field.get("name")
        }


_SERVICE: ParsingEngineCatalogService | None = None
_LOCK = threading.Lock()


def get_parsing_engine_catalog_service() -> ParsingEngineCatalogService:
    global _SERVICE
    with _LOCK:
        if _SERVICE is None:
            _SERVICE = ParsingEngineCatalogService()
        return _SERVICE

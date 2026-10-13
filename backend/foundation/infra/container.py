"""AppContainer：进程级装配单例（settings / 事件总线 / 模型网关 / 域 api 门面）。

- settings：``foundation.infra.settings`` 模块引用（配置按域拆分后的聚合入口）；
- event_bus：进程内同步事件总线（``foundation.infra.events``）；
- gateway：``foundation.contracts.gateway.ModelGateway`` 实例（engine gateway
  local 形态——延迟 import + 工厂函数，engine 侧重构（Wave1-A）未就绪时给出
  明确错误而非 import 期炸裂）；
- 域 api 门面：五域 ``foundation.domains.<域>.api`` 的惰性引用（server 编排
  与跨域调用的唯一入口；infra 不反向 import 域，访问在调用时发生）。

单例经 ``get_container()`` / ``reset_container()``（测试）管理。
"""

from __future__ import annotations

import importlib
import logging
import types
from typing import Any

from foundation.contracts.gateway import ModelGateway
from foundation.infra.events import SyncEventBus

logger = logging.getLogger(__name__)

# 五域 api 门面模块的完整路径（域 api 尚未 import 时不触发，惰性解析）
_DOMAIN_API_MODULES: dict[str, str] = {
    "ai_config": "foundation.domains.ai_config.api",
    "eval": "foundation.domains.eval.api",
    "graph": "foundation.domains.graph.api",
    "pipeline": "foundation.domains.pipeline.api",
    "qa": "foundation.domains.qa.api",
}

# engine gateway local 形态的候选模块与类名（Wave1-A 目标路径）
_GATEWAY_LOCAL_MODULE = "foundation.engine.gateway.local"
_GATEWAY_LOCAL_CLASS_NAMES = ("LocalGateway", "LocalModelGateway")


class AppContainer:
    """进程装配单例：一次构建，全进程共享。"""

    def __init__(self, settings: Any | None = None) -> None:
        # settings 为 settings 包模块（避免拷贝值——测试常 monkeypatch 模块属性）
        self.settings = settings if settings is not None else _import_settings()
        self.event_bus = SyncEventBus()
        self._gateway: ModelGateway | None = None
        self._domain_apis: dict[str, types.ModuleType] = {}

    # ── 模型网关 ────────────────────────────────────────────────────────────

    def get_gateway(self) -> ModelGateway:
        """ModelGateway 实例（local 形态，懒构建缓存）。

        GATEWAY__MODE=grpc 为档 B：当前仅实现 local 工厂；grpc 形态由
        model_gateway 包落地后接入（同签名）。
        """
        if self._gateway is not None:
            return self._gateway
        self._gateway = _build_local_gateway()
        return self._gateway

    # ── 域 api 门面（惰性） ─────────────────────────────────────────────────

    def domain_api(self, domain: str) -> types.ModuleType:
        """取域 api 门面模块（首次访问时 import，之后缓存）。"""
        if domain not in _DOMAIN_API_MODULES:
            raise KeyError(f"未知域: {domain}（允许: {sorted(_DOMAIN_API_MODULES)}）")
        if domain not in self._domain_apis:
            self._domain_apis[domain] = importlib.import_module(_DOMAIN_API_MODULES[domain])
        return self._domain_apis[domain]

    @property
    def qa_api(self) -> types.ModuleType:
        return self.domain_api("qa")

    @property
    def ai_config_api(self) -> types.ModuleType:
        return self.domain_api("ai_config")

    @property
    def graph_api(self) -> types.ModuleType:
        return self.domain_api("graph")

    @property
    def pipeline_api(self) -> types.ModuleType:
        return self.domain_api("pipeline")

    @property
    def eval_api(self) -> types.ModuleType:
        return self.domain_api("eval")


def _import_settings() -> Any:
    return importlib.import_module("foundation.infra.settings")


def _build_local_gateway() -> ModelGateway:
    """engine gateway local 工厂（延迟 import；Wave1-A 未就绪时报可诊断错误）。"""
    last_error: ImportError | None = None
    for class_name in _GATEWAY_LOCAL_CLASS_NAMES:
        try:
            module = importlib.import_module(_GATEWAY_LOCAL_MODULE)
        except ImportError as exc:  # engine gateway 包未落地（Wave1-A 进行中）
            last_error = exc
            break
        factory = getattr(module, "build_local_gateway", None)
        if callable(factory):
            gateway = factory()
            logger.info("[container] 模型网关就绪（%s.%s）", module.__name__, "build_local_gateway")
            return gateway  # type: ignore[no-any-return]
        gateway_cls = getattr(module, class_name, None)
        if gateway_cls is not None:
            gateway = gateway_cls()
            logger.info("[container] 模型网关就绪（%s.%s）", module.__name__, class_name)
            return gateway  # type: ignore[no-any-return]
        last_error = ImportError(
            f"{_GATEWAY_LOCAL_MODULE} 未提供 build_local_gateway() 或 "
            f"{'/'.join(_GATEWAY_LOCAL_CLASS_NAMES)}（Wave1-A engine gateway 未就绪）"
        )
        break
    raise RuntimeError(
        "模型网关 local 形态不可用：请确认 Wave1-A 已落成 "
        f"{_GATEWAY_LOCAL_MODULE}（build_local_gateway() 或 "
        f"{'/'.join(_GATEWAY_LOCAL_CLASS_NAMES)}）。原始错误: {last_error}"
    ) from last_error


_container: AppContainer | None = None


def get_container() -> AppContainer:
    """进程级容器单例。"""
    global _container
    if _container is None:
        _container = AppContainer()
    return _container


def reset_container() -> None:
    """重置单例（测试用：隔离事件订阅与网关缓存）。"""
    global _container
    _container = None

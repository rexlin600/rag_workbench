"""解析引擎实例 CRUD 服务（ai_parsing_engines · 数据与扩展/扩展引擎）。

内置引擎行（engine_type=builtin）由启动 bootstrap 按 loader 注册表管理：
类型/名称/支持格式不可手改、不可删除，仅允许启停与备注维护。
远程引擎（MinerU / PaddleOCR-VL / OpenDataLoader / 云服务）按类型目录注册：
base_url 必填，敏感参数经 credential_id 托管凭据库。
"""

import logging
from typing import Any

from foundation.domains.ai_config.models.parsing_engine import ParsingEngine
from foundation.domains.ai_config.parsing_engine_registry.catalog import (
    get_parsing_engine_catalog_service,
)
from foundation.domains.ai_config.parsing_engine_registry.probes import (
    test_parsing_engine_connection,
)
from foundation.domains.ai_config.repository.parsing_engine import (
    ParsingEngineRepository,
)

logger = logging.getLogger(__name__)

# 内置引擎行允许人工维护的字段（其余由 bootstrap 按 loader 注册表同步）
_BUILTIN_EDITABLE = {"display_name", "description", "enabled"}


class ParsingEngineCRUDService:
    def __init__(self, session):
        self.session = session
        self.repo = ParsingEngineRepository(session)

    @staticmethod
    def _strip_sensitive(engine_type: str | None, parameters: dict[str, Any]) -> dict[str, Any]:
        """防御性剥离类型目录标记 sensitive 的字段（敏感参数只准走凭据库）。"""
        sensitive = get_parsing_engine_catalog_service().sensitive_field_names(engine_type)
        return {k: v for k, v in (parameters or {}).items() if k not in sensitive}

    async def list_all(self, engine_type: str | None = None) -> list[ParsingEngine]:
        return await self.repo.list_by_type(engine_type)

    async def get_by_id(self, engine_id: int) -> ParsingEngine | None:
        return await self.repo.get_by_id(engine_id)

    async def create(self, data: dict[str, Any]) -> ParsingEngine:
        catalog = get_parsing_engine_catalog_service()
        engine_type = (data.get("engine_type") or "").strip().lower()
        if engine_type == "builtin":
            raise ValueError("内置解析引擎随服务自动注册，不支持手动创建")
        if catalog.get_type(engine_type) is None:
            raise ValueError(f"不支持的解析引擎类型: {engine_type}，请从类型目录选择")
        if not (data.get("base_url") or "").strip():
            raise ValueError("远程解析引擎必须提供服务地址（base_url）")
        data["engine_type"] = engine_type
        data["parameters"] = self._strip_sensitive(engine_type, data.get("parameters"))
        if not data.get("supported_formats"):
            data["supported_formats"] = catalog.get_type(engine_type).get("supported_formats") or []
        row = ParsingEngine(**data, is_builtin=False)
        return await self.repo.add(row)

    async def update(self, engine_id: int, data: dict[str, Any]) -> ParsingEngine | None:
        row = await self.repo.get_by_id(engine_id)
        if not row:
            return None
        if row.is_builtin:
            data = {k: v for k, v in data.items() if k in _BUILTIN_EDITABLE}
        else:
            catalog = get_parsing_engine_catalog_service()
            if data.get("engine_type"):
                engine_type = str(data["engine_type"]).strip().lower()
                if engine_type == "builtin" or catalog.get_type(engine_type) is None:
                    raise ValueError(f"不支持的解析引擎类型: {engine_type}，请从类型目录选择")
                data["engine_type"] = engine_type
            if "parameters" in data:
                data["parameters"] = self._strip_sensitive(
                    data.get("engine_type") or row.engine_type, data.get("parameters")
                )
            # 引擎类型变化且未显式声明支持格式时，回填该类型默认格式
            if (
                data.get("engine_type")
                and data["engine_type"] != row.engine_type
                and not data.get("supported_formats")
            ):
                data["supported_formats"] = (
                    catalog.get_type(data["engine_type"]).get("supported_formats") or []
                )
        for key, value in data.items():
            if value is not None and hasattr(row, key):
                setattr(row, key, value)
        return await self.repo.save(row)

    async def toggle_enable(self, engine_id: int, enabled: bool) -> ParsingEngine | None:
        row = await self.repo.get_by_id(engine_id)
        if not row:
            return None
        row.enabled = enabled
        return await self.repo.save(row)

    async def soft_delete(self, engine_id: int) -> bool:
        row = await self.repo.get_by_id(engine_id)
        if not row:
            return False
        if row.is_builtin:
            raise ValueError("内置解析引擎不可删除（可停用）")
        return await self.repo.soft_delete(row)

    async def test_connection(self, engine_id: int) -> dict[str, Any]:
        row = await self.repo.get_by_id(engine_id)
        if not row:
            return {"ok": False, "message": "解析引擎不存在"}
        params = dict(row.parameters or {})
        if row.credential_id:
            from foundation.engine.provider.credentials import resolve_runtime_credential

            cred = resolve_runtime_credential({"credential_id": row.credential_id}) or {}
            for key in ("api_key", "secret_key"):
                if cred.get(key):
                    params[key] = cred[key]
        params.setdefault("base_url", row.base_url)
        import time

        started = time.perf_counter()
        ok, message = test_parsing_engine_connection(row.engine_type, params)
        return {
            "ok": ok,
            "message": message,
            "latency_ms": int((time.perf_counter() - started) * 1000),
        }

    def test_connection_params(
        self, engine_type: str, parameters: dict[str, Any], credential_id: int | None
    ) -> dict[str, Any]:
        """表单未保存场景：请求参数剥离敏感键后 + 凭据库敏感参数合并探测。"""
        merged = self._strip_sensitive(engine_type, parameters)
        if credential_id:
            from foundation.engine.provider.credentials import resolve_runtime_credential

            cred = resolve_runtime_credential({"credential_id": credential_id}) or {}
            for key in ("api_key", "secret_key"):
                if cred.get(key):
                    merged[key] = cred[key]
        return merged

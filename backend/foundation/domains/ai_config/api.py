"""ai_config 域门面（跨域与 server 访问本域的唯一入口）。

架构约定（tests/architecture 强制）：域间互引与 server 只准 import
``foundation.domains.ai_config.api`` + ``foundation.contracts``；本模块聚合：

- 公开操作：各 CRUD 服务公开方法的一行委托门面（``ai_config_api.xxx(db, ...)``，
  签名等价；资源前缀消歧——本域六套 CRUD 服务方法名同名）；
- 探测：向量库类型目录/探针经这里转出（server 不准直接 import foundation.engine）；
- 契约视图：server 路由签名所需的 schema / 模型 / 常量再导出；
- 事件接线：``register_event_handlers(bus)``（订阅关系见 ``ai_config.events``）。

本域 services 的既有实现不变；新增跨域操作先在这里挂门面再使用。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.events import register_event_handlers  # noqa: F401
from foundation.domains.ai_config.file_storage_registry import (  # noqa: F401
    get_file_storage_catalog_service,
)
from foundation.domains.ai_config.file_storage_registry import probes as fs_store_probes
from foundation.domains.ai_config.file_storage_registry.bootstrap import (
    ensure_builtin_file_storage as _ensure_builtin_file_storage,
)
from foundation.domains.ai_config.graph_store_registry import (  # noqa: F401
    get_graph_store_catalog_service,
)
from foundation.domains.ai_config.models.file_storage import FileStorage  # noqa: F401
from foundation.domains.ai_config.models.provider import Provider  # noqa: F401
from foundation.domains.ai_config.models.parsing_engine import ParsingEngine  # noqa: F401
from foundation.domains.ai_config.parsing_engine_registry import (  # noqa: F401
    builtin_loader_catalog,
    get_parsing_engine_catalog_service,
)
from foundation.domains.ai_config.parsing_engine_registry.bootstrap import (
    ensure_builtin_parsing_engines as _ensure_builtin_parsing_engines,
)
from foundation.domains.ai_config.services import llm_connection_probe
from foundation.domains.ai_config.services.provider_registry_service import (
    ProviderRegistryService,
)
from foundation.domains.ai_config.services.credential_service import CredentialService
from foundation.domains.ai_config.services.embedding_config_crud_service import (
    EmbeddingConfigCRUDService,
)
from foundation.domains.ai_config.services.file_storage_crud_service import (
    FileStorageCRUDService,
)
from foundation.domains.ai_config.services.graph_store_crud_service import (
    GraphStoreCRUDService,
)
from foundation.domains.ai_config.services.llm_config_crud_service import (
    LLMConfigCRUDService,
)
from foundation.domains.ai_config.services.llm_task_crud_service import (
    LLMTaskCRUDService,
)
from foundation.domains.ai_config.services.parsing_engine_crud_service import (
    ParsingEngineCRUDService,
)
from foundation.domains.ai_config.services.prompt_optimize_service import (
    PromptOptimizeService,
)
from foundation.domains.ai_config.services.prompt_template_service import (
    PromptTemplateManageService,
)
from foundation.domains.ai_config.services.rerank_config_crud_service import (
    RerankConfigCRUDService,
)
from foundation.domains.ai_config.services.vector_database_crud_service import (
    VectorDatabaseCRUDService,
)
from foundation.domains.ai_config.services.vector_runtime import (  # noqa: F401
    build_vector_config,
)
from foundation.domains.ai_config.services.runtime_resolver import (  # noqa: F401
    GraphStoreRuntimeResolver,
    VectorStoreRuntimeResolver,
)
from foundation.domains.ai_config.services.web_search_config_crud_service import (
    WebSearchConfigCRUDService,
)
from foundation.domains.ai_config.vector_store_registry import (
    get_vector_store_catalog_service,  # noqa: F401
)
from foundation.domains.ai_config.vector_store_registry import probes as vs_store_probes
from foundation.domains.ai_config.vector_store_registry.catalog import (  # noqa: F401
    REMOVED_TYPES,
)
from foundation.domains.ai_config.vector_store_registry.bootstrap import (
    ensure_builtin_vector_database as _ensure_builtin_vector_database,
    probe_and_ensure_pgvector as _probe_and_ensure_pgvector,
)

__all__ = [
    "FileStorage",
    "ParsingEngine",
    "Provider",
    "REMOVED_TYPES",
    "builtin_loader_catalog",
    "get_file_storage_catalog_service",
    "get_graph_store_catalog_service",
    "get_parsing_engine_catalog_service",
    "get_vector_store_catalog_service",
    "llm_connection_probe",
    "register_event_handlers",
    "fs_store_probes",
    "vs_store_probes",
    # provider（厂商管理）
    "create_provider_vendor",
    "delete_provider_vendor",
    "get_provider_vendor",
    "list_provider_options",
    "list_provider_vendors",
    "update_provider_vendor",
    # credential
    "credential_create",
    "credential_delete",
    "credential_get",
    "credential_list",
    "credential_rotate",
    "credential_reveal",
    "credential_to_item",
    "credential_update",
    # llm
    "create_llm_config",
    "get_llm_config",
    "list_llm_configs",
    "soft_delete_llm_config",
    "toggle_llm_config",
    "update_llm_config",
    # llm task（ai_llm_tasks）
    "create_llm_task",
    "get_enabled_llm_task_by_type",
    "get_llm_task",
    "list_llm_tasks",
    "soft_delete_llm_task",
    "update_llm_task",
    # embedding
    "create_embedding_config",
    "get_embedding_config",
    "list_embedding_configs",
    "soft_delete_embedding_config",
    "toggle_embedding_config",
    "update_embedding_config",
    # rerank
    "create_rerank_config",
    "get_rerank_config",
    "list_rerank_configs",
    "soft_delete_rerank_config",
    "toggle_rerank_config",
    "update_rerank_config",
    # vector database
    "build_vector_config",
    "create_vector_database",
    "get_any_vector_database",
    "get_vector_database",
    "get_vector_database_by_provider_and_name",
    "list_vector_databases",
    "resurrect_vector_database",
    "soft_delete_vector_database",
    "toggle_vector_database",
    "update_vector_database",
    # graph store
    "create_graph_store",
    "get_graph_store",
    "list_graph_stores",
    "reveal_graph_store_password",
    "soft_delete_graph_store",
    "test_graph_store_connection",
    "update_graph_store",
    # file storage
    "create_file_storage",
    "get_file_storage",
    "list_file_storages",
    "soft_delete_file_storage",
    "toggle_file_storage",
    "update_file_storage",
    # parsing engine
    "create_parsing_engine",
    "get_parsing_engine",
    "list_parsing_engines",
    "soft_delete_parsing_engine",
    "toggle_parsing_engine",
    "update_parsing_engine",
    # web search
    "create_web_search_config",
    "get_web_search_config",
    "list_web_search_configs",
    "soft_delete_web_search_config",
    "toggle_web_search_config",
    "update_web_search_config",
    # prompt
    "create_prompt_template",
    "delete_prompt_template",
    "get_prompt_template",
    "list_prompt_templates",
    "optimize_prompt",
    "toggle_prompt_template",
    "update_prompt_template",
    # vector store bootstrap（server lifespan 用）
    "ensure_builtin_vector_database",
    "probe_and_ensure_pgvector",
    # 数据与扩展 bootstrap（server lifespan 用）
    "ensure_builtin_file_storage",
    "ensure_builtin_parsing_engines",
]

# ─── 厂商管理（/providers）─────────────────────────────────────────────────


async def list_provider_vendors(db: AsyncSession) -> list[Any]:
    """厂商档案全量列表（含首灌；generic 固定置底）。"""
    service = ProviderRegistryService(db)
    await service.ensure_seeded()
    return await service.list_vendors()


async def get_provider_vendor(db: AsyncSession, provider: str) -> Any | None:
    service = ProviderRegistryService(db)
    await service.ensure_seeded()
    return await service.get_vendor(provider)


async def create_provider_vendor(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await ProviderRegistryService(db).create(data)


async def update_provider_vendor(
    db: AsyncSession, provider: str, data: dict[str, Any]
) -> Any | None:
    return await ProviderRegistryService(db).update(provider, data)


async def delete_provider_vendor(db: AsyncSession, provider: str) -> bool:
    return await ProviderRegistryService(db).soft_delete(provider)


async def list_provider_options(db: AsyncSession) -> list[dict[str, Any]]:
    """厂商选项（轻量档案）：凭据建档/绑定与各配置页厂商下拉数据源。"""
    return await ProviderRegistryService(db).list_provider_options()


# ─── 凭据库（/credentials）──────────────────────────────────────────────────


async def credential_get(db: AsyncSession, credential_id: int) -> Any | None:
    return await CredentialService(db).get(credential_id)


async def credential_list(
    db: AsyncSession,
    *,
    offset: int = 0,
    limit: int = 20,
    provider: str | None = None,
    credential_type: str | None = None,
    sort_specs: list[tuple[str, bool]] | None = None,
) -> tuple[list[Any], int]:
    return await CredentialService(db).list(
        offset=offset,
        limit=limit,
        provider=provider,
        credential_type=credential_type,
        sort_specs=sort_specs,
    )


async def credential_create(db: AsyncSession, req: Any) -> Any:
    return await CredentialService(db).create(req)


async def credential_update(db: AsyncSession, row: Any, req: Any) -> Any:
    return await CredentialService(db).update(row, req)


async def credential_rotate(db: AsyncSession, row: Any, req: Any) -> Any:
    return await CredentialService(db).rotate(row, req)


async def credential_delete(db: AsyncSession, row: Any) -> None:
    await CredentialService(db).delete(row)


async def credential_reveal(db: AsyncSession, row: Any) -> dict[str, str | None]:
    return await CredentialService(db).reveal(row)


def credential_to_item(row: Any) -> Any:
    return CredentialService.to_item(row)


# ─── LLM 配置（/llm/configs）────────────────────────────────────────────────


async def list_llm_configs(db: AsyncSession, provider: str | None = None) -> list[Any]:
    return await LLMConfigCRUDService(db).list_all(provider=provider)


async def get_llm_config(db: AsyncSession, config_id: int) -> Any | None:
    return await LLMConfigCRUDService(db).get_by_id(config_id)


async def create_llm_config(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await LLMConfigCRUDService(db).create(data)


async def update_llm_config(
    db: AsyncSession, config_id: int, data: dict[str, Any]
) -> Any | None:
    return await LLMConfigCRUDService(db).update(config_id, data)


async def toggle_llm_config(
    db: AsyncSession, config_id: int, enable: bool
) -> Any | None:
    return await LLMConfigCRUDService(db).toggle_enable(config_id, enable)


async def soft_delete_llm_config(db: AsyncSession, config_id: int) -> bool:
    return await LLMConfigCRUDService(db).soft_delete(config_id)


# ─── 任务模型（/llm-tasks · ai_llm_tasks）────────────────────────────────────


async def list_llm_tasks(db: AsyncSession, task_type: str | None = None) -> list[Any]:
    return await LLMTaskCRUDService(db).list_all(task_type)


async def get_llm_task(db: AsyncSession, task_id: int) -> Any | None:
    return await LLMTaskCRUDService(db).get_by_id(task_id)


async def get_enabled_llm_task_by_type(db: AsyncSession, task_type: str) -> Any | None:
    """取指定类型的启用任务行（消费方解析入口；无记录/停用返回 None）。"""
    return await LLMTaskCRUDService(db).get_enabled_by_type(task_type)


async def create_llm_task(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await LLMTaskCRUDService(db).create(data)


async def update_llm_task(
    db: AsyncSession, task_id: int, data: dict[str, Any]
) -> Any | None:
    return await LLMTaskCRUDService(db).update(task_id, data)


async def soft_delete_llm_task(db: AsyncSession, task_id: int) -> bool:
    return await LLMTaskCRUDService(db).soft_delete(task_id)


# ─── 嵌入配置（/embedding/configs）──────────────────────────────────────────


async def list_embedding_configs(
    db: AsyncSession, provider: str | None = None
) -> list[Any]:
    return await EmbeddingConfigCRUDService(db).list_all(provider=provider)


async def get_embedding_config(db: AsyncSession, config_id: int) -> Any | None:
    return await EmbeddingConfigCRUDService(db).get_by_id(config_id)


async def create_embedding_config(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await EmbeddingConfigCRUDService(db).create(data)


async def update_embedding_config(
    db: AsyncSession, config_id: int, data: dict[str, Any]
) -> Any | None:
    return await EmbeddingConfigCRUDService(db).update(config_id, data)


async def toggle_embedding_config(
    db: AsyncSession, config_id: int, enable: bool
) -> Any | None:
    return await EmbeddingConfigCRUDService(db).toggle_enable(config_id, enable)


async def soft_delete_embedding_config(db: AsyncSession, config_id: int) -> bool:
    return await EmbeddingConfigCRUDService(db).soft_delete(config_id)


# ─── 重排配置（/rerank/configs）─────────────────────────────────────────────


async def list_rerank_configs(
    db: AsyncSession, provider: str | None = None
) -> list[Any]:
    return await RerankConfigCRUDService(db).list_all(provider=provider)


async def get_rerank_config(db: AsyncSession, config_id: int) -> Any | None:
    return await RerankConfigCRUDService(db).get_by_id(config_id)


async def create_rerank_config(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await RerankConfigCRUDService(db).create(data)


async def update_rerank_config(
    db: AsyncSession, config_id: int, data: dict[str, Any]
) -> Any | None:
    return await RerankConfigCRUDService(db).update(config_id, data)


async def toggle_rerank_config(
    db: AsyncSession, config_id: int, enable: bool
) -> Any | None:
    return await RerankConfigCRUDService(db).toggle_enable(config_id, enable)


async def soft_delete_rerank_config(db: AsyncSession, config_id: int) -> bool:
    return await RerankConfigCRUDService(db).soft_delete(config_id)


# ─── 向量库配置（/vector/stores 配置行）─────────────────────────────────────


async def list_vector_databases(
    db: AsyncSession,
    provider: str | None = None,
    *,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    return await VectorDatabaseCRUDService(db).list_all(
        provider=provider, page=page, page_size=page_size
    )


async def get_vector_database(db: AsyncSession, db_id: int) -> Any | None:
    return await VectorDatabaseCRUDService(db).get_by_id(db_id)


async def get_vector_database_by_provider_and_name(
    db: AsyncSession, provider: str, vector_db_name: str
) -> Any | None:
    return await VectorDatabaseCRUDService(db).get_by_provider_and_name(
        provider, vector_db_name
    )


async def get_any_vector_database(
    db: AsyncSession, provider: str, vector_db_name: str
) -> Any | None:
    """含软删行（创建时唯一键占用判定用）。"""
    return await VectorDatabaseCRUDService(db).get_any_by_provider_and_name(
        provider, vector_db_name
    )


async def resurrect_vector_database(
    db: AsyncSession, db_id: int, data: dict[str, Any]
) -> Any:
    return await VectorDatabaseCRUDService(db).resurrect(db_id, data)


async def create_vector_database(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await VectorDatabaseCRUDService(db).create(data)


async def update_vector_database(
    db: AsyncSession, db_id: int, data: dict[str, Any]
) -> Any | None:
    return await VectorDatabaseCRUDService(db).update(db_id, data)


async def toggle_vector_database(
    db: AsyncSession, db_id: int, enable: bool
) -> Any | None:
    return await VectorDatabaseCRUDService(db).toggle_enable(db_id, enable)


async def soft_delete_vector_database(db: AsyncSession, db_id: int) -> bool:
    return await VectorDatabaseCRUDService(db).soft_delete(db_id)


# ─── 图数据库配置（/graph/stores）───────────────────────────────────────────


async def list_graph_stores(db: AsyncSession) -> list[Any]:
    return await GraphStoreCRUDService(db).list_all()


async def get_graph_store(db: AsyncSession, store_id: int) -> Any | None:
    return await GraphStoreCRUDService(db).get_by_id(store_id)


async def create_graph_store(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await GraphStoreCRUDService(db).create(data)


async def update_graph_store(
    db: AsyncSession, store_id: int, data: dict[str, Any]
) -> Any | None:
    return await GraphStoreCRUDService(db).update(store_id, data)


async def soft_delete_graph_store(db: AsyncSession, store_id: int) -> bool:
    return await GraphStoreCRUDService(db).soft_delete(store_id)


async def reveal_graph_store_password(db: AsyncSession, store_id: int) -> str:
    return await GraphStoreCRUDService(db).reveal_password(store_id)


async def test_graph_store_connection(
    db: AsyncSession, store_id: int
) -> dict[str, Any]:
    return await GraphStoreCRUDService(db).test_connection(store_id)


# ─── 文件存储实例（/file-storages · 数据与扩展/数据存储）────────────────────


async def list_file_storages(
    db: AsyncSession, storage_type: str | None = None
) -> list[Any]:
    return await FileStorageCRUDService(db).list_all(storage_type=storage_type)


async def get_file_storage(db: AsyncSession, storage_id: int) -> Any | None:
    return await FileStorageCRUDService(db).get_by_id(storage_id)


async def create_file_storage(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await FileStorageCRUDService(db).create(data)


async def update_file_storage(
    db: AsyncSession, storage_id: int, data: dict[str, Any]
) -> Any | None:
    return await FileStorageCRUDService(db).update(storage_id, data)


async def toggle_file_storage(
    db: AsyncSession, storage_id: int, enabled: bool
) -> Any | None:
    return await FileStorageCRUDService(db).toggle_enable(storage_id, enabled)


async def soft_delete_file_storage(db: AsyncSession, storage_id: int) -> bool:
    return await FileStorageCRUDService(db).soft_delete(storage_id)


async def test_file_storage_connection(
    db: AsyncSession, storage_id: int
) -> dict[str, Any]:
    return await FileStorageCRUDService(db).test_connection(storage_id)


# ─── 解析引擎实例（/parsing-engines · 数据与扩展/扩展引擎）──────────────────


async def list_parsing_engines(
    db: AsyncSession, engine_type: str | None = None
) -> list[Any]:
    return await ParsingEngineCRUDService(db).list_all(engine_type=engine_type)


async def get_parsing_engine(db: AsyncSession, engine_id: int) -> Any | None:
    return await ParsingEngineCRUDService(db).get_by_id(engine_id)


async def create_parsing_engine(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await ParsingEngineCRUDService(db).create(data)


async def update_parsing_engine(
    db: AsyncSession, engine_id: int, data: dict[str, Any]
) -> Any | None:
    return await ParsingEngineCRUDService(db).update(engine_id, data)


async def toggle_parsing_engine(
    db: AsyncSession, engine_id: int, enabled: bool
) -> Any | None:
    return await ParsingEngineCRUDService(db).toggle_enable(engine_id, enabled)


async def soft_delete_parsing_engine(db: AsyncSession, engine_id: int) -> bool:
    return await ParsingEngineCRUDService(db).soft_delete(engine_id)


async def test_parsing_engine_connection(
    db: AsyncSession, engine_id: int
) -> dict[str, Any]:
    return await ParsingEngineCRUDService(db).test_connection(engine_id)


# ─── 联网检索配置（/web-search/configs）─────────────────────────────────────


async def list_web_search_configs(
    db: AsyncSession, provider: str | None = None
) -> list[Any]:
    return await WebSearchConfigCRUDService(db).list_all(provider=provider)


async def get_web_search_config(db: AsyncSession, config_id: int) -> Any | None:
    return await WebSearchConfigCRUDService(db).get_by_id(config_id)


async def create_web_search_config(db: AsyncSession, data: dict[str, Any]) -> Any:
    return await WebSearchConfigCRUDService(db).create(data)


async def update_web_search_config(
    db: AsyncSession, config_id: int, data: dict[str, Any]
) -> Any | None:
    return await WebSearchConfigCRUDService(db).update(config_id, data)


async def toggle_web_search_config(
    db: AsyncSession, config_id: int, enable: bool
) -> Any | None:
    return await WebSearchConfigCRUDService(db).toggle_enable(config_id, enable)


async def soft_delete_web_search_config(db: AsyncSession, config_id: int) -> bool:
    return await WebSearchConfigCRUDService(db).soft_delete(config_id)


# ─── 提示词（/prompts）──────────────────────────────────────────────────────


async def list_prompt_templates(db: AsyncSession, *args: Any, **kwargs: Any) -> Any:
    return await PromptTemplateManageService(db).list_templates(*args, **kwargs)


async def get_prompt_template(db: AsyncSession, template_id: int) -> Any | None:
    return await PromptTemplateManageService(db).get_template(template_id)


async def create_prompt_template(db: AsyncSession, data: Any) -> Any:
    return await PromptTemplateManageService(db).create_template(data)


async def update_prompt_template(
    db: AsyncSession, template_id: int, data: Any
) -> Any | None:
    return await PromptTemplateManageService(db).update_template(template_id, data)


async def toggle_prompt_template(
    db: AsyncSession, template_id: int, is_enabled: bool
) -> Any | None:
    return await PromptTemplateManageService(db).toggle_template(
        template_id, is_enabled
    )


async def delete_prompt_template(db: AsyncSession, template_id: int) -> bool:
    return await PromptTemplateManageService(db).delete_template(template_id)


async def optimize_prompt(db: AsyncSession, *args: Any, **kwargs: Any) -> Any:
    return await PromptOptimizeService(db).optimize(*args, **kwargs)


# ─── 向量库启动保障（server lifespan；幂等）─────────────────────────────────


async def ensure_builtin_vector_database(
    session: Any, *, pgvector_available: bool
) -> None:
    """内置默认向量库（PostgreSQL/pgvector）配置行保障。"""
    await _ensure_builtin_vector_database(
        session, pgvector_available=pgvector_available
    )


async def probe_and_ensure_pgvector(session: Any) -> tuple[bool, str]:
    """pgvector 扩展探测 + 内置库保障（返回 (可用, 说明)）。"""
    return await _probe_and_ensure_pgvector(session)


# ─── 数据与扩展启动保障（server lifespan；幂等）─────────────────────────────


async def ensure_builtin_file_storage(session: Any) -> bool:
    """内置文件存储实例（本地磁盘）保障。"""
    return await _ensure_builtin_file_storage(session)


async def ensure_builtin_parsing_engines(session: Any) -> int:
    """内置解析引擎（本地 loader 注册表）目录灌入；返回新增/修复行数。"""
    return await _ensure_builtin_parsing_engines(session)


# 门面对象：模块自身（消费方 ``ai_config_api.xxx`` 属性访问与模块函数同源，避免重复维护清单）
import sys as _sys

ai_config_api = _sys.modules[__name__]

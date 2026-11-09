"""qa 域门面（跨域与 server 访问本域的唯一入口）。

架构约定（tests/architecture 强制）：域间互引与 server 只准 import
``foundation.domains.qa.api`` + ``foundation.contracts``；本模块聚合：

- 公开操作：服务公开方法的一行委托门面（``qa_api.xxx(db, ...)``，签名等价）；
- 契约视图：server 路由签名所需的 schema / 模型 / 常量再导出；
- 事件接线：``register_event_handlers(bus)``（订阅关系见 ``qa.events``）。

本域 services 的既有实现不变；新增跨域操作先在这里挂门面再使用。
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.events import register_event_handlers  # noqa: F401
from foundation.domains.qa.models.chat_session import ChatSession  # noqa: F401
from foundation.domains.qa.models.qa_config_defaults import (  # noqa: F401
    QAConfigDefaults,
)
from foundation.domains.qa.models.qa_preset import QaPreset  # noqa: F401
from foundation.domains.qa.schemas.retrieval_mode import (  # noqa: F401
    MODE_PATH_SETS,
    RetrievalMode,
    mode_availability,
)
from foundation.domains.qa.schemas.workspace.answer import (  # noqa: F401
    QaAnswerRequest,
    QaAnswerResult,
)
from foundation.domains.qa.schemas.workspace.config import (  # noqa: F401
    QaConfig,
    RetrievalModes,
    RetrievalPreset,
    UpdateQAConfigRequest,
)
from foundation.domains.qa.schemas.workspace.flow import (  # noqa: F401
    QaFlowResponse,
)
from foundation.domains.qa.schemas.workspace.preset import (  # noqa: F401
    Preset,
    PresetCreate,
    PresetPatch,
    PresetUpdate,
)
from foundation.domains.qa.schemas.workspace.session import (  # noqa: F401
    Session,
    SessionCreate,
    SessionDetail,
    SessionUpdate,
)
from foundation.domains.qa.services.chat_session_service import (
    ChatSessionService,
    session_view,  # noqa: F401
)
from foundation.domains.qa.services.qa_answer_service import (
    ensure_session as _ensure_session,
)
from foundation.domains.qa.services.qa_answer_service import (
    resolve_answer_target as _resolve_answer_target,
)
from foundation.domains.qa.services.qa_answer_service import (
    run_json_answer as _run_json_answer,
)
from foundation.domains.qa.services.qa_answer_service import (
    stream_answer_events as _stream_answer_events,
)
from foundation.domains.qa.services.qa_config_defaults_service import (
    QAConfigDefaultsService,
)
from foundation.domains.qa.services.qa_config_presets import list_retrieval_presets
from foundation.domains.qa.services.qa_config_resolver import (
    invalidate_qa_config_cache,
)
from foundation.domains.qa.services.qa_flow_service import (
    build_qa_flow as _build_qa_flow,
)
from foundation.domains.qa.services.qa_presets_service import QaPresetsService
from foundation.domains.qa.services.qa_workspace_errors import (  # noqa: F401
    QaConfigMissingError,
    QaInvalidRequestError,
    QaNotFoundError,
    QaSystemPresetReadonlyError,
)
from foundation.domains.qa.services.retrieval.search_service import (  # noqa: F401
    ConfigLoadStrictError,
    create_embed_fn,
)

# ─── 问答主链（POST /qa/answers）────────────────────────────────────────────


async def resolve_answer_target(db: AsyncSession, payload: Any) -> Any:
    """解析回答目标（LLM/嵌入/重排配置 + 知识库集合）。"""
    return await _resolve_answer_target(db, payload)


async def ensure_session(db: AsyncSession, payload: Any) -> tuple[int, bool]:
    """确保会话存在，返回 (session_id, created)。"""
    return await _ensure_session(db, payload)


async def run_json_answer(payload: Any, target: Any, session_id: int, db: AsyncSession) -> Any:
    """JSON 形态问答（内部走 stream 汇聚）。"""
    return await _run_json_answer(payload, target, session_id, db)


def stream_answer_events(
    request: Any, payload: Any, target: Any, session_id: int, db: AsyncSession
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """SSE 五事件流（progress*/delta*/usage?/done|error）。"""
    return _stream_answer_events(request, payload, target, session_id, db)


# ─── 编排配置（/qa/config）──────────────────────────────────────────────────


async def get_active_config(db: AsyncSession) -> dict[str, Any] | None:
    """取激活的问答编排配置。"""
    return await QAConfigDefaultsService(db).get_active_config()


async def update_config(db: AsyncSession, update_data: dict[str, Any]) -> dict[str, Any] | None:
    """更新问答编排配置。"""
    return await QAConfigDefaultsService(db).update_config(update_data)


def invalidate_config_cache() -> None:
    """失效问答配置解析缓存（配置写路径后必须调用）。"""
    invalidate_qa_config_cache()


def retrieval_presets() -> list[dict[str, Any]]:
    """问答场景预设（旧只读接口保留兼容）。"""
    return list_retrieval_presets()


# ─── 问答模版（/qa/presets）─────────────────────────────────────────────────


async def list_presets(db: AsyncSession) -> list[dict[str, Any]]:
    return await QaPresetsService(db).list_presets()


async def create_preset(db: AsyncSession, payload: PresetCreate) -> dict[str, Any]:
    return await QaPresetsService(db).create_preset(payload)


async def get_preset(db: AsyncSession, preset_id: int) -> dict[str, Any]:
    return await QaPresetsService(db).get_preset(preset_id)


async def update_preset(
    db: AsyncSession, preset_id: int, payload: PresetUpdate
) -> dict[str, Any]:
    return await QaPresetsService(db).update_preset(preset_id, payload)


async def patch_preset(
    db: AsyncSession, preset_id: int, payload: PresetPatch
) -> dict[str, Any]:
    return await QaPresetsService(db).patch_preset(preset_id, payload)


async def delete_preset(db: AsyncSession, preset_id: int) -> None:
    await QaPresetsService(db).delete_preset(preset_id)


# ─── 问答流程预览（GET /qa/flow）────────────────────────────────────────────


async def build_qa_flow(db: AsyncSession, preset_id: int | None = None) -> dict[str, Any]:
    """当前生效/指定预设的问答流程拓扑（配置态只读预览）。"""
    return await _build_qa_flow(db, preset_id)


# ─── 会话（/qa/sessions）────────────────────────────────────────────────────


async def list_sessions(
    db: AsyncSession,
    *,
    offset: int = 0,
    limit: int = 20,
    order_by: list[Any] | None = None,
    pinned: bool | None = None,
) -> tuple[list[Any], int]:
    return await ChatSessionService(db).list_sessions(
        offset=offset, limit=limit, order_by=order_by, pinned=pinned
    )


async def create_session(db: AsyncSession, title: str | None = None) -> Any:
    return await ChatSessionService(db).create_session(title=title)


async def get_session_detail(db: AsyncSession, session_id: int) -> dict[str, Any] | None:
    return await ChatSessionService(db).get_session_detail(session_id)


async def update_session(
    db: AsyncSession,
    session_id: int,
    *,
    title: str | None = None,
    pinned: bool | None = None,
) -> Any:
    return await ChatSessionService(db).update_session(
        session_id, title=title, pinned=pinned
    )


async def delete_session(db: AsyncSession, session_id: int) -> bool:
    return await ChatSessionService(db).delete_session(session_id)


async def delete_session_message(
    db: AsyncSession, session_id: int, message_id: int
) -> int | None:
    """成对软删回答及其提问（重新生成语义）；None = 消息不存在/不是回答。"""
    return await ChatSessionService(db).delete_message_pair(session_id, message_id)


# 门面对象：模块自身（消费方 ``qa_api.xxx`` 属性访问与模块函数同源，避免重复维护清单）
import sys as _sys

qa_api = _sys.modules[__name__]

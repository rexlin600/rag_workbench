"""问答工作台目标契约 schema（G1 会话 / G5 模版 / 问答主链 / 编排配置）。

字段口径与 ``docs/frontend-redesign/api/openapi-draft.json`` tag=qa 的
schema 一一对应（snake_case 已对齐）；时间出参统一带时区 ISO8601 UTC（D8），
引用指针遵循 D6（图证据无对应 chunk / 无可比分时用 null，不伪造）。
"""

from foundation.domains.qa.schemas.workspace.answer import (
    QaAnswerRequest,
    QaAnswerResult,
    QaRuntimeOverrides,
)
from foundation.domains.qa.schemas.workspace.config import (
    OrchestrationFlow,
    QaConfig,
    RetrievalModeItem,
    RetrievalModes,
    RetrievalPreset,
    UpdateQAConfigRequest,
)
from foundation.domains.qa.schemas.workspace.preset import (
    Preset,
    PresetContextConfig,
    PresetCreate,
    PresetPatch,
    PresetRetrievalConfig,
    PresetUpdate,
)
from foundation.domains.qa.schemas.workspace.session import (
    ChatMessage,
    Citation,
    MessageUsage,
    Session,
    SessionCreate,
    SessionDetail,
    SessionUpdate,
)

__all__ = [
    "ChatMessage",
    "Citation",
    "MessageUsage",
    "OrchestrationFlow",
    "Preset",
    "PresetContextConfig",
    "PresetCreate",
    "PresetPatch",
    "PresetRetrievalConfig",
    "PresetUpdate",
    "QaAnswerRequest",
    "QaAnswerResult",
    "QaConfig",
    "QaRuntimeOverrides",
    "RetrievalModeItem",
    "RetrievalModes",
    "RetrievalPreset",
    "Session",
    "SessionCreate",
    "SessionDetail",
    "SessionUpdate",
    "UpdateQAConfigRequest",
]

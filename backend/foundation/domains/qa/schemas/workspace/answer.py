"""问答主链请求/响应 schema（POST /qa/answers；双内容类型见路由层声明）。"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from foundation.contracts.types import LibraryRef
from foundation.domains.qa.schemas.workspace.session import Citation, MessageUsage


class QaRuntimeOverrides(BaseModel):
    """D4 思考强度与模型运行时参数；服务端按模型能力校验。"""

    model_config = ConfigDict(extra="allow")

    reasoning_effort: Literal["minimal", "low", "medium", "high"] | None = Field(
        None,
        description="模型不支持该等级时返回 422，不静默降级",
    )
    temperature: float | None = Field(None, ge=0, le=2)
    top_p: float | None = Field(None, ge=0, le=1)


class QaAnswerRequest(BaseModel):
    """目标工作台问答请求。服务端按 preset_id 或当前模版解析知识库及检索配置。"""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=1, description="用户问题")
    session_id: int | None = Field(
        None, ge=1, description="已有会话 ID；省略时由服务端创建会话"
    )
    preset_id: int | None = Field(None, ge=1, description="所选模版 ID；省略时使用当前模版")
    libraries: list[LibraryRef] | None = Field(
        None,
        min_length=1,
        description="本次覆盖模版知识库（组合标识 provider/db/collection）；省略时用模版挂接或默认编排",
    )
    knowledge_base_ids: list[int] | None = Field(
        None,
        min_length=1,
        description="资源绑定改造：按逻辑知识库 ID 指定检索范围（每个知识库按自身绑定的"
        "运行时独立解析向量存储/图存储后并行召回）；与 libraries 二选一，同时提供时优先本字段",
    )
    model_key: str | None = Field(
        None, min_length=1, description="本次覆盖模版模型，格式 provider/model"
    )
    runtime_overrides: QaRuntimeOverrides | None = None
    force_rag: bool = Field(False, description="评测回放可强制 RAG 路径")
    retrieval_snapshot: dict[str, Any] | None = Field(
        None, description="评测回放固定的检索配置快照；普通会话省略"
    )
    attachment_file_ids: list[str] | None = Field(
        None, description="P1-01：复用 POST /pipeline/files/uploads 返回的 file_id"
    )


class QaAnswerResult(BaseModel):
    """非流式问答成功响应。"""

    model_config = ConfigDict(extra="forbid")

    answer_id: int = Field(..., description="与 ChatMessage.id 一致")
    session_id: int = Field(..., description="写入的会话 ID")
    answer: str = Field(..., description="助手回答正文")
    citations: list[Citation] = Field(default_factory=list)
    usage: MessageUsage | None = None
    reasoning: str | None = Field(None, description="可选思考过程")

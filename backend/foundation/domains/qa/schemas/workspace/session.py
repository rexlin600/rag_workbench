"""G1 会话/消息出参 schema（对齐 draft：Session / SessionCreate / SessionUpdate /
SessionDetail / ChatMessage / Citation）。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError


class MessageUsage(BaseModel):
    """消息 token 用量（draft ChatMessage.usage）。"""

    model_config = ConfigDict(extra="forbid")

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: int | None = None


class Citation(BaseModel):
    """引用指针（D6：必含 chunk_id/doc_id/stage/score；图证据无对应 chunk 或
    无可比检索分时用 null，不伪造 ID 或 0 分）。"""

    chunk_id: str | None = Field(None, description="引用切块 ID；图证据未对应切块时为 null")
    doc_id: str = Field(..., description="引用文档 ID")
    stage: Literal["hybrid", "vector", "local", "global", "graph"] = Field(
        ..., description="检索阶段：hybrid|vector|local|global|graph"
    )
    score: float | None = Field(None, description="无可比检索分时为 null；不伪造 0 分")
    index: int | None = Field(None, ge=1, description="可选展示序号；前端也可按列表顺序生成")
    document_name: str | None = None
    snippet: str | None = Field(None, description="可选命中分块片段；无正文时保留引用指针")
    preview: str | None = Field(None, description="前端展示用截断预览")


class ChatMessage(BaseModel):
    """会话内单条消息（D7：含引用指针，可选思考/用量/持久化状态）。"""

    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., description="消息 ID")
    role: Literal["user", "assistant"] = Field(..., description="消息角色")
    content: str = Field(..., description="消息正文（markdown）")
    citations: list[Citation] = Field(default_factory=list, description="引用指针列表")
    created_at: datetime = Field(..., description="消息时间（ISO8601 UTC，D8）")
    reasoning: str | None = Field(None, description="思考过程文本（reasoning_effort 产物）")
    usage: MessageUsage | None = None
    status: Literal["completed", "failed", "canceled"] = Field(
        "completed",
        description="会话持久化状态；canceled 保留部分内容",
    )


class Session(BaseModel):
    """会话（qa-chat 左栏 SessionList 行）。"""

    model_config = ConfigDict(extra="forbid")

    id: int
    title: str
    pinned: bool
    created_at: datetime
    updated_at: datetime
    message_count: int = Field(0, ge=0)


class SessionCreate(BaseModel):
    """创建会话请求体（title 可空，默认「新对话」）。"""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(None, max_length=200, description="标题可空，默认「新对话」")


class SessionUpdate(BaseModel):
    """部分更新会话请求体（N2：重命名 / 置顶）。"""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(None, max_length=200, description="新标题")
    pinned: bool | None = Field(None, description="置顶 / 取消置顶")

    @model_validator(mode="after")
    def _require_any_field(self) -> "SessionUpdate":
        if self.title is None and self.pinned is None:
            # PydanticCustomError：错误 ctx 保持可 JSON 序列化（统一错误体渲染）
            raise PydanticCustomError("missing_field", "至少提供 title 或 pinned 之一")
        return self


class SessionDetail(BaseModel):
    """会话详情 = Session + 完整消息历史（切换会话即拉取）。"""

    model_config = ConfigDict(extra="forbid")

    id: int
    title: str
    pinned: bool
    created_at: datetime
    updated_at: datetime
    message_count: int = Field(0, ge=0)
    messages: list[ChatMessage] = Field(default_factory=list, description="按时间升序的完整消息历史")

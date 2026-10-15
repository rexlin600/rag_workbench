"""提示词响应模型（对齐 openapi-draft：PromptView / PromptOptimizationResult）。

``credential_id`` 为契约预留位：ai_prompt_templates 无凭据列，恒为 null。
"""

from __future__ import annotations

from pydantic import BaseModel

from foundation.domains.ai_config.schemas.common import UtcDatetime
from foundation.domains.ai_config.schemas.req.prompt_template_req import (
    PromptTemplateCreate,
)


class PromptView(PromptTemplateCreate):
    """提示词模板出参（draft: PromptView = PromptTemplateCreate + 资源字段）。"""

    id: int
    credential_id: int | None = None
    created_at: UtcDatetime | None = None
    updated_at: UtcDatetime | None = None
    is_enabled: bool = True


class PromptPage(BaseModel):
    """提示词分页（draft: PromptPage）。"""

    items: list[PromptView]
    total: int
    page: int
    size: int


class PromptBatchResult(BaseModel):
    """批量操作结果（draft: PromptBatchResult）。"""

    affected_count: int
    message: str = ""


class PromptOptimizationResult(BaseModel):
    """优化结果（draft: PromptOptimizationResult）。"""

    scope: str
    original: str
    optimized: str
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None

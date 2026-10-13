"""提示词管理新契约请求模型（batch / status / optimize）。

对齐 openapi-draft：PromptBatchRequest / EnabledPatch / PromptOptimizeRequest。
创建/更新请求体沿用既有 ``PromptTemplateCreate``（与 draft 同形）。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PromptBatchRequest(BaseModel):
    """批量操作提示词（op=delete|toggle，合并旧 batch/delete + batch/toggle）。"""

    op: Literal["delete", "toggle"] = Field(..., description="批量操作类型")
    ids: list[int] = Field(..., min_length=1, description="模板 ID 清单")
    enabled: bool | None = Field(
        None, description="op=toggle 时的目标状态；缺省按 true 处理"
    )


class PromptStatusPatch(BaseModel):
    """状态更新请求体（draft: EnabledPatch）。"""

    enabled: bool = Field(..., description="是否启用")


class PromptOptimizeReq(BaseModel):
    """一键优化提示词请求（与旧路由 /prompt-templates/optimize 同形）。"""

    scope: Literal["system", "user"] = Field(..., description="待优化提示词作用域")
    content: str = Field(..., min_length=1, description="原始提示词内容")
    template_type: int | None = Field(
        None, ge=1, le=30, description="模板类型，用于提示 LLM 保留占位符"
    )
    language: int | None = Field(
        None, ge=1, le=3, description="语言：1=中文 2=英文 3=多语言"
    )
    description: str | None = Field(None, description="模板描述，作为优化背景信息")
    counterpart: str | None = Field(
        None, description="同模板下另一侧提示词，作为上下文以保持一致风格"
    )

"""问答流程预览：当前生效配置下的链路拓扑（配置态，只读）。

数据由 ``build_qa_flow`` 组装：步骤注册表 + flow_layout 布局引擎 + 配置解析链，
一次返回前端可直接渲染的 nodes/edges/groups。节点 data 结构与
``foundation.domains.qa.flow_layout.build_flow_data`` 对齐。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class QaFlowPresetBrief(BaseModel):
    """流程图对应的预设摘要（全局默认配置时为 None，前端按需展示）。"""

    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., description="预设 ID")
    name: str = Field(..., description="预设名称")
    enabled: bool = Field(..., description="是否启用")
    is_current: bool = Field(..., description="是否当前生效预设")
    description: str | None = Field(None, description="预设描述")


class QaFlowModeInfo(BaseModel):
    """检索模式解析结果（配置意图视角；执行时按知识库产物复核）。"""

    model_config = ConfigDict(extra="forbid")

    requested_mode: str = Field(..., description="配置声明的检索模式")
    effective_mode: str = Field(..., description="收缩后实际生效模式")
    mode_paths: list[str] = Field(..., description="生效路径集合")
    shrink_reasons: list[str] = Field(default_factory=list, description="收缩原因")
    note: str | None = Field(None, description="口径备注（如图路径可用性按库复核）")


class QaFlowResponse(BaseModel):
    """问答流程图完整载荷：VueFlow 同构 nodes/edges/groups + 执行计划。"""

    model_config = ConfigDict(extra="forbid")

    preset: QaFlowPresetBrief | None = Field(
        None, description="预设摘要；None = 未启用预设，走全局编排默认配置"
    )
    mode: QaFlowModeInfo = Field(..., description="检索模式解析结果")
    nodes: list[dict[str, Any]] = Field(..., description="流程节点（type=ragNode）")
    edges: list[dict[str, Any]] = Field(..., description="流程边（type=ragEdge）")
    groups: list[dict[str, Any]] = Field(..., description="阶段分组背景层（S1~S6）")
    plan: list[dict[str, Any]] = Field(
        ..., description="当前配置下的真实执行计划（与 SSE pipeline_plan 事件同源）"
    )

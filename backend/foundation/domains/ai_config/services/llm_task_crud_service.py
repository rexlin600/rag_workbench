"""任务模型 CRUD 服务（ai_llm_tasks，阶段 6a：三任务场景独立实体化）。

每 task_type（prompt_optimize / eval / graph_extract）仅一条未删除记录：
新增时类型已存在 → ``LLMTaskDuplicateTypeError``（路由层转 409 conflict）；
编辑即全量覆盖（task_type 不可改）。删除/停用后消费方（评测 Judge、图谱
抽取、提示词优化）按「未配置」语义回退。

引用校验：LLM 配置须存在且启用；提示词模板经 required_prompt_template_service
强校验存在 + 启用 + 类型匹配（eval→20 / graph_extract→19 / prompt_optimize→14）。
"""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.llm_task import (
    TASK_PROMPT_TEMPLATE_TYPES,
    TASK_TYPES,
    LLMTask,
)
from foundation.domains.ai_config.repository.llm_task import LLMTaskRepository
from foundation.domains.ai_config.services.required_prompt_template_service import (
    require_prompt_template,
)

logger = logging.getLogger(__name__)

# 场景中文名（校验报错与日志定位用）
TASK_TYPE_LABELS: dict[str, str] = {
    "prompt_optimize": "提示词优化",
    "eval": "评测 LLM ",
    "graph_extract": "图谱抽取 LLM ",
}


class LLMTaskDuplicateTypeError(ValueError):
    """同 task_type 的未删除记录已存在（每类型仅一条，路由层转 409）。"""


class LLMTaskCRUDService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = LLMTaskRepository(session)

    async def list_all(self, task_type: str | None = None) -> list[LLMTask]:
        rows = await self.repo.list_all()
        if task_type:
            rows = [row for row in rows if row.task_type == task_type]
        return rows

    async def get_by_id(self, task_id: int) -> LLMTask | None:
        return await self.repo.get_by_id(task_id)

    async def get_enabled_by_type(self, task_type: str) -> LLMTask | None:
        """取指定类型的启用任务行（消费方解析入口；无记录/停用均返回 None）。"""
        if task_type not in TASK_TYPES:
            return None
        row = (
            await self.session.execute(
                select(LLMTask).where(
                    LLMTask.task_type == task_type,
                    LLMTask.enabled.is_(True),
                    LLMTask.deleted_flag.is_(False),
                )
            )
        ).scalar_one_or_none()
        return row

    async def create(self, data: dict[str, Any]) -> LLMTask:
        task_type = self._validated_task_type(data.get("task_type"))
        params = self._validated_parameters(data.get("llm_parameters"))
        await self._ensure_type_free(task_type)
        await self._validate_refs(
            task_type,
            data.get("llm_config_id"),
            data.get("prompt_template_id"),
        )
        task = LLMTask(
            task_type=task_type,
            name=str(data.get("name") or TASK_TYPE_LABELS[task_type].strip()),
            description=data.get("description"),
            llm_config_id=int(data["llm_config_id"]),
            prompt_template_id=int(data["prompt_template_id"]),
            llm_parameters=params,
            enabled=bool(data.get("enabled", True)),
        )
        return await self.repo.add(task)

    async def update(self, task_id: int, data: dict[str, Any]) -> LLMTask | None:
        task = await self.repo.get_by_id(task_id)
        if not task:
            return None
        if data.get("task_type") and data["task_type"] != task.task_type:
            raise ValueError("任务类型不可修改；如需其他类型请新建任务")
        params = (
            self._validated_parameters(data.get("llm_parameters"))
            if data.get("llm_parameters") is not None
            else None
        )
        await self._validate_refs(
            task.task_type,
            data.get("llm_config_id", task.llm_config_id),
            data.get("prompt_template_id", task.prompt_template_id),
        )
        updates = {
            key: value
            for key, value in data.items()
            if key
            in ("name", "description", "llm_config_id", "prompt_template_id", "enabled")
        }
        for key, value in updates.items():
            setattr(task, key, value)
        if params is not None:
            task.llm_parameters = params
        return await self.repo.save(task)

    async def soft_delete(self, task_id: int) -> bool:
        task = await self.repo.get_by_id(task_id)
        if not task:
            return False
        return await self.repo.soft_delete(task)

    # ------------------------------------------------------------------ 校验
    @staticmethod
    def _validated_task_type(task_type: Any) -> str:
        normalized = str(task_type or "").strip()
        if normalized not in TASK_TYPES:
            raise ValueError(
                f"不支持的任务类型: {normalized or '(空)'}，仅支持 "
                + " / ".join(TASK_TYPES)
            )
        return normalized

    @staticmethod
    def _validated_parameters(params: Any) -> dict[str, Any]:
        if params is None:
            return {}
        if not isinstance(params, dict):
            raise ValueError("llm_parameters 必须是对象（JSON object）")
        return dict(params)

    async def _ensure_type_free(self, task_type: str) -> None:
        exists = await self.repo.exists(LLMTask.task_type == task_type)
        if exists:
            raise LLMTaskDuplicateTypeError(
                f"任务类型 {task_type} 已存在配置（每类型仅一条记录），请直接编辑既有任务"
            )

    async def _validate_refs(
        self, task_type: str, llm_config_id: Any, prompt_template_id: Any
    ) -> None:
        label = TASK_TYPE_LABELS[task_type]
        if not llm_config_id:
            raise ValueError(f"{label.strip()}必须选择 LLM 配置")
        llm = (
            await self.session.execute(
                select(LLMConfig).where(
                    LLMConfig.id == int(llm_config_id),
                    LLMConfig.deleted_flag.is_(False),
                )
            )
        ).scalar_one_or_none()
        if not llm:
            raise ValueError(f"未找到或未启用{label}配置")
        if not llm.is_enabled:
            raise ValueError(f"未找到或未启用{label}配置")
        if not prompt_template_id:
            raise ValueError(f"{label.strip()}必须选择提示词模板")
        await require_prompt_template(
            self.session,
            template_id=int(prompt_template_id),
            expected_type=TASK_PROMPT_TEMPLATE_TYPES[task_type],
            scene_name=label,
        )

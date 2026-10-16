"""任务模型（ai_llm_tasks）仓库。"""

from __future__ import annotations

from foundation.domains.ai_config.models.llm_task import LLMTask
from foundation.domains.ai_config.repository.base import BaseRepository


class LLMTaskRepository(BaseRepository[LLMTask]):
    model = LLMTask

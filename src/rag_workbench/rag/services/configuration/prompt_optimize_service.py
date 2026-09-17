"""提示词优化服务。

优化行为完全由 fast_llm_config.prompt_optimize 中紧邻的
LLM、参数与 14 类模板驱动；服务层只保留机器契约校验。
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.engine.llm.runnable import LLMRunnable
from rag_workbench.engine.llm.types import build_messages
from rag_workbench.rag.services.configuration.llm_config_service import LLMConfigService
from rag_workbench.rag.services.configuration.qa_config_defaults_service import (
    QAConfigDefaultsService,
)
from rag_workbench.rag.services.configuration.required_prompt_template_service import (
    render_required_template,
    require_prompt_template,
)
from rag_workbench.utils.template_params import TEMPLATE_TYPE_SPECS

logger = logging.getLogger(__name__)

_PH_RE = re.compile(r"\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}")
_ALLOWED_SCOPES = frozenset({"system", "user"})


def _extract_placeholders(text: str) -> set[str]:
    return set(_PH_RE.findall(text or ""))


def _count_placeholders(text: str) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for name in _PH_RE.findall(text or ""):
        counts[name] = counts.get(name, 0) + 1
    return counts


class PromptOptimizeService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def optimize(
        self,
        *,
        scope: str,
        content: str,
        template_type: Optional[int] = None,
        language: Optional[int] = None,
        description: Optional[str] = None,
        counterpart: Optional[str] = None,
    ) -> Dict[str, Any]:
        if scope not in _ALLOWED_SCOPES:
            raise ValueError(f"scope 仅支持 system | user，收到 {scope!r}")
        if not (content or "").strip():
            raise ValueError("待优化提示词内容不能为空")

        active = await QAConfigDefaultsService(self.session).get_active_config()
        if not active:
            raise ValueError("未找到激活的问答默认配置")
        scene = ((active.get("fast_llm_config") or {}).get("prompt_optimize") or {})
        llm_config_id = scene.get("llm_config_id")
        if not llm_config_id:
            raise ValueError("提示词优化模型未配置")

        llm_config = await LLMConfigService(self.session).get_by_id(int(llm_config_id))
        if llm_config is None:
            raise ValueError("提示词优化模型不存在或未启用")
        prompt_template = await require_prompt_template(
            self.session,
            template_id=scene.get("prompt_template_id"),
            expected_type=14,
            scene_name="提示词优化",
        )

        target_spec = TEMPLATE_TYPE_SPECS.get(template_type or -1)
        target_variables = target_spec.param_names() if target_spec else []
        user_prompt = render_required_template(
            prompt_template,
            content=content.strip(),
            scope=scope,
            counterpart=(counterpart or "").strip(),
            template_type=str(template_type or ""),
            template_variables=json.dumps(target_variables, ensure_ascii=False),
            language=str(language or ""),
            description=(description or "").strip(),
        )
        messages = build_messages(prompt_template.system_prompt or "", user_prompt)
        runtime_params = dict(scene.get("llm_parameters") or {})

        logger.info(
            "[提示词优化] 状态=调用开始 scope=%s 提供方=%s 模型=%s template_type=%s",
            scope,
            llm_config.provider,
            llm_config.model_name,
            template_type,
        )
        response = await LLMRunnable(
            llm_config,
            runtime_params=runtime_params,
        ).ainvoke(messages)
        optimized = (getattr(response, "content", None) or "").strip()
        if not optimized:
            raise ValueError("提示词优化模型返回空内容")

        original_placeholders = _extract_placeholders(content)
        optimized_placeholders = _extract_placeholders(optimized)
        if scope == "system":
            if optimized_placeholders:
                raise ValueError("系统提示词不允许包含变量占位符")
        else:
            if optimized_placeholders != original_placeholders:
                raise ValueError("优化结果的变量占位符与原内容不一致")
            duplicates = [
                name for name, count in _count_placeholders(optimized).items() if count != 1
            ]
            if duplicates:
                raise ValueError("优化结果存在重复变量占位符")

        return {
            "scope": scope,
            "original": content,
            "optimized": optimized,
            "provider": llm_config.provider,
            "model": llm_config.model_name,
            "input_tokens": getattr(response, "input_tokens", None),
            "output_tokens": getattr(response, "output_tokens", None),
        }

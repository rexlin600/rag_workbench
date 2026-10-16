"""graph_global 双层关键词抽取（轻图内核，ll/hl 双层语义）。

查询期一次 LLM 调用抽取两组检索关键词：
- ll_keywords（低层/实体级）：具体实体与细节锚点（人物/机构/事件/数值），
  供实体向量路精确命中图内实体；
- hl_keywords（高层/主题级）：宏观概念/主题/关系类型，供关系向量路命中
  图内关系描述（社区摘要退位后的全局召回面）。

经 graph_llm_cache（scene=graph_keywords）幂等缓存——同问句重查零成本。
LLM 失败/输出缺组 fail-open 返回空 dict，由调用方降级（回退问句原文
向量召回或回退 hybrid）。
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any

from foundation.domains.graph.services.build.extract import parse_llm_json

logger = logging.getLogger(__name__)

SCENE = "graph_keywords"

_MAX_KEYWORDS_PER_LEVEL = 6

DEFAULT_KEYWORD_EXTRACT_SYSTEM = (
    "你是知识图谱检索关键词分析器。给定用户问题，抽取两组检索关键词：\n"
    "1. ll_keywords（实体级）：问题中的具体实体与细节锚点——人物、组织、地点、"
    "事件、产品、数值、时间等，用于精确命中知识图谱中的实体。\n"
    "2. hl_keywords（主题级）：问题关注的宏观概念、主题与关系类型——如行业趋势、"
    "影响与因果、比较与关联等，用于命中图谱中的关系与主题描述。\n"
    "要求：每组 2~6 个关键词；只提取问题中实际出现或直接指代的内容，不虚构实体；"
    "关键词保持问题原词，不翻译不改写。\n"
    "输出且仅输出一个合法 JSON 对象："
    '{"ll_keywords": ["...", "..."], "hl_keywords": ["...", "..."]}，'
    "不附加任何解释或代码块标记。"
)
DEFAULT_KEYWORD_EXTRACT_USER = "用户问题：{{question}}\n\n抽取两组检索关键词。"


def _normalize_keywords(raw: Any) -> list[str]:
    """字符串/列表归一为去空去重的关键词列表，上限 6 个。"""
    if isinstance(raw, str):
        items = [p.strip() for p in raw.replace("，", ",").replace("、", ",").split(",")]
    elif isinstance(raw, (list, tuple)):
        items = [str(p).strip() for p in raw]
    else:
        items = []
    out: list[str] = []
    for item in items:
        if item and item not in out:
            out.append(item)
    return out[:_MAX_KEYWORDS_PER_LEVEL]


class GraphKeywordService:
    """查询期双层关键词抽取（graph_global 路径入口）；失败 fail-open。"""

    def __init__(
        self,
        llm_config: Any,
        llm_parameters: dict[str, Any] | None = None,
        template_system: str | None = None,
        template_user: str | None = None,
        cache: Any = None,
    ):
        self.llm_config = llm_config
        self.llm_parameters = dict(llm_parameters or {})
        self.template_system = template_system or DEFAULT_KEYWORD_EXTRACT_SYSTEM
        self.template_user = template_user or DEFAULT_KEYWORD_EXTRACT_USER
        self.cache = cache
        self.model_identity = (
            f"{getattr(llm_config, 'provider', '')}/{getattr(llm_config, 'model_name', '')}"
        )

    def render_prompts(self, query_text: str) -> tuple[str, str]:
        from foundation.utils.template_params import render_template

        system = render_template(22, self.template_system, question=query_text)
        user = render_template(22, self.template_user, question=query_text)
        return system, user

    async def extract(self, query_text: str) -> dict[str, list[str]]:
        """抽取 {"ll_keywords", "hl_keywords"}；任何失败返回空 dict（fail-open）。"""
        text = (query_text or "").strip()
        if not text:
            return {}
        system, user = self.render_prompts(text)
        prompt_text = system + "\n" + user
        if self.cache is not None:
            cached = await self.cache.get(SCENE, self.model_identity, prompt_text)
            if cached is not None:
                return {
                    "ll_keywords": _normalize_keywords(cached.get("ll_keywords")),
                    "hl_keywords": _normalize_keywords(cached.get("hl_keywords")),
                }

        from foundation.engine.provider.adapters.llm.factory import (
            split_runtime_overrides,
        )
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable

        defaults, provider_extra, extra_headers = split_runtime_overrides(self.llm_parameters)
        defaults = {**defaults, "response_format": {"type": "json_object"}}
        runtime_overrides: dict[str, Any] = {"default_parameters": defaults}
        if provider_extra:
            runtime_overrides["provider_extra"] = provider_extra
        if extra_headers:
            runtime_overrides["extra_headers"] = extra_headers
        runnable = LLMRunnable(
            self.llm_config, fresh_model=True, runtime_params=runtime_overrides
        )
        try:
            response = await runnable.ainvoke([
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ])
        except Exception as e:  # fail-open：瞬时错误/审查拒绝不阻塞检索
            logger.warning("[图谱关键词] LLM 调用失败已降级 错误=%s", str(e)[:120])
            return {}
        try:
            data = parse_llm_json(response.content)
        except ValueError as e:
            logger.warning("[图谱关键词] 输出非 JSON 已降级 错误=%s", str(e)[:120])
            return {}
        result = {
            "ll_keywords": _normalize_keywords(data.get("ll_keywords")),
            "hl_keywords": _normalize_keywords(data.get("hl_keywords")),
        }
        if not result["ll_keywords"] and not result["hl_keywords"]:
            logger.warning("[图谱关键词] 输出两组关键词均为空 question=%s", text[:80])
            return {}
        if self.cache is not None:
            await self.cache.put(
                SCENE,
                self.model_identity,
                prompt_text,
                result,
                content_hash=hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()[:32],
            )
        return result


async def resolve_graph_keywords_config(
    session,
    *,
    llm_config_id: int | None = None,
    template_id: int | None = None,
) -> dict[str, Any]:
    """解析关键词抽取场景配置：任务/请求参数 > fast_llm_config.graph_keywords >
    graph_extract 任务行（模型回退）> 内置默认。返回 {llm_record, template, llm_parameters}。
    """
    from sqlalchemy import select

    from foundation.domains.ai_config.models.llm_config import LLMConfig
    from foundation.domains.ai_config.models.llm_task import LLMTask
    from foundation.domains.ai_config.models.prompt_template import PromptTemplate
    from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
    from foundation.domains.qa.schemas.dto.qa_config_sections_dto import (
        GraphKeywordsLLMConfig,
    )

    config = (
        await session.execute(
            select(QAConfigDefaults)
            .where(
                QAConfigDefaults.deleted_flag == False,
                QAConfigDefaults.is_active == True,
            )
            .order_by(QAConfigDefaults.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    fast = (config.fast_llm_config or {}) if config else {}
    try:
        scene = GraphKeywordsLLMConfig.model_validate(fast.get("graph_keywords") or {})
    except Exception:
        scene = GraphKeywordsLLMConfig()
    # 图谱抽取任务行（ai_llm_tasks.graph_extract）：关键词模型缺省时共用抽取 LLM
    extract_scene = (
        await session.execute(
            select(LLMTask).where(
                LLMTask.task_type == "graph_extract",
                LLMTask.enabled.is_(True),
                LLMTask.deleted_flag.is_(False),
            )
        )
    ).scalar_one_or_none()

    eff_llm_id = llm_config_id or scene.llm_config_id or (
        extract_scene.llm_config_id if extract_scene else None
    )
    eff_template_id = template_id or scene.prompt_template_id
    llm_parameters = dict(scene.llm_parameters or {}) or (
        dict(extract_scene.llm_parameters or {}) if extract_scene else {}
    )

    llm_record = None
    if eff_llm_id:
        llm_record = (
            await session.execute(
                select(LLMConfig).where(
                    LLMConfig.id == eff_llm_id,
                    LLMConfig.deleted_flag == False,
                )
            )
        ).scalar_one_or_none()
    template = None
    if eff_template_id:
        template = (
            await session.execute(
                select(PromptTemplate).where(
                    PromptTemplate.id == eff_template_id,
                    PromptTemplate.deleted_flag == False,
                )
            )
        ).scalar_one_or_none()
    return {
        "llm_record": llm_record,
        "template": template,
        "llm_parameters": llm_parameters,
    }

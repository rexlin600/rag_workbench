"""社区多级摘要（G3，对齐 MS GraphRAG community reports 的简化口径）。

MS 为每个社区生成结构化 report（title/summary/findings）；本实现面向
「摘要向量检索」的 global 路径，收敛为 {title, summary} 两字段——摘要
即向量化的正文，title 用于展示与引用。提示词走 cfg_prompt_template
type 21（配置化），LLM 结果经 rag_llm_cache（scene=graph_summary）幂等
缓存，社区 id 与成员清单进提示词 → 同构图重跑零成本。
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rag_workbench.engine.graph.models import Community, Entity, Relation
from rag_workbench.rag.services.graph.graph_extract_service import parse_llm_json

logger = logging.getLogger(__name__)

SCENE = "graph_summary"

# 实体/关系清单的 token 配额（社区过大时按度数截断，防提示词爆炸）
_MAX_ENTITY_ROWS = 60
_MAX_RELATION_ROWS = 80
_MAX_DESC_CHARS = 80

DEFAULT_COMMUNITY_SUMMARY_SYSTEM = (
    "你是知识图谱社区分析师。给定一个社区（一组紧密关联的实体及其内部关系），"
    "请生成该社区的标题与综合摘要，供宏观/全局性问题检索使用。\n"
    "要求：\n"
    "1. 标题：一句话概括社区主题（≤20 字，不含引号）。\n"
    "2. 摘要：150~300 字中文；概述社区主题、关键实体（点名最重要 3~8 个）、"
    "它们之间的相互作用与整体意义；只依据给定清单，不推测、不引入外部知识。\n"
    "3. 输出且仅输出一个合法 JSON 对象：{\"title\": \"...\", \"summary\": \"...\"}，"
    "不附加任何解释或代码块标记。"
)
DEFAULT_COMMUNITY_SUMMARY_USER = (
    "社区 ID：{{community_id}}（第 {{community_level}} 层，成员 {{community_size}} 个实体）\n\n"
    "社区成员实体：\n{{community_entities}}\n\n"
    "社区内部关系：\n{{community_relations}}\n\n"
    "生成该社区的标题与综合摘要。"
)


def build_community_context(
    community: Community,
    member_entities: Sequence[Entity],
    internal_relations: Sequence[Relation],
) -> Tuple[str, str]:
    """组装 (entities_block, relations_block)：实体按度数降序截断。"""
    degree: Dict[str, int] = {}
    for rel in internal_relations:
        degree[rel.from_entity_id] = degree.get(rel.from_entity_id, 0) + 1
        degree[rel.to_entity_id] = degree.get(rel.to_entity_id, 0) + 1

    ranked = sorted(
        member_entities,
        key=lambda e: (-degree.get(e.id, 0), e.name),
    )[:_MAX_ENTITY_ROWS]
    entity_lines = []
    for ent in ranked:
        desc = str((ent.props or {}).get("description") or "").strip()
        if len(desc) > _MAX_DESC_CHARS:
            desc = desc[:_MAX_DESC_CHARS] + "…"
        line = f"{ent.name}（{ent.type or '未知'}）"
        if desc:
            line += f"：{desc}"
        entity_lines.append(line)

    member_ids = {e.id for e in member_entities}
    relation_lines = []
    for rel in internal_relations[:_MAX_RELATION_ROWS]:
        if rel.from_entity_id not in member_ids and rel.to_entity_id not in member_ids:
            continue
        relation_lines.append(f"{rel.from_entity_id} -[{rel.type}]-> {rel.to_entity_id}")

    return (
        "\n".join(entity_lines) or "（无成员实体）",
        "\n".join(relation_lines) or "（无内部关系）",
    )


class CommunitySummaryService:
    """逐社区生成摘要（构建期调用）；并发由调用方（构建编排）控制。"""

    def __init__(
        self,
        llm_config: Any,
        llm_parameters: Optional[Dict[str, Any]] = None,
        template_system: Optional[str] = None,
        template_user: Optional[str] = None,
        cache: Any = None,
    ):
        self.llm_config = llm_config
        self.llm_parameters = dict(llm_parameters or {})
        self.template_system = template_system or DEFAULT_COMMUNITY_SUMMARY_SYSTEM
        self.template_user = template_user or DEFAULT_COMMUNITY_SUMMARY_USER
        self.cache = cache
        self.model_identity = (
            f"{getattr(llm_config, 'provider', '')}/{getattr(llm_config, 'model_name', '')}"
        )

    def render_prompts(
        self,
        community: Community,
        member_entities: Sequence[Entity],
        internal_relations: Sequence[Relation],
    ) -> Tuple[str, str]:
        from rag_workbench.utils.template_params import render_template

        entities_block, relations_block = build_community_context(
            community, member_entities, internal_relations
        )
        kwargs = dict(
            community_id=community.id,
            community_level=str(community.level),
            community_size=str(len(community.entity_ids)),
            community_entities=entities_block,
            community_relations=relations_block,
        )
        system = render_template(21, self.template_system, **kwargs)
        user = render_template(21, self.template_user, **kwargs)
        return system, user

    async def summarize(
        self,
        community: Community,
        member_entities: Sequence[Entity],
        internal_relations: Sequence[Relation],
    ) -> Dict[str, str]:
        """生成 {"title", "summary"}；LLM 失败返回空 dict（构建侧记失败不阻塞）。"""
        system, user = self.render_prompts(community, member_entities, internal_relations)
        prompt_text = system + "\n" + user
        if self.cache is not None:
            cached = await self.cache.get(SCENE, self.model_identity, prompt_text)
            if cached is not None:
                return {
                    "title": str(cached.get("title") or ""),
                    "summary": str(cached.get("summary") or ""),
                }

        from rag_workbench.engine.llm.factory import split_runtime_overrides
        from rag_workbench.engine.llm.runnable import LLMRunnable

        defaults, provider_extra, extra_headers = split_runtime_overrides(self.llm_parameters)
        defaults = {**defaults, "response_format": {"type": "json_object"}}
        runtime_overrides: Dict[str, Any] = {"default_parameters": defaults}
        if provider_extra:
            runtime_overrides["provider_extra"] = provider_extra
        if extra_headers:
            runtime_overrides["extra_headers"] = extra_headers
        runnable = LLMRunnable(
            self.llm_config, fresh_model=True, runtime_params=runtime_overrides
        )
        response = await runnable.ainvoke([
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ])
        data = parse_llm_json(response.content)
        result = {
            "title": str(data.get("title") or "").strip()[:100],
            "summary": str(data.get("summary") or "").strip(),
        }
        if not result["summary"]:
            logger.warning("[社区摘要] 输出缺 summary community=%s", community.id)
            return {"title": "", "summary": ""}
        if self.cache is not None:
            await self.cache.put(
                SCENE,
                self.model_identity,
                prompt_text,
                result,
                source_refs=[
                    {"doc_id": f"community:{community.id}", "chunk_id": ""}
                ],
                content_hash=hashlib.sha256(
                    prompt_text.encode("utf-8")
                ).hexdigest()[:32],
            )
        return result


async def resolve_graph_summary_config(
    session,
    *,
    llm_config_id: Optional[int] = None,
    template_id: Optional[int] = None,
) -> Dict[str, Any]:
    """解析社区摘要场景配置：任务参数 > fast_llm_config.graph_summary >
    graph_extract（模型回退）> 内置默认。返回 {llm_record, template, llm_parameters}。
    """
    from sqlalchemy import select

    from rag_workbench.models.llm_config import LLMConfig
    from rag_workbench.rag.models.prompt_template import PromptTemplate
    from rag_workbench.rag.models.qa_config_defaults import QAConfigDefaults
    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
        GraphExtractLLMConfig,
        GraphSummaryLLMConfig,
    )

    config = (
        await session.execute(
            select(QAConfigDefaults)
            .where(
                QAConfigDefaults.deleted_flag == False,  # noqa: E712
                QAConfigDefaults.is_active == True,  # noqa: E712
            )
            .order_by(QAConfigDefaults.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    fast = (config.fast_llm_config or {}) if config else {}
    try:
        scene = GraphSummaryLLMConfig.model_validate(fast.get("graph_summary") or {})
    except Exception:
        scene = GraphSummaryLLMConfig()
    try:
        extract_scene = GraphExtractLLMConfig.model_validate(fast.get("graph_extract") or {})
    except Exception:
        extract_scene = GraphExtractLLMConfig()

    eff_llm_id = llm_config_id or scene.llm_config_id or extract_scene.llm_config_id
    eff_template_id = template_id or scene.prompt_template_id
    llm_parameters = dict(scene.llm_parameters or {}) or dict(extract_scene.llm_parameters or {})

    llm_record = None
    if eff_llm_id:
        llm_record = (
            await session.execute(
                select(LLMConfig).where(
                    LLMConfig.id == eff_llm_id,
                    LLMConfig.deleted_flag == False,  # noqa: E712
                )
            )
        ).scalar_one_or_none()
    template = None
    if eff_template_id:
        template = (
            await session.execute(
                select(PromptTemplate).where(
                    PromptTemplate.id == eff_template_id,
                    PromptTemplate.deleted_flag == False,  # noqa: E712
                )
            )
        ).scalar_one_or_none()
    return {
        "llm_record": llm_record,
        "template": template,
        "llm_parameters": llm_parameters,
    }

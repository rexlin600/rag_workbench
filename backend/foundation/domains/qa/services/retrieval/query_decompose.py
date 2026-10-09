"""查询分解（全局聚合题多轮检索）——聚合问句拆子查询，各跑一路稠密召回。

定位：收口 hybrid 全局聚合 CR 缺口（全局题集 CR 0.716，run 146）。聚合类
问题（「围绕 X 主要涉及哪些…」）的答案散布在多篇文档中，单查询稠密召回
被「最像问句」的少数块占满；分解为子查询（按主题/方面/时间等轴）多路
召回后加权 RRF 融合，扩大证据覆盖面。

触发与治理：
- 触发 = ``query_decompose.enabled`` 且问句命中聚合模式（与规划器路由的
  宏观词表同源，术语不漂移）；
- 分解是可选增益场景：LLM 失败/模板缺失/输出不合约 → fail-open 回退
  单查询检索，不阻塞主链；
- LLM 复用查询重写场景（rewrite_scene）的模型与参数；提示词模板类型 7
  （查询分解，参数 {{question}}），库表配置驱动。
"""
from __future__ import annotations

import json
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from foundation.domains.ai_config.services.required_prompt_template_service import (
    render_required_template,
)
from foundation.domains.qa.services.retrieval.mode_router import is_macro_question

logger = logging.getLogger(__name__)

# 分解输出契约：JSON 对象 {"sub_queries": ["…", …]}
_MAX_PARSE_DEPTH_GUARD = 20_000  # 输出长度护栏（防 LLM 失控长输出）


def is_aggregation_query(question: str) -> bool:
    """聚合类问句判定（触发分解）：与规划器路由的宏观词表同源。"""
    return is_macro_question(question or "")


def parse_sub_queries(
    raw: str,
    *,
    max_sub_queries: int,
    max_query_chars: int,
    question: str = "",
) -> List[str]:
    """解析并校验分解输出：JSON 对象 ``{"sub_queries": [...]}``。

    校验规则：非空字符串、去首尾空白、与原问句不同（防复述占席）、
    去重（保序）、单条超长截断；**有效子查询 < 2 条视为无效**（分解的
    意义在多路，单条不如不分解）。
    """
    text = (raw or "").strip()[:_MAX_PARSE_DEPTH_GUARD]
    try:
        value = json.loads(text)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("查询分解输出不是有效 JSON") from exc
    if not isinstance(value, dict) or "sub_queries" not in value:
        raise ValueError('查询分解输出必须是含 "sub_queries" 键的 JSON 对象')
    items = value["sub_queries"]
    if not isinstance(items, list) or not all(isinstance(s, str) for s in items):
        raise ValueError("sub_queries 必须是字符串数组")

    seen: set = set()
    valid: List[str] = []
    for item in items:
        sub = item.strip()
        if not sub or sub == (question or "").strip():
            continue
        if len(sub) > max_query_chars:
            sub = sub[:max_query_chars].rstrip() + "…"
        if sub in seen:
            continue
        seen.add(sub)
        valid.append(sub)
        if len(valid) >= max_sub_queries:
            break
    if len(valid) < 2:
        raise ValueError(f"有效子查询不足 2 条（{len(valid)}），回退单查询")
    return valid


async def decompose_query(
    question: str,
    *,
    llm: Any,
    llm_parameters: Optional[Dict[str, Any]],
    template: Any,
    max_sub_queries: int,
    max_query_chars: int,
    call_llm: Callable[..., Awaitable[Any]],
) -> Tuple[List[str], Dict[str, Any]]:
    """执行分解：模板渲染 → LLM 调用 → 契约解析。

    Args:
        llm: rewrite 场景 LLM 运行时配置（日志透出用）。
        llm_parameters: 场景参数（透传 call_llm）。
        template: 类型 7 提示词模板（PromptTemplateRuntime）。
        call_llm: 异步调用闭包 ``(system, user, llm, params, purpose) -> 响应``，
            由 qa_service 提供（复用 _call_llm 的预算与日志治理）。

    Returns:
        (sub_queries, trace)；任何失败 fail-open 返回 ``([], {"status": ...})``。
    """
    if template is None:
        return [], {"status": "skipped", "reason": "template_missing"}
    try:
        user_prompt = render_required_template(template, question=question)
        response = await call_llm(
            template.system_prompt or "",
            user_prompt,
            llm,
            {**(llm_parameters or {}), "stream": False},
            purpose="查询分解",
        )
        sub_queries = parse_sub_queries(
            response.content or "",
            max_sub_queries=max_sub_queries,
            max_query_chars=max_query_chars,
            question=question,
        )
        logger.info(
            "[查询分解] 提供方=%s 模型=%s 子查询数=%d 原始=%r",
            getattr(llm, "provider", "-"),
            getattr(llm, "model_name", "-"),
            len(sub_queries),
            question[:50],
        )
        return sub_queries, {"status": "ok", "sub_queries": sub_queries}
    except Exception as e:  # fail-open：分解失败回退单查询检索
        logger.warning("[查询分解] 失败（回退单查询）: %s", e)
        return [], {"status": "error", "error": str(e)}

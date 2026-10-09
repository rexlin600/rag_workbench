"""Machine contracts for LLM routing and retrieval planning outputs."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError


class DecisionOutputError(ValueError):
    """Raised when an LLM scene violates its configured machine contract."""


class IntentDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Literal["rag", "no_retrieval", "quick_reply", "web_search"]


class QueryPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retrieval_query: str = Field(min_length=1)
    use_history: StrictBool


def _strict_json_object(raw: str, *, scene_name: str) -> dict:
    text = (raw or "").strip()
    try:
        value = json.loads(text)
    except (TypeError, json.JSONDecodeError) as exc:
        raise DecisionOutputError(f"{scene_name}输出不是有效 JSON 对象") from exc
    if not isinstance(value, dict):
        raise DecisionOutputError(f"{scene_name}输出必须是 JSON 对象")
    return value


def parse_intent_decision(raw: str, *, allowed_intents: set[str]) -> IntentDecision:
    try:
        decision = IntentDecision.model_validate(
            _strict_json_object(raw, scene_name="意图识别")
        )
    except ValidationError as exc:
        raise DecisionOutputError(f"意图识别输出不符合字段契约：{exc}") from exc
    if decision.intent not in allowed_intents:
        raise DecisionOutputError(f"意图识别输出了未启用的意图：{decision.intent}")
    return decision


def parse_query_plan(
    raw: str,
    *,
    history_enabled: bool,
    max_query_chars: int,
) -> QueryPlan:
    try:
        plan = QueryPlan.model_validate(
            _strict_json_object(raw, scene_name="规划检索")
        )
    except ValidationError as exc:
        raise DecisionOutputError(f"规划检索输出不符合字段契约：{exc}") from exc
    plan.retrieval_query = plan.retrieval_query.strip()
    if not plan.retrieval_query:
        raise DecisionOutputError("规划检索输出的 retrieval_query 不能为空")
    if len(plan.retrieval_query) > max_query_chars:
        raise DecisionOutputError(
            f"规划检索输出超过最大字符数：{len(plan.retrieval_query)} > {max_query_chars}"
        )
    if plan.use_history and not history_enabled:
        raise DecisionOutputError("规划检索输出要求使用历史，但历史参考开关未开启")
    return plan

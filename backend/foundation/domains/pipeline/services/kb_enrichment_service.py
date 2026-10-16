"""LLM 富化执行器（summary / auto_tag / questions · 方案 §7 富化链）。

主链 queryable 后按文档执行：读取切块产物文本 → 单行配置绑定的摘要 LLM
单次调用 → 结果写回 ``knowledge_documents.custom_metadata`` 并回写
``attempt.trace`` 对应阶段元素。

- 富化失败只标注对应阶段失败，不回滚、不阻塞 RAG 问答；
- LLM 调用经 ``LLMRunnable`` 直连（配置行在 worker 同步会话装配，纯 HTTP
  无数据库 IO——避免临时事件循环触碰全局 asyncpg 池的连接毒化）；
- 无摘要 LLM 配置的库（KnowledgeBaseConfig.summary_llm_config_id 为空）：
  阶段置 skipped(no_model)，Trace 可见。
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
)
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)

logger = logging.getLogger(__name__)

_MAX_TEXT_CHARS = 12000  # 富化输入上限：截断超长文档（成本与上下文窗口保护）

_STAGE_PROMPTS: dict[str, str] = {
    "summary": (
        "你是文档摘要助手。阅读以下文档内容，输出一段 200 字以内的中文摘要，"
        "直接输出摘要正文，不要任何前缀或解释。\n\n文档内容：\n{text}"
    ),
    "auto_tag": (
        "你是文档标注助手。阅读以下文档内容，输出 3-6 个中文主题标签。"
        '只输出 JSON 数组，例如 ["标签1","标签2"]，不要其他文字。\n\n文档内容：\n{text}'
    ),
    "questions": (
        "你是问答对生成助手。阅读以下文档内容，生成 3 个用户可能提出的中文问题，"
        '这些问题应能从文档内容中找到答案。只输出 JSON 数组，例如 ["问题1","问题2"]，'
        "不要其他文字。\n\n文档内容：\n{text}"
    ),
}


class KBEnrichmentError(RuntimeError):
    pass


def read_chunk_text(chunk_artifact_path: str | None) -> str:
    """切块产物 JSONL → 拼接文本（富化输入）。"""
    if not chunk_artifact_path or not Path(chunk_artifact_path).exists():
        raise KBEnrichmentError(f"切块产物不存在：{chunk_artifact_path}")
    parts: list[str] = []
    with open(chunk_artifact_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                text = item.get("text") or item.get("content") or ""
                if isinstance(item.get("page_content"), str):
                    text = item["page_content"]
                if text:
                    parts.append(str(text))
    joined = "\n".join(parts).strip()
    if not joined:
        raise KBEnrichmentError("切块产物中没有可富化的文本")
    return joined[:_MAX_TEXT_CHARS]


def _parse_stage_result(stage: str, raw: str) -> Any:
    """LLM 输出解析：summary 取原文；auto_tag/questions 解析 JSON 数组（容错）。"""
    text = (raw or "").strip()
    if stage == "summary":
        return text
    start, end = text.find("["), text.rfind("]")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, list):
                return [str(x) for x in parsed][:10]
        except json.JSONDecodeError:
            pass
    return [line.strip("- 、\t") for line in text.splitlines() if line.strip()][:10]


def _trace_stage(trace: list[Any], stage: str) -> dict[str, Any] | None:
    """按 stage 定位当前 trace 元素（retry_count=0，与原 StageRun 查询口径一致）。"""
    for item in trace:
        if (
            isinstance(item, dict)
            and item.get("stage") == stage
            and item.get("retry_count", 0) == 0
        ):
            return item
    return None


def _update_stage(
    session: Session, attempt: DocumentProcessingAttempt, stage: str, **fields: Any
) -> bool:
    """更新 ``attempt.trace`` 中对应 stage 元素（整体重赋值触发变更检测）。"""
    trace = [dict(item) for item in (attempt.trace or [])]
    target = _trace_stage(trace, stage)
    if target is None:
        return False
    target.update(fields)
    attempt.trace = trace
    session.commit()
    return True


def run_enrichment_stage(
    session: Session,
    attempt_id: int,
    stage: str,
    document_text: str,
) -> dict[str, Any]:
    """执行单个富化阶段并回写 trace；返回 {status, result}。

    阶段状态流转（queued → running → succeeded/failed）由调用方观察；
    本函数自行落终态，异常不外抛（富化失败不影响主链结果）。
    """
    if stage not in _STAGE_PROMPTS:
        raise KBEnrichmentError(f"未知富化阶段：{stage}")
    attempt = session.get(DocumentProcessingAttempt, attempt_id)
    if attempt is None:
        raise KBEnrichmentError(f"Attempt 不存在：{attempt_id}")
    if attempt.status == "cancelled":
        return {"status": "skipped", "result": None}

    version = session.get(DocumentVersion, attempt.document_version_id)
    document = session.get(KnowledgeDocument, version.document_id)

    # 摘要 LLM 绑定（summary 角色服务三件套；enabled = 列非空）
    kb_config = (
        session.execute(
            select(KnowledgeBaseConfig).where(
                KnowledgeBaseConfig.knowledge_base_id == document.knowledge_base_id,
            )
        )
    ).scalar_one_or_none()
    summary_llm_config_id = (
        int(kb_config.summary_llm_config_id)
        if kb_config is not None and kb_config.summary_llm_config_id is not None
        else None
    )

    if _trace_stage(attempt.trace or [], stage) is None:
        return {"status": "skipped", "result": None}
    if summary_llm_config_id is None:
        _update_stage(session, attempt, stage, status="skipped", error_code="no_model")
        return {"status": "skipped", "result": None}

    _update_stage(session, attempt, stage, status="running")
    try:
        result = _invoke_summary_llm(session, summary_llm_config_id, stage, document_text)
        parsed = _parse_stage_result(stage, result)
        # 结果写回文档业务元数据（摘要/标签/问题建议）
        metadata: dict[str, Any] = dict(document.custom_metadata or {})
        key = {"summary": "summary", "auto_tag": "auto_tags", "questions": "suggested_questions"}[stage]
        metadata[key] = parsed
        document.custom_metadata = metadata
        _update_stage(session, attempt, stage, status="succeeded", progress=100)
        return {"status": "succeeded", "result": parsed}
    except Exception as exc:  # noqa: BLE001 - 富化失败只标注，不外抛
        logger.warning("[富化] 阶段失败 attempt=%s stage=%s 错误=%s", attempt_id, stage, exc)
        _update_stage(
            session, attempt, stage,
            status="failed", error_code="llm_error",
            error_detail={"message": str(exc)[:500]},
        )
        return {"status": "failed", "result": None}


def _invoke_summary_llm(session: Session, llm_config_id: int, stage: str, text: str) -> str:
    """按绑定 LLM 单次调用（worker 同步会话装配配置；LLMRunnable 纯 HTTP）。

    与 gateway ``_llm_row_to_view`` 同构的 duck-type 装配（sqlite 下 JSON 列
    回读为字符串，此处统一归一），不触碰全局 async 会话工厂。
    """
    from types import SimpleNamespace

    from foundation.engine.gateway.local import _LLM_SELECT
    from foundation.engine.provider.adapters.llm.runnable import LLMRunnable

    def _as_dict(value: Any) -> dict[str, Any]:
        if isinstance(value, str):
            return json.loads(value or "{}")
        return dict(value or {})

    row = session.execute(_LLM_SELECT, {"config_id": llm_config_id}).mappings().first()
    if row is None:
        raise KBEnrichmentError(f"摘要 LLM 配置不可用：#{llm_config_id}")
    cfg = SimpleNamespace(
        id=row["id"],
        provider=row["provider"],
        model_name=row["model_name"],
        base_url=row["base_url"],
        credential_id=row["credential_id"],
        default_parameters=_as_dict(row["default_parameters"]),
        provider_extra=_as_dict(row["provider_extra"]),
        extra_headers=_as_dict(row["extra_headers"]) or None if row["extra_headers"] else None,
        supports_streaming=row["supports_streaming"],
        supports_reasoning=row["supports_reasoning"],
    )
    runnable = LLMRunnable(cfg)
    messages = [{"role": "user", "content": _STAGE_PROMPTS[stage].format(text=text)}]

    async def _call() -> str:
        resp = await runnable.ainvoke(messages)
        return resp.content or ""

    return asyncio.run(_call())

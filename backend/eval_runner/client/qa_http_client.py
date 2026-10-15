"""QAQueryPort 的 HTTP 实现：评测回打 core 的同一问答链。

评测执行需要与前端问答完全同链（编排/检索/生成/引用口径一致）。两种承载：

- HTTP（默认）：POST {base_url}/api/v1/qa/answers，JSON 非流式；
- inproc：EVAL__EXECUTION=inproc 时进程内直调 domains.qa 服务门面
  （Wave1-B 在建 ``foundation.domains.qa.api``）——延迟 import +
  try/except ImportError 回退 HTTP，任何时刻可运行。

同签名实现 contracts.ports.QAQueryPort。
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from foundation.infra.settings.jobs import (
    EVAL_CORE_BASE_URL,
    EVAL_EXECUTION_MODE,
    EVAL_QA_HTTP_TIMEOUT,
)

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = EVAL_CORE_BASE_URL
REQUEST_TIMEOUT = EVAL_QA_HTTP_TIMEOUT


class QaAnswerError(RuntimeError):
    """问答回打失败（非 2xx / 链路 error 事件 / 网络错误）。"""


def execution_mode() -> str:
    """评测问答承载：inproc（进程内直调 domains.qa）或 http（默认）。"""
    return EVAL_EXECUTION_MODE


class QaHttpClient:
    """POST /api/v1/qa/answers 回打 core 的 QAQueryPort 实现。"""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        *,
        timeout: float = REQUEST_TIMEOUT,
        client: httpx.AsyncClient | None = None,
    ):
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._client = client

    async def answer(
        self,
        question: str,
        *,
        library_ref_keys: list[str] | None = None,
        knowledge_base_ids: list[int] | None = None,
        preset_id: int | None = None,
        runtime_overrides: dict | None = None,
        force_rag: bool | None = None,
        retrieval_snapshot: dict | None = None,
    ) -> dict:
        """一次非流式问答；返回 {answer, citations, usage?, ...}。"""
        payload = self._build_payload(
            question,
            library_ref_keys=library_ref_keys,
            knowledge_base_ids=knowledge_base_ids,
            preset_id=preset_id,
            runtime_overrides=runtime_overrides,
            force_rag=force_rag,
            retrieval_snapshot=retrieval_snapshot,
        )
        if execution_mode() == "inproc":
            try:
                return await self._answer_inproc(payload)
            except ImportError:
                logger.warning(
                    "[qa_http_client] inproc 入口不可用（domains.qa.api 未就绪），回退 HTTP"
                )
        return await self._answer_http(payload)

    # ── 载荷构造 ─────────────────────────────────────────────────────────
    @staticmethod
    def _build_payload(
        question: str,
        *,
        library_ref_keys: list[str] | None,
        knowledge_base_ids: list[int] | None,
        preset_id: int | None,
        runtime_overrides: dict | None,
        force_rag: bool | None,
        retrieval_snapshot: dict | None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"question": question}
        if preset_id is not None:
            payload["preset_id"] = preset_id
        if knowledge_base_ids:
            # 资源绑定改造：知识库 ID 直连问答（服务端按各自运行时解析资源）
            payload["knowledge_base_ids"] = [int(i) for i in knowledge_base_ids]
        elif library_ref_keys:
            # LibraryRef 组合键（provider::db::collection）；core 侧 R2 起按
            # 三元组解析。HTTP 契约字段为 libraries，逐 key 反解为对象数组。
            payload["libraries"] = [_ref_from_key(key) for key in library_ref_keys]
        if runtime_overrides:
            payload["runtime_overrides"] = runtime_overrides
        if force_rag is not None:
            payload["force_rag"] = bool(force_rag)
        if retrieval_snapshot is not None:
            payload["retrieval_snapshot"] = retrieval_snapshot
        return payload

    # ── HTTP 承载 ────────────────────────────────────────────────────────
    async def _answer_http(self, payload: dict[str, Any]) -> dict:
        url = f"{self._base_url}/api/v1/qa/answers"
        try:
            if self._client is not None:
                response = await self._client.post(url, json=payload)
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(url, json=payload)
        except httpx.HTTPError as exc:
            raise QaAnswerError(f"评测问答回打失败（网络错误）: {exc}") from exc
        if response.status_code >= 400:
            raise QaAnswerError(
                f"评测问答回打失败 status={response.status_code}: {response.text[:300]}"
            )
        return response.json()

    # ── inproc 承载（Wave1-B 延迟接入）───────────────────────────────────
    async def _answer_inproc(self, payload: dict[str, Any]) -> dict:
        """进程内直调 domains.qa 服务门面（与 HTTP 同链，省一跳自调用）。"""
        from foundation.domains.qa.api import answer_json  # Wave1-B 门面

        return await answer_json(**payload)


def _ref_from_key(key: str) -> dict[str, str]:
    """provider::db::collection → {provider, db, collection}。"""
    from foundation.contracts.types import LibraryRef

    ref = LibraryRef.from_key(key)
    return {"provider": ref.provider, "db": ref.db, "collection": ref.collection}

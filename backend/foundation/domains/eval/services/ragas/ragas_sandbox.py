"""可硬终止的 RAGAS 评分沙箱。

``asyncio.wait_for`` 只能发出取消请求；当 RAGAS/HTTP 客户端在取消期间不返回时，
调用它的评测 worker 仍会被长期占住。评分放在独立子进程中，父进程保有最终的
terminate/kill 权限，确保单题预算是真正的硬上限。
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any


class RagasSandboxTimeout(TimeoutError):
    """评分子进程超过父进程总预算。"""


class RagasSandboxError(RuntimeError):
    """评分子进程启动或执行失败。"""


def _number_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


async def _evaluate_payload(payload: Mapping[str, Any]) -> dict[str, float | None]:
    # 此函数在 spawn 子进程中运行，所有 RAGAS/HTTP 客户端均在此创建，禁止从
    # 父进程继承跨 event loop 的连接池或 semaphore 状态。
    from foundation.domains.eval.services.ragas.compat import ensure_ragas_importable

    ensure_ragas_importable()
    from ragas import EvaluationDataset, aevaluate
    from ragas.run_config import RunConfig

    from foundation.domains.ai_config.schemas.runtime_config import (
        PromptTemplateRuntime,
    )
    from foundation.domains.eval.services.ragas.metrics import build_offline_metrics
    from foundation.domains.eval.services.ragas.ragas_adapters import (
        build_ragas_embeddings,
        build_ragas_llm,
    )
    from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

    llm_config = SimpleNamespace(**dict(payload["llm_config"]))
    ragas_llm = build_ragas_llm(
        llm_config,
        param_overrides=dict(payload.get("judge_llm_parameters") or {}),
        request_timeout=float(payload["request_timeout"]),
        max_retries=int(payload["max_retries"]),
    )

    embedding = payload.get("embedding")
    ragas_embeddings = None
    if embedding:
        embedding = dict(embedding)
        strategy = EmbeddingStrategyFactory.create(
            provider=embedding["provider"],
            model_name=embedding["model_name"],
            model_config=dict(embedding["model_config"]),
        )
        ragas_embeddings = build_ragas_embeddings(strategy, int(embedding["dimension"]))

    prompt_template = PromptTemplateRuntime(**dict(payload["prompt_template"]))
    metrics = build_offline_metrics(
        ragas_llm,
        ragas_embeddings,
        eval_prompt_template=prompt_template,
        include_context_metrics=bool(payload["include_context_metrics"]),
    )
    # 生产路径保持全指标；诊断路径可以仅跑一个指标，避免某个卡住的指标遮蔽
    # 其余指标的真实耗时或异常。筛选必须在子进程中完成，确保每次探针同样拥有
    # 独立的 LLM/Embedding 客户端与可硬终止的进程组。
    requested_metric_keys = payload.get("metric_keys")
    if requested_metric_keys is not None:
        requested = [str(key) for key in requested_metric_keys]
        unknown = set(requested) - set(metrics)
        if unknown:
            raise ValueError(f"未知或当前不可用的 RAGAS 指标：{sorted(unknown)}")
        metrics = {key: metrics[key] for key in requested}
    if not metrics:
        raise ValueError("RAGAS 评分未选择任何指标")
    result = await aevaluate(
        dataset=EvaluationDataset.from_list([dict(payload["sample"])]),
        metrics=list(metrics.values()),
        run_config=RunConfig(
            timeout=int(payload["request_timeout"]),
            max_retries=int(payload["max_retries"]),
            max_workers=1,
        ),
        show_progress=False,
        raise_exceptions=bool(payload.get("raise_exceptions", False)),
    )
    item_scores = result.scores[0] if result.scores else {}
    return {key: _number_or_none(item_scores.get(key)) for key in metrics}


async def aevaluate_in_sandbox(
    *,
    sample: Mapping[str, Any],
    llm_config: Mapping[str, Any],
    judge_llm_parameters: Mapping[str, Any],
    prompt_template: Mapping[str, Any],
    embedding: Mapping[str, Any] | None,
    include_context_metrics: bool,
    request_timeout: int,
    max_retries: int,
    total_timeout: float,
    metric_keys: list[str] | None = None,
    raise_exceptions: bool = False,
) -> dict[str, float | None]:
    """执行一题 RAGAS 评分，并把 ``total_timeout`` 作为真实的墙钟硬上限。"""
    payload = {
        "sample": dict(sample),
        "llm_config": dict(llm_config),
        "judge_llm_parameters": dict(judge_llm_parameters),
        "prompt_template": dict(prompt_template),
        "embedding": dict(embedding) if embedding else None,
        "include_context_metrics": include_context_metrics,
        "request_timeout": request_timeout,
        "max_retries": max_retries,
        "metric_keys": list(metric_keys) if metric_keys is not None else None,
        "raise_exceptions": raise_exceptions,
    }
    # 不能使用 multiprocessing.Process：RAGAS 可能继续派生子进程，强杀时其
    # semaphore 会被父评测 worker 的 resource_tracker 记录为泄漏。独立解释器
    # 配合独立进程组让所有资源都归沙箱自己回收，超时后 killpg 覆盖后代。
    child_env = dict(os.environ)
    child_env["PYTHONPATH"] = os.pathsep.join(
        path for path in sys.path if path and os.path.isdir(path)
    )
    process = subprocess.Popen(
        [sys.executable, "-m", "foundation.domains.eval.services.ragas.ragas_sandbox_runner"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        env=child_env,
        start_new_session=True,
    )
    deadline = time.monotonic() + total_timeout
    raw_output = ""
    timed_out = False
    try:
        assert process.stdin is not None
        process.stdin.write(json.dumps(payload, ensure_ascii=False))
        process.stdin.close()
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            await asyncio.sleep(0.1)
        else:
            timed_out = True
    finally:
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=2)
        if process.stdout is not None:
            raw_output = process.stdout.read()

    if timed_out:
        raise RagasSandboxTimeout(f"RAGAS 评分超过总预算 {total_timeout:.0f}s，已终止隔离子进程")
    try:
        message = json.loads(raw_output.strip().splitlines()[-1])
    except (IndexError, TypeError, json.JSONDecodeError):
        raise RagasSandboxError(
            f"RAGAS 评分子进程异常退出（exitcode={process.exitcode}）"
        ) from None
    if not message.get("ok"):
        raise RagasSandboxError(
            f"RAGAS 子进程失败：{message.get('error_type', 'Unknown')}：{message.get('error', '')}"
        )
    return {
        str(key): _number_or_none(value)
        for key, value in dict(message.get("scores") or {}).items()
    }

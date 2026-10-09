"""图路总预算：故障注入时必须释放 QA 主链，而非拖到题级看门狗。"""

import asyncio
import time
from types import SimpleNamespace

import pytest

from foundation.domains.qa.services.retrieval import graph_orchestrator


class _Recorder:
    def __init__(self):
        self.events = []

    async def start(self, node, detail):
        self.events.append(("start", node, detail))

    async def end(self, node, *, status, detail, data):
        self.events.append(("end", node, status, detail, data))


@pytest.mark.asyncio
async def test_hung_global_path_returns_at_its_own_budget_not_qa_watchdog(monkeypatch):
    """模拟底层同步 I/O 卡住；global 路必须在自身预算后 fail-open。

    ``asyncio.to_thread`` 中的同步任务无法被取消，这正是历史 QA 看门狗
    可能无法及时释放的类别。此测试只验证调用方会在图路预算到点后继续，
    不等待后台线程真正结束。
    """

    async def _hanging_global(*_args, **_kwargs):
        await asyncio.to_thread(time.sleep, 0.2)
        return [], {"status": "ok"}

    async def _embed_factory(*_args, **_kwargs):
        async def _embed(_texts):
            return [[0.1]]

        return _embed

    monkeypatch.setenv("GRAPH_GLOBAL_TOTAL_TIMEOUT_SECONDS", "0.01")
    monkeypatch.setattr(graph_orchestrator, "retrieve_global_evidence", _hanging_global)
    monkeypatch.setattr(graph_orchestrator, "create_embed_fn", _embed_factory)

    recorder = _Recorder()
    started = time.monotonic()
    outcome = await graph_orchestrator.run_graph_paths(
        mode_ctx={
            "mode_paths": {"dense", "sparse", "graph_global"},
            "requested_mode": "mix",
            "shrink_reasons": [],
        },
        retrieval_config=SimpleNamespace(
            graph_source_enrich=False,
            graph_text_unit_top_k=0,
            top_k=20,
            graph_global_inject_quota=6,
        ),
        query_text="测试问题",
        request=SimpleNamespace(
            embedding_provider="alibaba",
            embedding_model="text-embedding-v4",
            dimension=1024,
            provider="milvus",
            vector_db_name="Milvus",
            collection_name="knowledge_news",
        ),
        resolved=SimpleNamespace(intent_llm=None, rewrite_llm=None, answer_llm=None),
        session=None,
        graph_scope={"collection_name": "knowledge_news"},
        recorder=recorder,
    )
    elapsed = time.monotonic() - started

    assert elapsed < 0.1
    assert outcome.must_recall == []
    assert outcome.fail_reasons == ["graph_global:timeout"]
    end_event = next(event for event in recorder.events if event[:2] == ("end", "graph_global"))
    assert end_event[2] == "ok"  # fail-open：图路失败不把 QA 标为失败
    assert end_event[4] == {"status": "timeout", "stage": "graph_global_total"}

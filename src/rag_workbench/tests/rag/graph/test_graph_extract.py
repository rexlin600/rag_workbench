"""G1b/G1c 图谱构建测试：确定性 ID / 窗口 / 抽取 / 幂等 / 预算 / 回放 / 独立路径契约。"""
import json
from unittest.mock import patch

import pytest

from rag_workbench.engine.graph.models import Entity, Relation, Source
from rag_workbench.rag.services.graph.graph_extract_service import (
    DRY_RUN_WINDOWS,
    GraphExtractService,
    build_windows,
    entity_id,
    load_chunk_rows,
    normalize_name,
    relation_id,
    replay_records,
    resolve_graph_extract_config,
)


def _write_chunk_jsonl(path, rows, doc_id="docsrc1"):
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps({
            "type": "metadata", "id": "artifact1", "doc_id": doc_id,
            "doc_name": "src.jsonl", "source_type": "chunking",
        }, ensure_ascii=False) + "\n")
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _rows(n=6):
    return [
        {"type": "document", "id": f"artifact1_{i}", "content": f"第{i}块：韩立在七玄门修炼。", "metadata": {}}
        for i in range(1, n + 1)
    ]


class FakeLLMResponse:
    def __init__(self, content, total_tokens=100):
        self.content = content
        self.total_tokens = total_tokens


class FakeRunnable:
    """假 LLM：按窗口返回固定抽取 JSON；记录调用次数。"""
    calls = 0

    def __init__(self, llm_config, fresh_model=False, runtime_params=None):
        FakeLLMResponse_payload = json.dumps({
            "entities": [
                {"name": "韩立", "type": "人物", "aliases": ["韩师弟"], "chunk_refs": ["C1"], "quote": "韩立在七玄门", "confidence": 0.95},
                {"name": "七玄门", "type": "组织", "chunk_refs": ["C1"], "confidence": 0.9},
                {"name": "违规类型", "type": "不在白名单", "chunk_refs": ["C1"], "confidence": 0.9},
            ],
            "relations": [
                {"source": "韩立", "target": "七玄门", "type": "加入", "chunk_refs": ["C1"], "confidence": 0.9},
            ],
        }, ensure_ascii=False)
        self._payload = FakeLLMResponse_payload

    async def ainvoke(self, messages):
        FakeRunnable.calls += 1
        return FakeLLMResponse(content=self._payload)


@pytest.fixture
def fake_llm():
    FakeRunnable.calls = 0
    with patch("rag_workbench.engine.llm.runnable.LLMRunnable", FakeRunnable):
        yield FakeRunnable


# ── 确定性 ID（H6）────────────────────────────────────────────

def test_deterministic_ids():
    assert entity_id("韩立", "人物") == entity_id(" 韩立 ", "人物")
    assert entity_id("韩立", "人物") != entity_id("韩立", "门派")
    assert relation_id(entity_id("韩立", "人物"), "加入", entity_id("七玄门", "组织")) != \
           relation_id(entity_id("韩立", "人物"), "离开", entity_id("七玄门", "组织"))


def test_normalize_name():
    assert normalize_name("ＡＢＣ（测试），") == "abc(测试),"


# ── 窗口（H7 前置）────────────────────────────────────────────

def test_build_windows_overlap():
    rows = _rows(6)
    windows = build_windows(rows, window_size=6, overlap=1)
    # 6 块单窗口装下
    assert len(windows) == 1 and len(windows[0]) == 6
    windows2 = build_windows(_rows(10), window_size=6, overlap=1)
    assert len(windows2) == 2
    assert windows2[0][-1] is windows2[1][0]  # 重叠 1 块


def test_load_chunk_rows(tmp_path):
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(3))
    doc_id, rows = load_chunk_rows(str(file_path))
    assert doc_id == "docsrc1"
    assert len(rows) == 3 and rows[0]["id"] == "artifact1_1"


# ── 抽取：白名单 / 溯源 / 缓存 / 幂等 ─────────────────────────

class FakeCache:
    def __init__(self):
        self.store = {}

    async def get(self, scene, model_identity, prompt):
        return self.store.get((scene, model_identity, prompt))

    async def put(self, scene, model_identity, prompt, response, source_refs=None):
        self.store[(scene, model_identity, prompt)] = response


@pytest.mark.anyio
async def test_extract_and_accumulate_idempotent(tmp_path, fake_llm):
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(3))
    _, rows = load_chunk_rows(str(file_path))
    windows = build_windows(rows, 6, 1)

    cache = FakeCache()
    service = GraphExtractService(
        llm_config=MagicLLM(),
        template_system="系统{{schema}}",
        template_user="用户{{schema}}{{passage}}",
        entity_types=["人物", "组织"],
        relation_types=["加入"],
        adapter=None,  # 不入图，只验证抽取与累积
        cache=cache,
        dry_run=True,
    )
    extracted = await service.extract_window(windows[0], doc_id="docsrc1")
    # 白名单过滤：违规类型实体被丢弃
    assert {e["name"] for e in extracted["entities"]} == {"韩立", "七玄门"}
    # 溯源：chunk_refs C1 映射到真实切块 id
    ent = extracted["entities"][0]
    assert ent["sources"][0].chunk_id == "artifact1_1"
    assert ent["sources"][0].doc_id == "docsrc1"

    acc = {}
    stats = type("S", (), {})()
    import types
    stats = types.SimpleNamespace(entities_upserted=0, relations_upserted=0)
    GraphExtractService.accumulate(acc, extracted, stats, doc_fallback="docsrc1")
    count1 = (len(acc["entities"]), len(acc["relations"]))
    # 同样抽取再累积一次 → 确定性 id 幂等，计数不变
    GraphExtractService.accumulate(acc, extracted, stats, doc_fallback="docsrc1")
    assert (len(acc["entities"]), len(acc["relations"])) == count1 == (2, 1)

    # 缓存：第二次抽取命中，不再计 tokens
    assert len(cache.store) == 1
    await service.extract_window(windows[0])
    assert service._last_tokens == 0 and service._cache_hit is True


class MagicLLM:
    provider = "Alibaba"
    model_name = "qwen3.8-flash"


@pytest.mark.anyio
async def test_run_dry_run_budget(tmp_path, fake_llm):
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(80))
    service = GraphExtractService(
        llm_config=MagicLLM(),
        template_system="s{{schema}}",
        template_user="u{{schema}}{{passage}}",
        entity_types=["人物"], relation_types=["加入"],
        adapter=None,
        dry_run=True,  # dry-run 上限 10 窗口
    )
    result = await service.run(str(file_path), "kb_test")
    assert result["dry_run"] is True
    assert result["windows_total"] == 16  # 80 块 / 窗口 6 重叠 1 → 16 窗
    assert result["executed_windows"] <= DRY_RUN_WINDOWS
    assert result["paused_by_budget"] is True


@pytest.mark.anyio
async def test_max_windows_budget_pause(tmp_path, fake_llm):
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(40))
    service = GraphExtractService(
        llm_config=MagicLLM(),
        template_system="s", template_user="u",
        entity_types=["人物"], relation_types=["加入"],
        adapter=None, max_windows=2, dry_run=False,
    )
    result = await service.run(str(file_path), "kb_test")
    assert result["paused_by_budget"] is True
    assert result["executed_windows"] == 2
    assert result["windows_failed"] == 0


# ── JSON 回放（G1c）──────────────────────────────────────────

def test_replay_records_deterministic():
    records = [
        {"id": "r1", "event": "博览会", "org": "武汉市", "doc_id": "d1"},
        {"id": "r2", "event": "博览会", "org": "武汉市", "doc_id": "d1"},
    ]
    mapping = {
        "entities": [{"field": "event", "type": "事件"}, {"field": "org", "type": "组织"}],
        "relations": [{"source_field": "org", "target_field": "event", "type": "主办",
                       "source_type": "组织", "target_type": "事件"}],
    }
    out = replay_records(records, mapping, doc_fallback="d1")
    assert len(out["entities"]) == 2
    assert len(out["relations"]) == 1
    rel = next(iter(out["relations"].values()))
    assert {s.chunk_id for s in rel.sources} == {"r1", "r2"}  # 两行溯源累积


# ── 并发与限流重试（G1b 优化）────────────────────────────────


async def _fast_sleep(seconds):
    return None


class FlakyRateLimitRunnable:
    """前 N 次调用抛 429 限流错误，之后成功。"""

    calls = 0
    fail_next = 0

    def __init__(self, llm_config, fresh_model=False, runtime_params=None):
        pass

    async def ainvoke(self, messages):
        type(self).calls += 1
        if type(self).fail_next > 0:
            type(self).fail_next -= 1
            raise RuntimeError("Error code: 429 - Throttling: Rate limit reached")
        return FakeLLMResponse(content=json.dumps({
            "entities": [{"name": f"实体{type(self).calls}", "type": "人物",
                          "chunk_refs": ["C1"], "confidence": 0.9}],
            "relations": [],
        }, ensure_ascii=False), total_tokens=10)


@pytest.mark.anyio
async def test_rate_limit_retry_recovers(tmp_path, monkeypatch):
    """限流错误按退避重试后成功，不丢窗口（sleep 打桩加速）。"""
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(6))
    service = GraphExtractService(
        llm_config=MagicLLM(), template_system="s", template_user="u",
        entity_types=["人物"], relation_types=[],
        adapter=None, concurrency=3, rate_limit_retries=5,
        dry_run=True,
    )
    FlakyRateLimitRunnable.calls = 0
    FlakyRateLimitRunnable.fail_next = 4
    import asyncio as _aio
    with patch("rag_workbench.engine.llm.runnable.LLMRunnable", FlakyRateLimitRunnable), \
         monkeypatch.context() as m:
        m.setattr(_aio, "sleep", _fast_sleep)
        result = await service.run(str(file_path), "kb_test")
    assert result["windows_failed"] == 0
    assert result["windows_done"] == 1
    assert FlakyRateLimitRunnable.calls >= 2  # 至少经历一次限流重试


class SlowRunnable:
    """慢速 LLM：跟踪并发峰值。"""

    state = {"current": 0, "max": 0, "seq": 0}

    def __init__(self, llm_config, fresh_model=False, runtime_params=None):
        pass

    async def ainvoke(self, messages):
        SlowRunnable.state["current"] += 1
        SlowRunnable.state["max"] = max(SlowRunnable.state["max"], SlowRunnable.state["current"])
        import asyncio as _aio
        await _aio.sleep(0.05)
        SlowRunnable.state["current"] -= 1
        SlowRunnable.state["seq"] += 1
        i = SlowRunnable.state["seq"]
        return FakeLLMResponse(content=json.dumps({
            "entities": [{"name": f"实体{i}", "type": "人物",
                          "chunk_refs": ["C1"], "confidence": 0.9}],
            "relations": [],
        }, ensure_ascii=False), total_tokens=10)


@pytest.mark.anyio
async def test_concurrency_respects_semaphore(tmp_path):
    """并发峰值不超过 concurrency 设置。"""
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(30))
    service = GraphExtractService(
        llm_config=MagicLLM(), template_system="s", template_user="u",
        entity_types=["人物"], relation_types=[],
        adapter=None, concurrency=3, dry_run=True,
    )
    SlowRunnable.state = {"current": 0, "max": 0, "seq": 0}
    with patch("rag_workbench.engine.llm.runnable.LLMRunnable", SlowRunnable):
        result = await service.run(str(file_path), "kb_test")
    assert result["windows_done"] == 6
    assert SlowRunnable.state["max"] <= 3, f"并发峰值超限: {SlowRunnable.state['max']}"


# ── 场景配置解析（G1 抽取配置化）─────────────────────────────


class _FakeResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _FakeConfigSession:
    """按调用顺序返回 active config → LLM → 模板。"""

    def __init__(self, config, llm_record=None, template=None):
        self._results = [config, llm_record, template]
        self.calls = 0

    async def execute(self, stmt):
        self.calls += 1
        return _FakeResult(self._results[self.calls - 1])


@pytest.mark.anyio
async def test_resolve_graph_extract_config_prefers_scene():
    from types import SimpleNamespace

    config = SimpleNamespace(fast_llm_config={
        "graph_extract": {
            "llm_config_id": 9,
            "prompt_template_id": 72,
            "llm_parameters": {"temperature": 0},
        },
    })
    llm = SimpleNamespace(id=9)
    template = SimpleNamespace(id=72)
    scene = await resolve_graph_extract_config(_FakeConfigSession(config, llm, template))
    assert scene["llm_record"] is llm
    assert scene["template"] is template
    assert scene["llm_parameters"] == {"temperature": 0}


@pytest.mark.anyio
async def test_resolve_graph_extract_config_task_override_wins():
    from types import SimpleNamespace

    config = SimpleNamespace(fast_llm_config={
        "graph_extract": {"llm_config_id": 9, "prompt_template_id": 72},
    })
    session = _FakeConfigSession(config, SimpleNamespace(id=5), SimpleNamespace(id=7))
    scene = await resolve_graph_extract_config(session, llm_config_id=5, template_id=7)
    assert scene["llm_record"].id == 5
    assert scene["template"].id == 7


@pytest.mark.anyio
async def test_resolve_graph_extract_config_missing_scene_falls_back():
    scene = await resolve_graph_extract_config(_FakeConfigSession(None))
    assert scene["llm_record"] is None
    assert scene["template"] is None
    assert scene["llm_parameters"] == {}


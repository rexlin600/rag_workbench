"""G1b/G1c 图谱构建测试：确定性 ID / 窗口 / 抽取 / 幂等 / 预算 / 回放 / 独立路径契约。"""
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from rag_workbench.engine.graph.models import Entity, Relation, Source
from rag_workbench.rag.services.graph.graph_extract_service import (
    DRY_RUN_CHUNKS,
    GraphExtractService,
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


# ── 逐块构建（一块一窗）───────────────────────────────────────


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

    async def put(self, scene, model_identity, prompt, response, source_refs=None, **kwargs):
        self.store[(scene, model_identity, prompt)] = response


@pytest.mark.anyio
async def test_extract_and_accumulate_idempotent(tmp_path, fake_llm):
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(3))
    _, rows = load_chunk_rows(str(file_path))
    windows = [[r] for r in rows]  # 一块一窗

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
    # 越界类型不再丢弃：归一为兜底「其他」并保留（B3）
    assert {e["name"] for e in extracted["entities"]} == {"韩立", "七玄门", "违规类型"}
    assert next(e for e in extracted["entities"] if e["name"] == "违规类型")["type"] == "其他"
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
    assert (len(acc["entities"]), len(acc["relations"])) == count1 == (3, 1)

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
    assert result["windows_total"] == 80  # 一块一窗
    assert result["executed_windows"] <= DRY_RUN_CHUNKS
    assert result["paused_by_budget"] is True


@pytest.mark.anyio
async def test_run_builds_every_chunk(tmp_path, fake_llm):
    """构建单位 = 单个切块：非 dry-run 逐块全部处理，无窗口/预算裁剪。"""
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(40))
    service = GraphExtractService(
        llm_config=MagicLLM(),
        template_system="s", template_user="u",
        entity_types=["人物"], relation_types=["加入"],
        adapter=None, dry_run=False,
    )
    result = await service.run(str(file_path), "kb_test")
    assert result["windows_total"] == 40
    assert result["executed_windows"] == 40
    assert result["paused_by_budget"] is False
    assert result["windows_failed"] == 0


# ── 实体类型归一化 / 越界保留 / 端点回填（B3）────────────────


class _StubCache:
    def __init__(self, payload):
        self.payload = payload

    async def get(self, scene, model_identity, prompt):
        return self.payload

    async def put(self, *args, **kwargs):
        pass


def _raw_service(payload, entity_types, relation_types):
    return GraphExtractService(
        llm_config=SimpleNamespace(provider="p", model_name="m"),
        template_system="s{{schema}}",
        template_user="u{{schema}}{{passage}}",
        entity_types=entity_types,
        relation_types=relation_types,
        adapter=None,
        cache=_StubCache(payload),
        dry_run=True,
    )


@pytest.mark.anyio
async def test_entity_type_normalized_and_out_of_schema_kept():
    """越界类型不丢弃：归一化命中白名单，未命中归入兜底「其他」并打标。"""
    from rag_workbench.rag.services.graph.graph_extract_service import ExtractStats

    payload = {
        "entities": [
            {"name": "韩立", "type": " 人物 ", "chunk_refs": ["C1"]},      # 归一化命中
            {"name": "青竹蜂云剑", "type": "法宝", "chunk_refs": ["C1"]},   # 越界 → 其他
            {"name": "无名", "type": "", "chunk_refs": ["C1"]},            # 空 → 其他
        ],
        "relations": [],
    }
    service = _raw_service(payload, ["人物", "组织", "其他"], [])
    out = await service.extract_window(_rows(1), doc_id="d1")
    by_name = {e["name"]: e for e in out["entities"]}
    assert by_name["韩立"]["type"] == "人物"
    assert by_name["青竹蜂云剑"]["type"] == "其他"
    assert by_name["青竹蜂云剑"]["type_out_of_schema"] is True
    assert by_name["青竹蜂云剑"]["type_raw"] == "法宝"
    assert by_name["无名"]["type"] == "其他"

    acc: dict = {}
    GraphExtractService.accumulate(acc, out, ExtractStats(), doc_fallback="d1")
    stored = acc["entities"][by_name["青竹蜂云剑"]["id"]]
    assert stored.props.get("type_out_of_schema") is True
    assert stored.props.get("type_raw") == "法宝"


@pytest.mark.anyio
async def test_relation_endpoint_backfill_and_no_gate():
    """关系端点缺失 → 回填兜底实体（挂关系溯源）；越界谓词不做闸门。"""
    payload = {
        "entities": [{"name": "韩立", "type": "人物", "chunk_refs": ["C1"]}],
        "relations": [
            {"source": "韩立", "target": "七玄门", "type": "加入",
             "chunk_refs": ["C1"], "quote": "韩立加入七玄门"},
        ],
    }
    service = _raw_service(payload, ["人物", "组织", "其他"], ["任职"])  # 白名单不含「加入」
    out = await service.extract_window(_rows(1), doc_id="d1")
    assert {e["name"] for e in out["entities"]} == {"韩立", "七玄门"}
    back = next(e for e in out["entities"] if e["name"] == "七玄门")
    assert back["type"] == "其他" and back["backfilled"] is True
    assert back["sources"] and back["sources"][0].chunk_id == "artifact1_1"  # 防孤儿
    assert len(out["relations"]) == 1
    rel = out["relations"][0]
    assert rel["type"] == "加入"  # 关系谓词不闸门
    assert rel["target_eid"] == back["id"]


# ── 抽取后处理埋点（P0-14）：只出数、不判定 ──────────────────

@pytest.mark.anyio
async def test_postprocess_inspection_counters():
    from rag_workbench.rag.services.graph.graph_extract_service import (
        ExtractStats,
        _count_entities_without_relation,
        _count_reverse_duplicate_pairs,
    )

    payload = {
        "entities": [
            {"name": "韩立", "type": "人物", "chunk_refs": ["C1"]},
            {"name": "七玄门", "type": "组织", "chunk_refs": ["C1"]},
            {"name": "青竹蜂云剑", "type": "法宝", "chunk_refs": ["C1"]},  # 越界 → 其他
        ],
        "relations": [
            {"source": "韩立", "target": "七玄门", "type": "加入", "chunk_refs": ["C1"]},
            {"source": "七玄门", "target": "韩立", "type": "加入", "chunk_refs": ["C1"]},  # 反向同谓词
            {"source": "韩立", "target": "韩立", "type": "认识", "chunk_refs": ["C1"]},   # 自环
            {"source": "", "target": "七玄门", "type": "加入", "chunk_refs": ["C1"]},      # 端点为空
        ],
    }
    service = _raw_service(payload, ["人物", "组织", "其他"], [])
    out = await service.extract_window(_rows(1), doc_id="d1")
    counts = out["counts"]
    assert counts["entity_types_out_of_schema"] == 1
    assert counts["relation_dropped_self_loop"] == 1
    assert counts["relation_dropped_empty_endpoint"] == 1
    assert len(out["relations"]) == 2  # 正反两条保留（归一化留给后续）

    acc: dict = {}
    stats = ExtractStats()
    GraphExtractService.accumulate(acc, out, stats, doc_fallback="d1")
    assert stats.entity_types_out_of_schema == 1
    assert stats.relation_dropped_self_loop == 1
    assert stats.relation_dropped_empty_endpoint == 1
    assert stats.inspection()["entity_types_out_of_schema"] == 1
    # 全量累积后的全局埋点
    assert _count_reverse_duplicate_pairs(acc["relations"]) == 1
    assert _count_entities_without_relation(acc) == 1  # 青竹蜂云剑未参与任何关系


# ── 词表术语表注入 / schema_version / G3 预留字段（P0-3/4/5/15）──

def test_ontology_loader_flat_terms():
    from rag_workbench.rag.services.graph.ontology_loader import (
        load_ontology_defaults,
        load_ontology_terms,
    )

    labels = load_ontology_defaults()
    assert "人物" in labels["entity_types"] and "时期" in labels["entity_types"]
    assert "位于" in labels["relation_types"]
    terms = load_ontology_terms()
    assert any(t.get("description") for t in terms["entity_types"])
    assert any(t.get("source_hint") for t in terms["relation_types"])


def test_schema_text_includes_descriptions_and_version_sensitive():
    a = _raw_service({}, ["人物"], ["任职"])
    schema = json.loads(a.schema_text())
    ent = {e["label"]: e for e in schema["entity_types"]}
    assert ent["人物"]["description"]  # str 词条按 label 从 ontology 补描述
    assert schema["relation_types"][0]["source_hint"]

    b = _raw_service({}, ["人物", "组织"], ["任职"])
    assert a.schema_version() != b.schema_version()  # 词表变 → 版本变
    a.template_system = "改动后的系统提示{{schema}}"
    assert a.schema_version() != _raw_service({}, ["人物"], ["任职"]).schema_version()


@pytest.mark.anyio
async def test_g3_reserved_fields_parsed_and_stored():
    from rag_workbench.rag.services.graph.graph_extract_service import ExtractStats

    payload = {
        "entities": [
            {"name": "韩立", "type": "人物", "chunk_refs": ["C1"], "description": "主角"},
        ],
        "relations": [
            {"source": "韩立", "target": "七玄门", "type": "加入", "chunk_refs": ["C1"],
             "keywords": ["入门"], "strength": 0.8},
        ],
    }
    service = _raw_service(payload, ["人物", "组织"], [])
    out = await service.extract_window(_rows(1), doc_id="d1")
    ent = next(e for e in out["entities"] if e["name"] == "韩立")
    assert ent["description"] == "主角"
    rel = out["relations"][0]
    assert rel["keywords"] == ["入门"] and rel["strength"] == 0.8

    acc: dict = {}
    GraphExtractService.accumulate(acc, out, ExtractStats(), doc_fallback="d1")
    assert acc["entities"][ent["id"]].props.get("description") == "主角"
    assert acc["relations"][rel["id"]].props.get("keywords") == ["入门"]
    assert acc["relations"][rel["id"]].props.get("strength") == 0.8


@pytest.mark.anyio
async def test_graph_artifact_meta_carries_source_identity(tmp_path, fake_llm):
    """P0-9：graph 产物 meta 带源 doc_id 与 content_hash，而非 collection_name。"""
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(3))
    service = GraphExtractService(
        llm_config=MagicLLM(),
        template_system="s{{schema}}", template_user="u{{schema}}{{passage}}",
        entity_types=["人物"], relation_types=["加入"],
        adapter=None, dry_run=True,
    )
    result = await service.run(str(file_path), "kb_test")
    assert result["doc_id"] == "docsrc1"
    assert len(result["content_hash"]) == 32
    with open(result["artifact_path"], encoding="utf-8") as fh:
        meta = json.loads(fh.readline())
    assert meta["doc_id"] == "docsrc1"
    assert meta["source_doc_id"] == "docsrc1"
    assert meta["content_hash"] == result["content_hash"]
    assert meta["counts"]["entity_types_out_of_schema"] >= 1


# ── 时间属性（P0-11）：解析 / 落库 / 原生属性 ────────────────

def test_normalize_time_fields():
    from rag_workbench.rag.services.graph.graph_extract_service import normalize_time

    assert normalize_time(None) == {}
    assert normalize_time({"start": "2023-08-13", "raw": "8月13日", "granularity": "day"}) == {
        "start_time": "2023-08-13", "time_raw": "8月13日", "time_granularity": "day",
    }
    assert normalize_time({"raw": "近日", "is_relative": True}) == {
        "time_raw": "近日", "is_relative": True,
    }


@pytest.mark.anyio
async def test_time_fields_parsed_and_stored():
    from rag_workbench.rag.services.graph.graph_extract_service import ExtractStats

    payload = {
        "entities": [
            {"name": "王毅", "type": "人物", "chunk_refs": ["C1"],
             "time": {"start": "2023-08-13", "raw": "8月13日", "granularity": "day"}},
            {"name": "北京", "type": "地点", "chunk_refs": ["C1"]},
        ],
        "relations": [
            {"source": "王毅", "target": "北京", "type": "位于", "chunk_refs": ["C1"],
             "time": {"raw": "8月13日"}},
        ],
    }
    service = _raw_service(payload, ["人物", "地点"], [])
    out = await service.extract_window(_rows(1), doc_id="d1")
    ent = next(e for e in out["entities"] if e["name"] == "王毅")
    assert ent["time"]["start_time"] == "2023-08-13" and ent["time"]["time_raw"] == "8月13日"
    rel = out["relations"][0]
    assert rel["time"]["time_raw"] == "8月13日"

    acc: dict = {}
    GraphExtractService.accumulate(acc, out, ExtractStats(), doc_fallback="d1")
    assert acc["entities"][ent["id"]].props["start_time"] == "2023-08-13"
    assert acc["relations"][rel["id"]].props["time_raw"] == "8月13日"


def test_adapter_extracts_native_time_props():
    from rag_workbench.engine.graph.domain_adapter import GraphDomainAdapter
    from rag_workbench.engine.graph.models import Entity, Source
    from rag_workbench.tests.engine.graph.storage_fake import InMemoryGraphStorage

    st = InMemoryGraphStorage()
    GraphDomainAdapter(st).upsert_entities("kb", [
        Entity(id="e1", name="会议", type="事件",
               props={"start_time": "2023-08-13", "quote": "q"},
               sources=[Source(doc_id="d1", chunk_id="c1")]),
    ])
    node = st.get_node("kb", "e1")
    assert node["native"]["start_time"] == "2023-08-13"
    assert node["props"]["start_time"] == "2023-08-13"


@pytest.mark.anyio
async def test_missing_chunk_refs_fall_back_to_window_sources():
    """LLM 漏给 chunk_refs 时兜底挂窗口切块，保证 quote/溯源契约成立。"""
    payload = {
        "entities": [{"name": "王毅", "type": "人物"}],
        "relations": [{"source": "王毅", "target": "北京", "type": "位于"}],
    }
    service = _raw_service(payload, ["人物", "地点"], [])
    out = await service.extract_window(_rows(1), doc_id="d1")
    assert out["entities"] and all(e["sources"] for e in out["entities"])
    assert out["relations"] and all(r["sources"] for r in out["relations"])
    assert out["relations"][0]["sources"][0].chunk_id == "artifact1_1"


def test_accumulate_skips_items_without_sources():
    from rag_workbench.rag.services.graph.graph_extract_service import ExtractStats

    extracted = {
        "entities": [{"id": "e1", "name": "x", "type": "人物", "aliases": [], "quote": "", "confidence": 1.0, "sources": []}],
        "relations": [],
    }
    acc: dict = {}
    GraphExtractService.accumulate(acc, extracted, ExtractStats(), doc_fallback="")
    assert acc.get("entities", {}) == {}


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
    assert result["windows_done"] == 6  # 一块一窗：6 块 ≤ dry-run 上限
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
    assert result["windows_done"] == 10  # dry-run 上限 10 块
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


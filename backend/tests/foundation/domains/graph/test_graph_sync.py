"""图谱文档级同步测试：哈希 / 计划 / quote 透传 / 来源合并。"""

import json
from types import SimpleNamespace

import pytest
from foundation.engine.provider.graph.strategies.neo4j_store import Neo4jGraphStorage
from foundation.domains.graph.services.build.extract import (
    GraphExtractService,
    load_chunk_rows,
)
from foundation.domains.graph.services.build.sync import (
    BuildState,
    content_hash_of_chunk_artifact,
    plan_sync,
)
from tests.foundation.engine.provider.graph.storage_fake import InMemoryGraphStorage


def _write_chunk_jsonl(path, rows, doc_id="docsrc1", artifact_id="artifact1", extra_meta=None):
    meta = {
        "type": "metadata",
        "id": artifact_id,
        "doc_id": doc_id,
        "doc_name": path.name,
        "timestamp": "2026-09-24T10:00:00",
    }
    meta.update(extra_meta or {})
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(meta, ensure_ascii=False) + "\n")
        for i, row in enumerate(rows, 1):
            f.write(json.dumps({"type": "document", "id": f"{artifact_id}_{i}", **row}, ensure_ascii=False) + "\n")


def _rows(n, prefix="内容"):
    return [{"content": f"{prefix}{i}：韩立在七玄门修炼。"} for i in range(n)]


# ── 内容哈希：metadata 变化不触发，内容变化触发 ────────────────

def test_content_hash_ignores_metadata_changes(tmp_path):
    p1 = tmp_path / "a.jsonl"
    p2 = tmp_path / "b.jsonl"
    _write_chunk_jsonl(p1, _rows(3))
    _write_chunk_jsonl(
        p2, _rows(3), doc_id="docsrc2", artifact_id="artifact2",
        extra_meta={"timestamp": "2026-09-24T23:59:59"},
    )
    assert content_hash_of_chunk_artifact(p1) == content_hash_of_chunk_artifact(p2)


def test_content_hash_changes_with_content(tmp_path):
    p1 = tmp_path / "a.jsonl"
    p2 = tmp_path / "a2.jsonl"
    _write_chunk_jsonl(p1, _rows(3))
    _write_chunk_jsonl(p1.with_name("a2.jsonl"), _rows(3, prefix="变更"))
    assert content_hash_of_chunk_artifact(p1) != content_hash_of_chunk_artifact(p2)


def test_content_hash_missing_file_returns_empty(tmp_path):
    assert content_hash_of_chunk_artifact(tmp_path / "nope.jsonl") == ""


# ── 同步计划：skip / build / rebuild / cleanup ────────────────

def _state(doc_key, content_hash, doc_id="d1", collection="knowledge_news", file_path=None):
    return BuildState(
        graph_id=collection,
        doc_key=doc_key,
        doc_id=doc_id,
        artifact_id="a0",
        content_hash=content_hash,
        schema_version="v1",
        file_path=file_path or "",
        built_at="2026-01-01T00:00:00",
    )


def test_plan_sync_skip_new_rebuild_cleanup():
    # 状态以 doc_id 为键（P0-16）
    states = {
        "d1": _state("same.jsonl", "h1"),
        "d2": _state("edited.jsonl", "h-old", doc_id="d2"),
        "d3": _state("gone.jsonl", "h3", doc_id="d3", file_path="/tmp/gone.jsonl"),
    }
    artifacts = [
        {"artifact_id": "a1", "doc_name": "same.jsonl", "doc_id": "d1", "file_path": "f1"},
        {"artifact_id": "a2", "doc_name": "edited.jsonl", "doc_id": "d2", "file_path": "f2"},
        {"artifact_id": "a3", "doc_name": "fresh.jsonl", "doc_id": "d4", "file_path": "f3"},
    ]
    items = {i.doc_key: i for i in plan_sync(states, artifacts, schema_version="v1", hash_fn=lambda p: "h1")}
    assert items["same.jsonl"].action == "skip"
    assert items["edited.jsonl"].action == "rebuild"
    assert items["edited.jsonl"].state_doc_id == "d2"
    assert items["edited.jsonl"].reason == "内容已变更"
    assert items["fresh.jsonl"].action == "build"
    assert items["gone.jsonl"].action == "cleanup"


def test_plan_sync_schema_version_change_forces_rebuild():
    states = {"d1": _state("same.jsonl", "h1")}
    artifacts = [{"artifact_id": "a1", "doc_name": "same.jsonl", "doc_id": "d1", "file_path": "f1"}]
    items = plan_sync(states, artifacts, schema_version="v2", hash_fn=lambda p: "h1")
    assert items[0].action == "rebuild"
    assert items[0].reason == "schema/提示词版本变化"


def test_plan_sync_rebuild_mode_marks_all():
    states = {"d1": _state("same.jsonl", "h1")}
    artifacts = [{"artifact_id": "a1", "doc_name": "same.jsonl", "doc_id": "d1", "file_path": "f1"}]
    items = plan_sync(states, artifacts, schema_version="v1", mode="rebuild", hash_fn=lambda p: "h1")
    assert items[0].action == "rebuild" and items[0].reason == "清空重建"


def test_plan_sync_dedupes_same_name_artifacts():
    # 登记列表按 id 倒序（最新在前），同名产物取第一条
    artifacts = [
        {"artifact_id": "a-new", "doc_name": "doc.jsonl", "doc_id": "d1", "file_path": "f2"},
        {"artifact_id": "a-old", "doc_name": "doc.jsonl", "doc_id": "d1", "file_path": "f1"},
    ]
    items = plan_sync({}, artifacts, schema_version="v1", hash_fn=lambda p: "h")
    assert len(items) == 1 and items[0].artifact_id == "a-new"


# ── quote 透传（A1）：缓存命中路径下 sources 携带 quote ──────

class FakeCache:
    def __init__(self, payload):
        self.payload = payload
        self.puts = []

    async def get(self, scene, model_identity, prompt):
        return self.payload

    async def put(self, scene, model_identity, prompt, response, source_refs=None, **kwargs):
        self.puts.append({"response": response, "source_refs": source_refs})


@pytest.mark.asyncio
async def test_extract_sources_carry_quote_and_cache_refs(tmp_path):
    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(3))
    _, rows = load_chunk_rows(str(file_path))
    windows = [[r] for r in rows]  # 一块一窗

    payload = {
        "entities": [
            {"name": "韩立", "type": "人物", "chunk_refs": ["C1"], "quote": "韩立在七玄门修炼", "confidence": 0.9},
            {"name": "七玄门", "type": "组织", "chunk_refs": ["C1"], "quote": "七玄门位于越国", "confidence": 0.9},
        ],
        "relations": [
            {"source": "韩立", "target": "七玄门", "type": "位于", "chunk_refs": ["C1"], "quote": "韩立在七玄门", "confidence": 0.9},
        ],
    }
    cache = FakeCache(payload)
    service = GraphExtractService(
        llm_config=SimpleNamespace(provider="p", model_name="m"),
        template_system="系统{{schema}}",
        template_user="用户{{schema}}{{passage}}",
        entity_types=["人物", "组织"],
        relation_types=["位于"],
        adapter=None,
        cache=cache,
        dry_run=True,
    )
    extracted = await service.extract_window(windows[0], doc_id="docsrc1")

    ent = extracted["entities"][0]
    assert ent["sources"][0].quote == "韩立在七玄门修炼"
    assert ent["sources"][0].doc_id == "docsrc1"
    rel = extracted["relations"][0]
    assert rel["quote"] == "韩立在七玄门"
    assert rel["sources"][0].quote == "韩立在七玄门"

    # accumulate 后 quote 进 Entity.props（产物 JSONL 读取路径）
    from foundation.domains.graph.services.build.extract import ExtractStats
    acc: dict = {}
    GraphExtractService.accumulate(acc, extracted, ExtractStats(), doc_fallback="docsrc1")
    stored = acc["entities"][extracted["entities"][0]["id"]]
    assert stored.props.get("quote") == "韩立在七玄门修炼"


@pytest.mark.asyncio
async def test_cache_put_source_refs_include_doc_id(tmp_path):
    """LLM 未命中缓存时写入的 source_refs 必须带 doc_id（N2：精确失效的前提）。"""
    from unittest.mock import patch

    class FakeLLMResponse:
        def __init__(self, content):
            self.content = content
            self.total_tokens = 10

    class FakeRunnable:
        def __init__(self, *a, **k):
            pass

        async def ainvoke(self, messages):
            return FakeLLMResponse(json.dumps({
                "entities": [{"name": "韩立", "type": "人物", "chunk_refs": ["C1"], "quote": "原文"}],
                "relations": [],
            }, ensure_ascii=False))

    file_path = tmp_path / "chunks.jsonl"
    _write_chunk_jsonl(file_path, _rows(3))
    _, rows = load_chunk_rows(str(file_path))

    cache = FakeCache(None)
    service = GraphExtractService(
        llm_config=SimpleNamespace(provider="p", model_name="m"),
        template_system="系统{{schema}}",
        template_user="用户{{schema}}{{passage}}",
        entity_types=["人物"],
        relation_types=[],
        adapter=None,
        cache=cache,
        dry_run=True,
    )
    with patch("foundation.engine.provider.adapters.llm.runnable.LLMRunnable", FakeRunnable):
        await service.extract_window(rows, doc_id="docsrc1")
    assert cache.puts, "缓存未写入"
    refs = cache.puts[0]["source_refs"]
    assert refs and all(r.get("doc_id") == "docsrc1" for r in refs)


# ── 关系来源合并（N3）：并集去重，quote 取非空 ────────────────

def test_merge_sources_union_keeps_existing():
    existing = json.dumps([
        {"doc_id": "docA", "chunk_id": "c1", "quote": None},
        {"doc_id": "docB", "chunk_id": "c2", "quote": "B 的原文"},
    ], ensure_ascii=False)
    incoming = [
        {"doc_id": "docA", "chunk_id": "c1", "quote": "A 的原文"},  # 补上 A 的 quote
        {"doc_id": "docC", "chunk_id": "c3", "quote": "C 的原文"},
    ]
    merged = Neo4jGraphStorage._merge_sources(existing, incoming)
    by_key = {f"{s['doc_id']}:{s['chunk_id']}": s for s in merged}
    assert set(by_key) == {"docA:c1", "docB:c2", "docC:c3"}
    assert by_key["docA:c1"]["quote"] == "A 的原文"   # 旧空新非空 → 取新
    assert by_key["docB:c2"]["quote"] == "B 的原文"   # 旧非空 → 保留


def test_merge_sources_empty_existing():
    merged = Neo4jGraphStorage._merge_sources(None, [{"doc_id": "d", "chunk_id": "c", "quote": "q"}])
    assert merged == [{"doc_id": "d", "chunk_id": "c", "quote": "q"}]


def test_merge_sources_skips_invalid_entries():
    merged = Neo4jGraphStorage._merge_sources(
        "[]", [{"doc_id": "", "chunk_id": "c"}, {"doc_id": "d", "chunk_id": "c"}]
    )
    assert merged == [{"doc_id": "d", "chunk_id": "c"}]


# ── 三方对账：台账 vs 图实数 ────────────────────────────────

def test_drift_flag_detection():
    from foundation.domains.graph.services.status_service import drift_flag

    assert drift_flag(310, 310) is None          # 一致
    assert drift_flag(310, None) is None          # 图不可达，不误报
    assert drift_flag(310, 0) == "missing"        # 台账有、图空 → 手动清空
    assert drift_flag(310, 298) == "mismatch"     # 计数不等 → 手动改动
    assert drift_flag(0, 0) is None               # 都空（异常但非漂移信号）


# ── 增量簿记迁 knowledge_operations（阶段 5：graph_build_state 表退役）──


def test_document_ledger_roundtrip_in_operations(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlmodel import SQLModel

    from foundation.domains.graph.services.build import ledger as ledger_mod
    from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation

    engine = create_engine(f"sqlite:///{tmp_path / 'ledger.db'}")
    SQLModel.metadata.create_all(engine, tables=[KnowledgeOperation.__table__])
    factory = sessionmaker(bind=engine)
    # 写入路径（update/remove）经 get_sync_db 开独立短事务
    monkeypatch.setattr(ledger_mod, "get_sync_db", factory)

    with factory() as db:
        db.add(KnowledgeOperation(
            knowledge_base_id=1, operation_type="graph_build",
            status="running", progress={"selected": [], "document_ledger": {}},
        ))
        db.commit()
        op_id = db.execute(select(KnowledgeOperation.id)).scalars().first()

    # 成功文档 → 更新条目（node_count/relation_count 口径）
    assert ledger_mod.update_document_entry(op_id, "d1", {
        "content_hash": "a" * 32, "schema_version": "v1",
        "node_count": 7, "relation_count": 3, "doc_key": "d.jsonl",
    })
    # 重复更新同 doc = 覆盖（幂等，整体赋新 dict）
    assert ledger_mod.update_document_entry(op_id, "d1", {
        "content_hash": "b" * 32, "schema_version": "v1",
        "node_count": 8, "relation_count": 3,
    })
    assert ledger_mod.update_document_entry(op_id, "d2", {
        "content_hash": "c" * 32, "schema_version": "v1",
        "node_count": 1, "relation_count": 0,
    })

    with factory() as db:
        # 读路径：succeeded/partial/running 皆可读，取最新批次（id desc）
        ledger = ledger_mod.load_document_ledger(db, 1)
        assert set(ledger) == {"d1", "d2"}
        assert ledger["d1"]["node_count"] == 8 and ledger["d1"]["content_hash"] == "b" * 32
        # 非可读状态（failed）不参与读取
        db.add(KnowledgeOperation(
            knowledge_base_id=1, operation_type="graph_build",
            status="failed", progress={"document_ledger": {"gone": {}}},
        ))
        db.commit()
        assert set(ledger_mod.load_document_ledger(db, 1)) == {"d1", "d2"}

    # cleanup → 删除条目
    assert ledger_mod.remove_document_entry(op_id, "d2") is True
    assert ledger_mod.remove_document_entry(op_id, "d2") is False
    with factory() as db:
        assert set(ledger_mod.load_document_ledger(db, 1)) == {"d1"}

    # load_build_states（增量计划入口）：ledger 条目 → BuildState（kb_id 直携）
    monkeypatch.setattr(
        "foundation.infra.database.get_sync_db", factory
    )
    from foundation.domains.graph.services.build.sync import load_build_states

    states = load_build_states("kb", kb_id=1)
    assert states["d1"].entity_count == 8  # node_count → entity_count 兼容口径
    assert states["d1"].schema_version == "v1"
    assert states["d1"].collection_name == "kb"
    engine.dispose()


def test_seed_ledger_from_previous_terminal_batch(tmp_path):
    """start_build 种子：取上一条 succeeded/partial 批次的 ledger（跨批次增量）。"""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlmodel import SQLModel

    from foundation.domains.graph.services.build.ledger import seed_ledger
    from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation

    engine = create_engine(f"sqlite:///{tmp_path / 'seed.db'}")
    SQLModel.metadata.create_all(engine, tables=[KnowledgeOperation.__table__])
    with sessionmaker(bind=engine)() as db:
        db.add(KnowledgeOperation(
            knowledge_base_id=1, operation_type="graph_build", status="succeeded",
            progress={"document_ledger": {"d1": {"node_count": 5}}},
        ))
        db.add(KnowledgeOperation(
            knowledge_base_id=1, operation_type="graph_build", status="partial",
            progress={"document_ledger": {"d1": {"node_count": 6}, "d2": {}}},
        ))
        db.commit()
        # id desc 取最新终态批次（partial 覆盖 succeeded）
        assert seed_ledger(db, 1) == {"d1": {"node_count": 6}, "d2": {}}
        assert seed_ledger(db, 999) == {}
    engine.dispose()


def test_resolve_write_target(tmp_path, monkeypatch):
    """写入目标批次：build_id 优先 > KB 最新可写批次 > None（DAG 无批次跳过簿记）。"""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlmodel import SQLModel

    from foundation.domains.graph.services.build import ledger as ledger_mod
    from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation

    engine = create_engine(f"sqlite:///{tmp_path / 'target.db'}")
    SQLModel.metadata.create_all(engine, tables=[KnowledgeOperation.__table__])
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(ledger_mod, "get_sync_db", factory)
    with factory() as db:
        db.add(KnowledgeOperation(
            knowledge_base_id=1, operation_type="graph_build", status="succeeded",
        ))
        queued = KnowledgeOperation(
            knowledge_base_id=1, operation_type="graph_build", status="queued",
        )
        db.add(queued)
        db.commit()
        queued_id = queued.id

    assert ledger_mod.resolve_write_target(1, prefer_operation_id=555) == 555
    assert ledger_mod.resolve_write_target(1) == queued_id  # 最新可写（queued）
    assert ledger_mod.resolve_write_target(999) is None      # 无批次 → 跳过簿记
    assert ledger_mod.resolve_write_target(None, prefer_operation_id=None) is None
    engine.dispose()


# ── 以图为准：状态弱校验 + missing 态──────────────


def _build_state(doc_key="d.jsonl", content_hash="a" * 32, entities=10):
    return BuildState(
        graph_id="knowledge_news", doc_key=doc_key, doc_id="d1",
        artifact_id="a1", content_hash=content_hash, schema_version="v1",
        entity_count=entities, relation_count=5,
        built_at="2026-01-01T00:00:00",
    )


def _block(states, current_hash, cols=("kb",), entities=0, reachable=True):
    from foundation.domains.graph.services.status_service import _graph_block

    return _graph_block(
        states, current_hash,
        graph_cols=list(cols), graph_entities=entities, graph_reachable=reachable,
    )


def test_graph_block_graph_is_source_of_truth():
    valid = "a" * 32
    # 台账有效 + 图里 0 实体 → missing（以图为准，提示重建）
    b1 = _block([_build_state(content_hash=valid)], valid, cols=("kb",), entities=0)
    assert b1["state"] == "missing" and b1["drift"] == "missing"
    assert b1["build_state"]["valid"] is True and b1["live_entities"] == 0
    # 图不可达 → 不下漂移结论；内容未变 → unchanged
    b2 = _block([_build_state(content_hash=valid)], valid, cols=("kb",), entities=3, reachable=False)
    assert b2["state"] == "unchanged" and b2["drift"] is None
    # 台账计数与图实数不符 → mismatch，未变也升级为待重抽
    b3 = _block([_build_state(content_hash=valid, entities=10)], valid, cols=("kb",), entities=7)
    assert b3["drift"] == "mismatch" and b3["state"] == "changed"
    # 占位台账（hash 非 32 位 hex）+ 图里无贡献 → 未构建，不声称已构建
    b4 = _block([_build_state(content_hash="fake")], valid, cols=(), entities=0)
    assert b4["state"] == "unbuilt" and b4["build_state_valid"] is False
    # 占位台账但图里有贡献 → 台账不可信，建议重抽（以图为准）
    b5 = _block([_build_state(content_hash="fake")], valid, cols=("kb",), entities=5)
    assert b5["state"] == "changed" and b5["build_state_valid"] is False
    assert b5["live_entities"] == 5 and b5["collections"] == ["kb"]
    # 无台账但图里有贡献 → 同样建议重抽（知识库归属来自图）
    b6 = _block([], valid, cols=("kb",), entities=2)
    assert b6["state"] == "changed" and b6["collections"] == ["kb"]


# ── 同步编排端到端：skip/build/cleanup + 缓存纪律 ──

class _SyncExtractStub:
    dry_run = False

    def __init__(self):
        self.runs = []

    async def run(self, file_path, collection_name):
        self.runs.append(file_path)
        return {
            "entities": 1, "relations": 1, "llm_tokens": 5,
            "cache_hits": 1, "windows_total": 1, "artifact_path": "",
        }


@pytest.mark.asyncio
async def test_sync_run_skip_build_cleanup_and_cache_discipline(monkeypatch):
    from foundation.domains.graph.services.build.sync import (
        GraphSyncService,
        SyncItem,
    )

    storage = InMemoryGraphStorage()
    extract = _SyncExtractStub()
    cache = _RecordingCache()
    svc = GraphSyncService(
        extract_service=extract, storage=storage, cache=cache, schema_version="v1",
        ledger_operation_id=77,
    )
    # 簿记已迁批次台账（阶段 5）：打桩记录条目更新/删除（不触真实库）
    ledger_writes, ledger_deletes = [], []
    monkeypatch.setattr(
        "foundation.domains.graph.services.build.ledger.update_document_entry",
        lambda op_id, doc_id, entry: (ledger_writes.append((op_id, doc_id, entry)), True)[1],
    )
    monkeypatch.setattr(
        "foundation.domains.graph.services.build.ledger.remove_document_entry",
        lambda op_id, doc_id: (ledger_deletes.append((op_id, doc_id)), True)[1],
    )
    items = [
        SyncItem(artifact_id="a1", doc_key="a.jsonl", doc_id="dA", file_path="/tmp/none", action="skip"),
        SyncItem(artifact_id="b1", doc_key="b.jsonl", doc_id="dB", file_path="/tmp/none2", action="build"),
        SyncItem(artifact_id="c1", doc_key="c.jsonl", doc_id="dC", file_path="/tmp/none3",
                 action="cleanup", state_doc_id="dC"),
    ]
    res = await svc.run("kb", items)

    assert res.skipped == 1 and res.cleaned == 1
    assert extract.runs == ["/tmp/none2"]  # skip 不重抽、cleanup 不调 LLM
    assert [w[1] for w in ledger_writes] == ["dB"]  # build 写台账（批次 77）
    assert ledger_writes[0][0] == 77
    assert ledger_writes[0][2]["node_count"] == 1  # node_count 口径（阶段 5）
    assert "dA" not in [w[1] for w in ledger_writes]  # skip 不动台账
    assert ledger_deletes == [(77, "dC")]  # cleanup 删台账条目
    # 缓存纪律：只有 cleanup 失效缓存；build 不清（P0-2）
    assert cache.invalidated == [["dC"]]


# ── 反向对账（P0-13）：图内 doc_id 列表 + 图谱残留 ─────────────

def test_graph_doc_ids_and_orphan_detection():
    from foundation.domains.graph.services.status_service import orphan_doc_items

    st = InMemoryGraphStorage()
    st.upsert_node("kb", "e1", {"name": "x", "sources": [{"doc_id": "dA", "chunk_id": "c1"}]})
    st.upsert_node("kb", "e2", {"name": "y", "sources": [{"doc_id": "dB", "chunk_id": "c2"}]})
    assert st.graph_doc_ids("kb") == ["dA", "dB"]
    assert orphan_doc_items(st, ["kb"], {"dB"}) == [{"collection_name": "kb", "doc_id": "dA"}]
    assert orphan_doc_items(st, ["kb"], {"dA", "dB"}) == []


# ── build_graph_status 文档级列表（P0-6/P0-13）：真实路径回归 ──
# 阶段 3（产物登记退役）：页面行改由 document_versions → 最新 attempt 的
# trace.stage=chunk 产物解析（chunk_artifact_lookup）。

def test_build_graph_status_document_level(monkeypatch, tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlmodel import SQLModel

    from foundation.domains.graph.services import status_service as gss
    from foundation.domains.pipeline.models.document_processing import (
        DocumentProcessingAttempt,
    )
    from foundation.domains.pipeline.models.knowledge_document import (
        DocumentVersion,
        KnowledgeDocument,
    )

    engine = create_engine(f"sqlite:///{tmp_path / 'status.db'}")
    SQLModel.metadata.create_all(
        engine,
        tables=[
            KnowledgeDocument.__table__,
            DocumentVersion.__table__,
            DocumentProcessingAttempt.__table__,
        ],
    )
    factory = sessionmaker(bind=engine)

    chunk_file1 = tmp_path / "a1.jsonl"
    chunk_file2 = tmp_path / "a2.jsonl"
    _write_chunk_jsonl(chunk_file1, _rows(3), doc_id="d1", artifact_id="a1")
    _write_chunk_jsonl(chunk_file2, _rows(3), doc_id="d1", artifact_id="a2")

    st = InMemoryGraphStorage()
    # 台账事实源（阶段 5）：KB 批次 document_ledger → _load_build_states 聚合
    ledger_states = {"d1": [BuildState.from_ledger("kb", "d1", {
        "doc_key": "a.jsonl", "content_hash": "a" * 32,
        "schema_version": "v1", "node_count": 2, "relation_count": 1,
        "artifact_id": "a2", "file_path": str(chunk_file2),
        "built_at": "2026-01-01T00:00:00",
    })]}
    monkeypatch.setattr(gss, "_load_build_states", lambda: ledger_states)
    st.upsert_node("kb", "e1", {"name": "x", "sources": [{"doc_id": "d1", "chunk_id": "c1"}]})
    monkeypatch.setattr(gss, "_get_storage", lambda: st)

    with factory() as db:
        doc = KnowledgeDocument(knowledge_base_id=1, title="a.jsonl")
        db.add(doc)
        db.flush()
        # 同一文档两个版本（各自 attempt 指向不同切块文件）→ 文档级只 1 行
        for vid, chunk_path in ((101, chunk_file1), (102, chunk_file2)):
            version = DocumentVersion(
                id=vid, document_id=doc.id, version_no=vid - 100,
                content_hash=f"h{vid}", mime_type="text/plain", bytes=42,
                file_extension="jsonl",
            )
            db.add(version)
            db.flush()
            db.add(DocumentProcessingAttempt(
                document_version_id=vid, index_revision_id=1, status="queryable",
                effective_config_snapshot={}, resource_snapshot={},
                fencing_token="00000000-0000-0000-0000-000000000000",
                trace=[{
                    "stage": "chunk", "status": "succeeded",
                    "artifacts": [{
                        "artifact_type": "chunk_output",
                        "storage_uri": None,
                        "metadata": {"file_path": str(chunk_path), "item_count": 3},
                    }],
                }],
            ))
        db.commit()
        data = gss.build_graph_status(db, page=1, page_size=10)

    assert data["total"] == 1  # 文档级分页：total = 文档数
    rows = [i for i in data["items"] if i.get("doc_id") == "d1"]
    assert len(rows) == 1
    assert rows[0]["graph"]["build_state_valid"] is True
    assert rows[0]["graph"]["live_entities"] == 1
    assert "build_states" in data and data["build_states"]["total"] == 1
    engine.dispose()


# ── 更新路径不清缓存（P0-2）：只抽变更块 ─────────────────────

class _RecordingCache:
    def __init__(self):
        self.invalidated: list = []

    async def invalidate_by_docs(self, doc_ids):
        self.invalidated.append(list(doc_ids))
        return 0


class _FakeExtractService:
    dry_run = False


@pytest.mark.asyncio
async def test_cleanup_keeps_cache_on_update_clears_on_delete(monkeypatch):
    from foundation.domains.graph.services.build.sync import (
        GraphSyncService,
        SyncItem,
    )

    ledger_deletes: list = []
    monkeypatch.setattr(
        "foundation.domains.graph.services.build.ledger.remove_document_entry",
        lambda op_id, doc_id: (ledger_deletes.append(doc_id), True)[1],
    )

    storage = InMemoryGraphStorage()
    cache = _RecordingCache()
    svc = GraphSyncService(
        extract_service=_FakeExtractService(),
        storage=storage,
        cache=cache,
        schema_version="v1",
        ledger_operation_id=9,
    )
    item = SyncItem(artifact_id="a1", doc_key="d.jsonl", doc_id="d1", state_doc_id="d1")

    # 更新路径（keep_state=True）：保留缓存与台账条目（重抽后整体重写）
    await svc._cleanup("kb", item, keep_state=True)
    assert cache.invalidated == []

    # 删除/清理路径：失效该文档缓存 + 删台账条目
    await svc._cleanup("kb", item, keep_state=False)
    assert cache.invalidated == [["d1"]]
    assert ledger_deletes == ["d1"]

"""流水线产物登记服务测试：登记/列表/下游校验/级联删除/存量回填"""

import pytest
from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact
from foundation.domains.pipeline.services.artifact_registry_service import (
    ArtifactRegistryService,
    register_artifact_safely,
)
from foundation.utils.datahub.file_util import (
    read_jsonl_file,
    write_jsonl_file,
)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel


@pytest.fixture
def session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'registry.db'}")
    SQLModel.metadata.create_all(engine, tables=[PipelineArtifact.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as s:
        yield s
    engine.dispose()


def _load_metadata(artifact_id, doc_id, doc_name="doc.txt", total=3):
    return {
        "id": artifact_id,
        "doc_id": doc_id,
        "doc_name": doc_name,
        "doc_category": "txt",
        "doc_size": 100,
        "timestamp": "2026-09-20T10:00:00",
        "source_type": "loading",
        "loading": {
            "loading_code": "text_loader",
            "loading_name": "文本加载器",
            "loading_params": {"encoding": "utf-8"},
            "loading_duration": 1.5,
            "total": total,
        },
    }


def _chunk_metadata(artifact_id, doc_id, doc_name="doc.txt", total=5):
    return {
        "id": artifact_id,
        "doc_id": doc_id,
        "doc_name": doc_name,
        "doc_category": "txt",
        "doc_size": 100,
        "timestamp": "2026-09-20T10:01:00",
        "source_type": "chunking",
        "chunk": {
            "chunk_code": "simple",
            "chunk_name": "递归切块",
            "chunk_params": {"chunk_size": 500},
            "chunk_duration": 0.4,
            "total": total,
        },
    }


def _embed_metadata(artifact_id, doc_id, doc_name="doc.txt", total=5):
    return {
        "id": artifact_id,
        "doc_id": doc_id,
        "doc_name": doc_name,
        "doc_category": "txt",
        "doc_size": 100,
        "timestamp": "2026-09-20T10:02:00",
        "source_type": "embedding",
        "embedding": {
            "provider_code": "alibaba_cloud",
            "provider_name": "阿里云",
            "embedding_model": "text-embedding-v4",
            "embedding_model_name": "通用文本向量 v4",
            "embedding_params": {"dimension": 1024},
            "embedding_duration": 2.0,
            "total": total,
        },
    }


def _write_artifact(dir_path, metadata):
    file_path = dir_path / f"{metadata['id']}.jsonl"
    write_jsonl_file(file_path, metadata, [{"content": "x"}])
    return file_path


class TestRegister:
    def test_register_load_artifact_extracts_stage_fields(self, session, tmp_path):
        file_path = _write_artifact(tmp_path, _load_metadata("load1", "doc1"))
        registry = ArtifactRegistryService(session)
        row = registry.register("load", _load_metadata("load1", "doc1"), file_path)

        assert row.id is not None
        assert row.stage == "load"
        assert row.artifact_id == "load1"
        assert row.doc_id == "doc1"
        assert row.item_count == 3
        assert row.stage_code == "text_loader"
        assert row.stage_name == "文本加载器"
        assert row.duration_seconds == 1.5
        assert row.file_size == file_path.stat().st_size
        assert row.upstream_artifact_id is None

    def test_register_chunk_with_upstream(self, session, tmp_path):
        file_path = _write_artifact(tmp_path, _chunk_metadata("chunk1", "doc1"))
        registry = ArtifactRegistryService(session)
        row = registry.register(
            "chunk", _chunk_metadata("chunk1", "doc1"), file_path,
            upstream_artifact_id="load1",
        )
        assert row.upstream_artifact_id == "load1"
        assert row.stage_code == "simple"
        assert row.item_count == 5

    def test_register_is_idempotent_by_artifact_id(self, session, tmp_path):
        file_path = _write_artifact(tmp_path, _load_metadata("load1", "doc1"))
        registry = ArtifactRegistryService(session)
        registry.register("load", _load_metadata("load1", "doc1"), file_path)
        # 同一产物重复登记（如重跑）不新增行
        registry.register("load", _load_metadata("load1", "doc1"), file_path)
        rows, total = registry.list_paginated("load")
        assert total == 1

    def test_register_rejects_incomplete_metadata(self, session, tmp_path):
        registry = ArtifactRegistryService(session)
        with pytest.raises(ValueError):
            registry.register("load", {"id": "x"}, tmp_path / "x.jsonl")

    def test_register_artifact_safely_skips_none_session(self, tmp_path):
        # session 为 None 时静默跳过（产物仍落盘，等待启动回填）
        register_artifact_safely(
            None, "load", _load_metadata("load1", "doc1"), tmp_path / "x.jsonl"
        )

    def test_register_artifact_safely_swallows_errors(self, session, tmp_path):
        # 登记失败只告警不抛出（不阻断流水线主流程）
        register_artifact_safely(
            session, "load", {"bad": "data"}, tmp_path / "x.jsonl"
        )


class TestListPaginated:
    def test_order_newest_first_and_search(self, session, tmp_path):
        registry = ArtifactRegistryService(session)
        for i, name in enumerate(["alpha_report", "beta_report", "alpha_notes"]):
            meta = _load_metadata(f"load{i}", f"doc{i}", doc_name=f"{name}.jsonl")
            registry.register("load", meta, _write_artifact(tmp_path, meta))

        rows, total = registry.list_paginated("load")
        assert total == 3
        # 后登记的排前面
        assert rows[0].artifact_id == "load2"

        rows, total = registry.list_paginated("load", search="alpha")
        assert total == 2
        assert {r.artifact_id for r in rows} == {"load0", "load2"}

    def test_stage_isolated(self, session, tmp_path):
        registry = ArtifactRegistryService(session)
        registry.register("load", _load_metadata("load1", "doc1"), _write_artifact(tmp_path, _load_metadata("load1", "doc1")))
        registry.register("chunk", _chunk_metadata("chunk1", "doc1"), _write_artifact(tmp_path, _chunk_metadata("chunk1", "doc1")))
        _, load_total = registry.list_paginated("load")
        _, chunk_total = registry.list_paginated("chunk")
        assert (load_total, chunk_total) == (1, 1)


class TestDownstreamAndDelete:
    def _build_chain(self, registry, tmp_path, doc_id="doc1"):
        registry.register(
            "load", _load_metadata("load1", doc_id),
            _write_artifact(_mkdir(tmp_path, "l"), _load_metadata("load1", doc_id)),
        )
        registry.register(
            "chunk", _chunk_metadata("chunk1", doc_id),
            _write_artifact(_mkdir(tmp_path, "c"), _chunk_metadata("chunk1", doc_id)),
            upstream_artifact_id="load1",
        )
        registry.register(
            "embed", _embed_metadata("embed1", doc_id),
            _write_artifact(_mkdir(tmp_path, "e"), _embed_metadata("embed1", doc_id)),
            upstream_artifact_id="chunk1",
        )

    def test_delete_blocked_by_downstream(self, session, tmp_path):
        registry = ArtifactRegistryService(session)
        self._build_chain(registry, tmp_path)

        load_row = registry.find_by_artifact_id("load1")
        ok, message, _ = registry.delete(load_row, cascade=False)
        assert not ok
        assert "下游产物" in message

        # 文件仍在
        assert registry.find_by_artifact_id("load1") is not None

    def test_delete_embed_leaf_allowed(self, session, tmp_path):
        registry = ArtifactRegistryService(session)
        self._build_chain(registry, tmp_path)

        embed_row = registry.find_by_artifact_id("embed1")
        embed_file = tmp_path / "e" / "embed1.jsonl"
        assert embed_file.exists()

        ok, message, cascade_deleted = registry.delete(embed_row)
        assert ok
        assert cascade_deleted == 0
        assert not embed_file.exists()
        assert registry.find_by_artifact_id("embed1") is None

    def test_cascade_delete_removes_downstream_files_and_rows(self, session, tmp_path):
        registry = ArtifactRegistryService(session)
        self._build_chain(registry, tmp_path)

        load_row = registry.find_by_artifact_id("load1")
        ok, _, cascade_deleted = registry.delete(load_row, cascade=True)
        assert ok
        assert cascade_deleted == 2  # chunk + embed

        assert not (tmp_path / "l" / "load1.jsonl").exists()
        assert not (tmp_path / "c" / "chunk1.jsonl").exists()
        assert not (tmp_path / "e" / "embed1.jsonl").exists()
        for artifact_id in ("load1", "chunk1", "embed1"):
            assert registry.find_by_artifact_id(artifact_id) is None

    def test_count_downstream_counts_same_doc_only(self, session, tmp_path):
        registry = ArtifactRegistryService(session)
        self._build_chain(registry, tmp_path, doc_id="doc1")
        registry.register("chunk", _chunk_metadata("chunk9", "doc2"), _write_artifact(_mkdir(tmp_path, "c2"), _chunk_metadata("chunk9", "doc2")))

        load_row = registry.find_by_artifact_id("load1")
        counts = registry.count_downstream(load_row)
        assert counts == {"chunk": 1, "embed": 1}


def _mkdir(tmp_path, name):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    return d


class TestBackfill:
    def test_backfill_registers_unregistered_files_only(self, session, tmp_path):
        load_dir = _mkdir(tmp_path, "loaded_document")
        chunk_dir = _mkdir(tmp_path, "chunked_document")
        _write_artifact(load_dir, _load_metadata("load1", "doc1"))
        _write_artifact(chunk_dir, _chunk_metadata("chunk1", "doc1"))
        # 无关文件应被跳过
        (load_dir / "notes.txt").write_text("hello")

        registry = ArtifactRegistryService(session)
        registered = registry.backfill_dirs({"load": load_dir, "chunk": chunk_dir})
        assert registered == 2

        _, load_total = registry.list_paginated("load")
        _, chunk_total = registry.list_paginated("chunk")
        assert (load_total, chunk_total) == (1, 1)

        # 幂等：再次回填为 0
        assert registry.backfill_dirs({"load": load_dir, "chunk": chunk_dir}) == 0

    def test_backfill_skips_invalid_metadata(self, session, tmp_path):
        load_dir = _mkdir(tmp_path, "loaded_document")
        (load_dir / "broken.jsonl").write_text("not json\n")

        registry = ArtifactRegistryService(session)
        assert registry.backfill_dirs({"load": load_dir}) == 0

    def test_backfilled_content_roundtrip(self, session, tmp_path):
        load_dir = _mkdir(tmp_path, "loaded_document")
        meta = _load_metadata("load1", "doc1")
        _write_artifact(load_dir, meta)

        registry = ArtifactRegistryService(session)
        registry.backfill_dirs({"load": load_dir})

        row = registry.find_latest_load_by_doc_id("doc1")
        assert row is not None
        # 登记行可还原读取原文件
        data = read_jsonl_file(row.file_path)
        assert data["metadata"]["loading"]["loading_code"] == "text_loader"


class TestFindLatestLoadByDocId:
    def test_returns_newest_for_doc(self, session, tmp_path):
        registry = ArtifactRegistryService(session)
        registry.register("load", _load_metadata("a1", "doc1"), _write_artifact(_mkdir(tmp_path, "d1"), _load_metadata("a1", "doc1")))
        registry.register("load", _load_metadata("a2", "doc1"), _write_artifact(_mkdir(tmp_path, "d2"), _load_metadata("a2", "doc1")))
        registry.register("load", _load_metadata("a3", "doc2"), _write_artifact(_mkdir(tmp_path, "d3"), _load_metadata("a3", "doc2")))

        row = registry.find_latest_load_by_doc_id("doc1")
        assert row.artifact_id == "a2"

    def test_returns_none_for_unknown_doc(self, session):
        registry = ArtifactRegistryService(session)
        assert registry.find_latest_load_by_doc_id("missing") is None


def test_list_documents_paginated_dedupes_by_doc_id(session, tmp_path):
    """P0-6：构建页按「文档」分页——每 doc_id 取最新产物，total=文档数。"""
    registry = ArtifactRegistryService(session)
    for aid, did in [("c1", "dA"), ("c2", "dA"), ("c3", "dB")]:
        meta = _chunk_metadata(aid, did, doc_name=f"{did}.txt")
        registry.register("chunk", meta, _write_artifact(tmp_path, meta))

    rows, total = registry.list_documents_paginated("chunk", page=1, page_size=10)
    assert total == 2
    assert {r.doc_id for r in rows} == {"dA", "dB"}
    latest_a = next(r for r in rows if r.doc_id == "dA")
    assert latest_a.artifact_id == "c2"  # 每文档取最新产物

    page1, total1 = registry.list_documents_paginated("chunk", page=1, page_size=1)
    page2, _ = registry.list_documents_paginated("chunk", page=2, page_size=1)
    assert total1 == 2 and len(page1) == 1 and len(page2) == 1
    assert page1[0].doc_id != page2[0].doc_id

    _, searched = registry.list_documents_paginated("chunk", search="dA")
    assert searched == 1

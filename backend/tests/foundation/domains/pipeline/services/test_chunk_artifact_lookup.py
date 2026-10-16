"""图谱输入解析单测（阶段 3 · kb_pipeline_artifacts 退役）。

document_version_ids → 「最新非删除 attempt 的 trace.stage=chunk 产物」
→ 切块文件投影：storage_uri 优先 / metadata.file_path 兜底、
无 trace 或文件缺失跳过、doc_id 取自切块 JSONL 首行 metadata。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
)
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.services.chunk_artifact_lookup import (
    list_chunk_documents,
    resolve_chunk_artifacts,
)

_FENCING = "00000000-0000-0000-0000-000000000000"


def _write_chunk_jsonl(path: Path, doc_id: str, artifact_id: str, rows: int = 2) -> Path:
    meta = {
        "type": "metadata",
        "id": artifact_id,
        "doc_id": doc_id,
        "doc_name": f"{artifact_id}.jsonl",
        "chunk": {"chunk_code": "simple", "chunk_name": "通用切块", "total": rows},
    }
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
        for i in range(1, rows + 1):
            fh.write(json.dumps(
                {"type": "document", "id": f"{artifact_id}_{i}", "content": f"第{i}块"},
                ensure_ascii=False,
            ) + "\n")
    return path


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'lookup.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(
        engine,
        tables=[
            KnowledgeDocument.__table__,
            DocumentVersion.__table__,
            DocumentProcessingAttempt.__table__,
        ],
    )
    factory = sessionmaker(bind=engine)
    session = factory()
    yield session
    session.close()
    engine.dispose()


def _seed_doc_with_version(db, title: str, version_id: int) -> int:
    doc = KnowledgeDocument(knowledge_base_id=1, title=title)
    db.add(doc)
    db.flush()
    db.add(DocumentVersion(
        id=version_id, document_id=doc.id, version_no=1,
        content_hash=f"h{version_id}", mime_type="text/plain", bytes=10,
        file_extension="txt",
    ))
    db.commit()
    return doc.id


def _add_attempt(
    db, version_id: int, attempt_id: int, trace, *, deleted: bool = False
) -> None:
    db.add(DocumentProcessingAttempt(
        id=attempt_id, document_version_id=version_id, index_revision_id=1,
        status="queryable", effective_config_snapshot={}, resource_snapshot={},
        fencing_token=_FENCING, trace=trace, deleted_flag=deleted,
    ))
    db.commit()


def test_resolve_prefers_latest_attempt_and_storage_uri(db, tmp_path):
    chunk_v1 = _write_chunk_jsonl(tmp_path / "v1.jsonl", "doc-a", "art-a1")
    chunk_v2 = _write_chunk_jsonl(tmp_path / "v2.jsonl", "doc-a", "art-a2")
    _seed_doc_with_version(db, "a.txt", 201)
    # 旧 attempt：仅 metadata.file_path（历史行为空 storage_uri）
    _add_attempt(db, 201, 1, [{
        "stage": "chunk", "status": "succeeded",
        "artifacts": [{
            "artifact_type": "chunk_output", "storage_uri": None,
            "metadata": {"file_path": str(chunk_v1), "item_count": 2},
        }],
    }])
    # 新 attempt（最新）：storage_uri 直接落物理地址
    _add_attempt(db, 201, 2, [{
        "stage": "chunk", "status": "succeeded",
        "artifacts": [{
            "artifact_type": "chunk_output", "storage_uri": str(chunk_v2),
            "metadata": {"item_count": 2},
        }],
    }])

    artifacts = resolve_chunk_artifacts(db, [201])

    assert len(artifacts) == 1
    assert artifacts[0]["file_path"] == str(chunk_v2)
    assert artifacts[0]["artifact_id"] == "art-a2"
    assert artifacts[0]["doc_id"] == "doc-a"  # 取自切块 JSONL 首行 metadata


def test_resolve_skips_versions_without_trace_or_missing_file(db, tmp_path):
    vanished = tmp_path / "gone.jsonl"
    _write_chunk_jsonl(vanished, "doc-g", "art-g1")
    vanished.unlink()  # 文件已不存在
    _seed_doc_with_version(db, "no-trace.txt", 301)
    _seed_doc_with_version(db, "gone.txt", 302)
    _add_attempt(db, 302, 3, [{
        "stage": "chunk", "status": "succeeded",
        "artifacts": [{
            "artifact_type": "chunk_output", "storage_uri": str(vanished),
            "metadata": {},
        }],
    }])
    db.commit()

    # 301 无 attempt / 302 文件消失 / 999 版本不存在 / "x" 非法 ID → 全部跳过
    assert resolve_chunk_artifacts(db, [301, 302, 999, "x"]) == []


def test_resolve_ignores_deleted_attempt_and_other_stages(db, tmp_path):
    chunk = _write_chunk_jsonl(tmp_path / "ok.jsonl", "doc-b", "art-b1")
    _seed_doc_with_version(db, "b.txt", 401)
    _add_attempt(
        db, 401, 4,
        [
            {"stage": "parse", "status": "succeeded", "artifacts": [
                {"artifact_type": "parse_output", "storage_uri": "/tmp/parse.jsonl",
                 "metadata": {}},
            ]},
            {"stage": "chunk", "status": "succeeded", "artifacts": [
                {"artifact_type": "chunk_output", "storage_uri": str(chunk),
                 "metadata": {}},
            ]},
        ],
        deleted=True,
    )

    assert resolve_chunk_artifacts(db, [401]) == []


def test_list_chunk_documents_document_level_and_search(db, tmp_path):
    chunk_a = _write_chunk_jsonl(tmp_path / "a.jsonl", "doc-a", "art-a")
    chunk_b = _write_chunk_jsonl(tmp_path / "b.jsonl", "doc-b", "art-b")
    _seed_doc_with_version(db, "年报.txt", 501)
    _seed_doc_with_version(db, "周报.txt", 502)
    _add_attempt(db, 501, 5, [{
        "stage": "chunk", "status": "succeeded",
        "artifacts": [{
            "artifact_type": "chunk_output", "storage_uri": str(chunk_a),
            "metadata": {"item_count": 2},
        }],
    }])
    _add_attempt(db, 502, 6, [{
        "stage": "chunk", "status": "succeeded",
        "artifacts": [{
            "artifact_type": "chunk_output", "storage_uri": str(chunk_b),
            "metadata": {"item_count": 2},
        }],
    }])

    rows, total = list_chunk_documents(db, page=1, page_size=10)
    assert total == 2
    by_doc = {r["doc_id"]: r for r in rows}
    assert set(by_doc) == {"doc-a", "doc-b"}
    assert by_doc["doc-a"]["file_path"] == str(chunk_a)
    assert by_doc["doc-a"]["chunk_total"] == 2  # JSONL metadata.chunk.total 优先
    assert by_doc["doc-a"]["doc_category"] == "txt"

    # 标题搜索命中
    rows, total = list_chunk_documents(db, page=1, page_size=10, search="年报")
    assert total == 1
    assert rows[0]["doc_id"] == "doc-a"

    # 分页
    rows, total = list_chunk_documents(db, page=2, page_size=1)
    assert total == 2 and len(rows) == 1

"""KB 加工 Trace 视图测试：attempt.trace 元素 → KBStageRunView（含 artifacts 透传）。

产物口径：trace[stage].artifacts = [{artifact_type, storage_uri, metadata}]，
由 DAG 编排器在阶段成功后追加（parse/chunk/embed/vector_index）；
视图层原样透传，前端据此渲染各阶段产物与数量。
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
)
from server.routers.pipeline.kb_document_router import (
    _chunk_effective_of,
    _stage_runs_from_trace,
)


def test_stage_runs_from_trace_passes_artifacts():
    attempt = DocumentProcessingAttempt(
        document_version_id=1,
        index_revision_id=1,
        fencing_token=uuid.uuid4(),
        effective_config_snapshot={},
        resource_snapshot={},
        trace=[
            {
                "stage": "chunk",
                "status": "succeeded",
                "progress": 100,
                "retry_count": 0,
                "artifacts": [
                    {
                        "artifact_type": "chunk_output",
                        "storage_uri": "/tmp/chunks/9f2c.jsonl",
                        "metadata": {"item_count": 42, "strategy": "simple"},
                    }
                ],
            },
            {"stage": "embed", "status": "queued", "progress": 0, "retry_count": 0, "artifacts": []},
            # 容错：artifacts 非列表时按空处理，元素非字典时过滤
            {
                "stage": "parse",
                "status": "running",
                "progress": 30,
                "retry_count": 0,
                "artifacts": "not-a-list",
            },
            {
                "stage": "vector_index",
                "status": "succeeded",
                "progress": 100,
                "retry_count": 0,
                "artifacts": [
                    {"artifact_type": "vector_index_output", "storage_uri": None,
                     "metadata": {"stored_count": 42, "collection": "kb_1_r3"}},
                    "garbage-entry",
                ],
            },
        ],
    )

    runs = _stage_runs_from_trace(attempt)
    assert [r.stage for r in runs] == ["chunk", "embed", "parse", "vector_index"]

    # chunk：产物与数量 metadata 原样透传
    assert runs[0].artifacts == [
        {
            "artifact_type": "chunk_output",
            "storage_uri": "/tmp/chunks/9f2c.jsonl",
            "metadata": {"item_count": 42, "strategy": "simple"},
        }
    ]
    # embed：空产物列表
    assert runs[1].artifacts == []
    # parse：非列表 artifacts 容错为空
    assert runs[2].artifacts == []
    # vector_index：非字典元素被过滤，合法条目保留（stored_count 数量口径）
    assert runs[3].artifacts == [
        {
            "artifact_type": "vector_index_output",
            "storage_uri": None,
            "metadata": {"stored_count": 42, "collection": "kb_1_r3"},
        }
    ]


def _attempt_with_chunk_trace(chunk_artifact: dict) -> DocumentProcessingAttempt:
    return DocumentProcessingAttempt(
        document_version_id=1,
        index_revision_id=1,
        fencing_token=uuid.uuid4(),
        effective_config_snapshot={},
        resource_snapshot={},
        trace=[
            {
                "stage": "chunk",
                "status": "succeeded",
                "progress": 100,
                "retry_count": 0,
                "artifacts": [chunk_artifact],
            }
        ],
    )


def test_chunk_effective_prefers_trace_frozen_params(tmp_path: Path):
    """新 Attempt：metadata.chunk_params 已冻结进 trace，不读产物文件。"""
    artifact = {
        "artifact_type": "chunk_output",
        "storage_uri": str(tmp_path / "missing-on-disk.jsonl"),
        "metadata": {
            "item_count": 12322,
            "strategy": "simple",
            "chunk_params": {"chunk_size": 1000, "chunk_overlap": 200},
        },
    }
    eff = _chunk_effective_of(_attempt_with_chunk_trace(artifact))
    assert eff is not None
    assert eff.chunk_code == "simple"
    assert eff.chunk_params == {"chunk_size": 1000, "chunk_overlap": 200}


def test_chunk_effective_falls_back_to_file_header(tmp_path: Path):
    """历史 Attempt：trace metadata 缺 chunk_params → 读产物 JSONL 首行 metadata。"""
    artifact_file = tmp_path / "legacy.jsonl"
    header = {
        "type": "metadata",
        "id": "artifact-1",
        "doc_id": "doc-1",
        "chunk": {
            "chunk_code": "simple",
            "chunk_name": "递归切块",
            "chunk_params": {"chunk_size": 512, "chunk_overlap": 64},
            "total": 7,
        },
    }
    artifact_file.write_text(
        json.dumps(header, ensure_ascii=False) + "\n" + json.dumps({"type": "document", "id": "doc1_1", "content": "x"}),
        encoding="utf-8",
    )
    artifact = {
        "artifact_type": "chunk_output",
        "storage_uri": str(artifact_file),
        "metadata": {"item_count": 7, "strategy": "simple"},
    }
    eff = _chunk_effective_of(_attempt_with_chunk_trace(artifact))
    assert eff is not None
    assert eff.chunk_code == "simple"
    assert eff.chunk_name == "递归切块"
    assert eff.chunk_params == {"chunk_size": 512, "chunk_overlap": 64}
    assert eff.total == 7


def test_chunk_effective_none_when_artifact_missing(tmp_path: Path):
    """产物文件不在盘且 metadata 无参数 → 返回 None（前端回退冻结快照口径）。"""
    artifact = {
        "artifact_type": "chunk_output",
        "storage_uri": str(tmp_path / "gone.jsonl"),
        "metadata": {"item_count": 7, "strategy": "simple"},
    }
    assert _chunk_effective_of(_attempt_with_chunk_trace(artifact)) is None

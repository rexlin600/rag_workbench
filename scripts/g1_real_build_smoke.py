"""G1 真实构建冒烟（离线 LLM 配置 + 真实 Neo4j/Postgres）。

采样运行图谱同步（文档级）：plan → GraphSyncService.run，写入 graph_id=collection，
并打印 plan/结果/二次运行（应 skip、0 token）。用于 G1「采样构建跑通 + 增量/缓存」验收。

用法：
  cd src/rag_workbench && uv run python ../../scripts/g1_real_build_smoke.py \
      --file-path "/path/xxx_chunk.jsonl" --collection knowledge_news_v2 --max-windows 100
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rag_workbench.core.config import config  # noqa: E402,F401
from rag_workbench.core.database import AsyncSessionLocal  # noqa: E402
from rag_workbench.engine.graph.factory import GraphStorageFactory  # noqa: E402
from rag_workbench.models.llm_config import LLMConfig  # noqa: E402
from rag_workbench.rag.services.graph.graph_extract_service import (  # noqa: E402
    GraphExtractService,
    load_chunk_rows,
)
from rag_workbench.rag.services.graph.graph_sync_service import (  # noqa: E402
    GraphSyncService,
    content_hash_of_chunk_artifact,
    load_build_states,
    plan_sync,
)
from rag_workbench.rag.services.graph.llm_response_cache import LlmResponseCache  # noqa: E402
from rag_workbench.rag.services.graph.ontology_loader import (  # noqa: E402
    load_ontology_terms,
)
from rag_workbench.utils.runtime_paths_util import TEMP_DIR  # noqa: E402

PROVIDERS = {
    "DeepSeek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY", "deepseek-chat"),
    "Alibaba": (
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "DASHSCOPE_API_KEY",
        "qwen-plus",
    ),
}


def _build_llm(provider: str, model: str | None) -> LLMConfig:
    base_url, key_env, default_model = PROVIDERS[provider]
    if not os.getenv(key_env):
        raise SystemExit(f"环境变量 {key_env} 未设置")
    name = model or default_model
    return LLMConfig(
        provider=provider, provider_display_name=provider,
        model_name=name, model_display_name=name, model_type="chat",
        base_url=base_url, api_key_env=key_env, auth_type="bearer",
        max_output_tokens=8192, is_enabled=True,
        default_parameters={"temperature": 0, "max_tokens": 4096},
    )


def _slice(file_path: str, n: int) -> str:
    if n <= 0:
        return file_path
    _, rows = load_chunk_rows(file_path)
    if len(rows) <= n:
        return file_path
    src = Path(file_path)
    dst = TEMP_DIR / f"smoke_slice_{n}_{src.stem}{src.suffix}"
    with open(src, encoding="utf-8") as f:
        meta_line = f.readline()
    with open(dst, "w", encoding="utf-8") as out:
        out.write(meta_line)
        for r in rows[:n]:
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
    return str(dst)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file-path", required=True)
    parser.add_argument("--collection", default="knowledge_news_v2")
    parser.add_argument("--provider", default="DeepSeek", choices=list(PROVIDERS))
    parser.add_argument("--model", default=None)
    parser.add_argument("--max-windows", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--passes", type=int, default=1, help="连续同步轮数（>1 验证 skip/0 token）")
    parser.add_argument("--mode", default="incremental", choices=["incremental", "rebuild"])
    args = parser.parse_args()

    file_path = _slice(args.file_path, args.max_windows)
    terms = load_ontology_terms()
    service = GraphExtractService(
        llm_config=_build_llm(args.provider, args.model),
        template_system="", template_user="",
        entity_types=terms["entity_types"], relation_types=terms["relation_types"],
        adapter=GraphStorageFactory.get_adapter("neo4j", {}),
        cache=LlmResponseCache(AsyncSessionLocal),
        dry_run=False, concurrency=args.concurrency,
        progress=lambda d, t, m: print(f"[{d}/{t}] {m}", flush=True),
    )
    storage = GraphStorageFactory.get_storage("neo4j", {})
    doc_id, rows = load_chunk_rows(file_path)
    content_hash = content_hash_of_chunk_artifact(file_path)
    artifacts = [{
        "artifact_id": "smoke", "doc_name": Path(file_path).name,
        "doc_id": doc_id, "file_path": file_path,
    }]
    print(f"file={file_path} doc_id={doc_id} rows={len(rows)} hash={content_hash[:8]} collection={args.collection}")

    for p in range(args.passes):
        states = load_build_states(storage, args.collection)
        items = plan_sync(states, artifacts, service.schema_version(), mode=args.mode)
        print(f"pass {p+1} plan: " + json.dumps([{"a": i.action, "r": i.reason} for i in items], ensure_ascii=False))
        sync = GraphSyncService(
            extract_service=service, storage=storage,
            cache=LlmResponseCache(AsyncSessionLocal),
            schema_version=service.schema_version(),
        )
        res = await sync.run(args.collection, items)
        d = res.to_dict()
        print("pass %d result: %s" % (p + 1, json.dumps({
            k: d.get(k) for k in ("entities", "relations", "llm_tokens", "cache_hits", "skipped", "cleaned", "failed")
        }, ensure_ascii=False)))
        print("pass %d items: %s" % (p + 1, json.dumps(res.items, ensure_ascii=False)))


if __name__ == "__main__":
    asyncio.run(main())

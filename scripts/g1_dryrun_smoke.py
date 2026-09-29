"""G1 dry-run 冒烟（离线 LLM 配置，不依赖 Postgres/Neo4j）。

对本地切块产物抽前 10 块真实调用 LLM，只出样例与报价、不入图，
用于 G0「dry-run 冒烟」：确认新提示词产出容器/领域关系、quote 有值、time 有值、埋点计数正常。

用法：
  cd src/rag_workbench && uv run python ../../scripts/g1_dryrun_smoke.py \
      --file-path "/path/to/xxx_chunk.jsonl" [--provider DeepSeek|Alibaba] [--model deepseek-chat]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rag_workbench.core.config import config  # noqa: E402,F401  (触发 .env 加载)
from rag_workbench.models.llm_config import LLMConfig  # noqa: E402
from rag_workbench.rag.services.graph.graph_extract_service import (  # noqa: E402
    GraphExtractService,
)
from rag_workbench.rag.services.graph.ontology_loader import (  # noqa: E402
    load_ontology_terms,
)

PROVIDERS = {
    "DeepSeek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY", "deepseek-chat"),
    "Alibaba": (
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "DASHSCOPE_API_KEY",
        "qwen-plus",
    ),
}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file-path", required=True, help="本地切块产物 JSONL")
    parser.add_argument("--provider", default="DeepSeek", choices=list(PROVIDERS))
    parser.add_argument("--model", default=None)
    parser.add_argument("--collection", default="knowledge_news_smoke")
    parser.add_argument("--concurrency", type=int, default=2)
    args = parser.parse_args()

    base_url, key_env, default_model = PROVIDERS[args.provider]
    if not os.getenv(key_env):
        raise SystemExit(f"环境变量 {key_env} 未设置（检查 src/rag_workbench/.env）")
    model = args.model or default_model
    llm = LLMConfig(
        provider=args.provider,
        provider_display_name=args.provider,
        model_name=model,
        model_display_name=model,
        model_type="chat",
        base_url=base_url,
        api_key_env=key_env,
        auth_type="bearer",
        max_output_tokens=8192,
        is_enabled=True,
        default_parameters={"temperature": 0, "max_tokens": 4096},
    )
    terms = load_ontology_terms()
    print(
        f"LLM={args.provider}/{model} | 词表: 实体 {len(terms['entity_types'])} / 关系 {len(terms['relation_types'])}"
    )
    service = GraphExtractService(
        llm_config=llm,
        template_system="",
        template_user="",
        entity_types=terms["entity_types"],
        relation_types=terms["relation_types"],
        adapter=None,
        cache=None,
        dry_run=True,
        concurrency=args.concurrency,
        progress=lambda d, t, m: print(f"[{d}/{t}] {m}", flush=True),
    )
    result = await service.run(args.file_path, args.collection)
    keys = (
        "windows_total", "windows_done", "windows_failed",
        "entities", "relations", "llm_tokens", "cache_hits", "counts", "artifact_path",
    )
    print("RESULT " + json.dumps({k: result.get(k) for k in keys}, ensure_ascii=False))

    path = result.get("artifact_path")
    if path:
        rels, ents = [], []
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                if row.get("type") == "relation":
                    rels.append(row)
                elif row.get("type") == "entity":
                    ents.append(row)
        print("--- 关系样例（谓词 | quote）---")
        for r in rels[:15]:
            print(f"  {r.get('relation_type')} | {r.get('quote')}")
        print("--- 实体样例（名 | 类型 | quote | time）---")
        for e in ents[:15]:
            print(f"  {e.get('name')} | {e.get('entity_type')} | {e.get('quote')} | {e.get('time') or {}}")


if __name__ == "__main__":
    asyncio.run(main())

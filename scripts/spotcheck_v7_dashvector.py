"""对 V7 随机抽 20 题做 DashVector 召回核对：参考答案用词是否出现在 Top-5 原文中。"""
from __future__ import annotations

import json
import os
import random
import re
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / "src" / "rag_workbench" / ".env")

import dashvector
from dashscope import TextEmbedding

ITEMS = json.loads((ROOT / "sql" / "eval_golden_query_v7.json").read_text(encoding="utf-8"))["items"]
PUNCT = re.compile(r"[\s\W_]+", re.UNICODE)
STOP = set("的了是在有和与为等把被这那他她其就都还也着过来去到得".split())


def terms(text: str) -> list[str]:
    compact = PUNCT.sub("", text)
    return [compact[i : i + 2] for i in range(0, len(compact) - 1, 2) if compact[i : i + 2] not in STOP]


def embed(text: str) -> list[float]:
    resp = TextEmbedding.call(model="text-embedding-v4", input=text, dimension=1024)
    if resp.status_code != 200:
        raise RuntimeError(resp)
    return resp.output["embeddings"][0]["embedding"]


def main() -> None:
    sample = random.Random(9).sample(ITEMS, 20)
    client = dashvector.Client(
        api_key=os.environ["DASHVECTOR_API_KEY"],
        endpoint=os.environ["DASHVECTOR_ENDPOINT"],
    )
    col = client.get("story")
    hit = 0
    for i, it in enumerate(sample, 1):
        vec = embed(it["question"])
        resp = col.query(vector=vec, topk=5)
        docs = resp.output or []
        ctx = "\n".join(str((d.fields or {}).get("content", "")) for d in docs)
        ts = [t for t in terms(it["ground_truth"]) if t not in STOP]
        cov = (sum(t in ctx for t in ts) / len(ts)) if ts else 0.0
        ok = cov >= 0.45 and bool(docs)
        hit += int(ok)
        print(f"{i:02d} {'OK' if ok else 'LOW'} cov={cov:.2f} n={len(docs)} {it['difficulty']} {it['question']}")
    print(f"dashvector_spotcheck {hit}/20")


if __name__ == "__main__":
    main()

"""补齐 V7 简单/困难缺口：换一批未用过的原文段落定向出题。"""
from __future__ import annotations

import asyncio
import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / "src" / "rag_workbench" / ".env")

import os

from openai import AsyncOpenAI

from build_golden_query_v7 import (
    NOVEL_PATH,
    OUT_PATH,
    RAW_PATH,
    SEED_PATH,
    CATEGORIES,
    QUOTA,
    coverage,
    fill_quota,
    load_seed,
    local_spotcheck,
    normalize_q,
    pack_passages,
    pick_passages,
    split_chapters,
    valid_item,
    fact_score,
)

HARD_HINT = re.compile(r"\d|[一二三四五六七八九十百千]层|必须|只有|顶多|至少|不到|三年|百年|千里")
BANNED_Q = re.compile(
    r"(如果|假如|假设|要是|若是他没|会不会|你觉得|请继续|上一题|下一题|反事实|上下文未提及|是否仍有可能|展开讲讲|多轮)"
)


def valid_easy(item: Dict[str, Any], passage: str) -> Dict[str, Any] | None:
    q = (item.get("question") or "").strip()
    gt = (item.get("ground_truth") or "").strip()
    cat = (item.get("category") or "").strip()
    if not q or not gt or cat not in CATEGORIES:
        return None
    if BANNED_Q.search(q) or BANNED_Q.search(gt):
        return None
    if not (8 <= len(q) <= 70 and 12 <= len(gt) <= 200):
        return None
    if coverage(gt, passage) < 0.55:
        return None
    kws = item.get("expected_keywords") or ""
    if isinstance(kws, list):
        kws = ",".join(str(x) for x in kws)
    return {
        "category": cat,
        "difficulty": "简单",
        "question": q,
        "ground_truth": gt,
        "expected_keywords": str(kws).strip(),
        "source": "原著正文",
        "remark": item.get("remark") or f"出处：{item.get('chapter', '')}",
    }


def used_questions() -> set[str]:
    keys = set()
    if RAW_PATH.exists():
        for line in RAW_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip():
                keys.add(normalize_q(json.loads(line).get("question", "")))
    for it in load_seed():
        keys.add(normalize_q(it["question"]))
    return keys


def pick_unused(passages: List[Dict[str, str]], used_text: set[str], limit: int, hard: bool) -> List[Dict[str, str]]:
    pool = []
    for p in passages:
        t = p["text"]
        if t in used_text:
            continue
        if len(t) < 200 or len(t) > 1200:
            continue
        if hard and (fact_score(t) < 4 or not HARD_HINT.search(t)):
            continue
        if not hard and fact_score(t) < 2:
            continue
        pool.append(p)
    rnd = random.Random(21)
    if hard:
        pool.sort(key=lambda x: fact_score(x["text"]), reverse=True)
        return pool[:limit]
    rnd.shuffle(pool)
    return pool[:limit]


EASY_PROMPT = """你是 RAG 评测出题员。只根据【原文】出【简单】单跳事实题。
规则：
1. 每段出 2 题，各问一个原文写明的人物/地点/物品/功法/门派事实。
2. 参考答案必须几乎整句改写自原文，尽量保留原文用词，禁止外部知识。
3. 禁止如果/假设/多轮/拒答。问句不要套话。
4. category 只能是：人物认知、修炼体系、功法技能、门派势力、法宝道具、地理场景、丹药炼制、情节剧情、细节辨析。
5. difficulty 必须是「简单」。
只输出 JSON 数组，字段：question, ground_truth, category, difficulty, expected_keywords。
"""

HARD_PROMPT = """你是 RAG 评测出题员。只根据【原文】出【困难】单跳事实题。
规则：
1. 每段 1 题，必须问原文写明的数字、条件、对比或因果，仍是单跳、同段可答。
2. 参考答案 1-2 句，必须能被这段原文直接覆盖，禁止外部知识。
3. 禁止如果/假设/多轮/拒答。
4. category 只能是：人物认知、修炼体系、功法技能、门派势力、法宝道具、地理场景、丹药炼制、情节剧情、细节辨析。
5. difficulty 必须是「困难」。
只输出 JSON 数组，字段：question, ground_truth, category, difficulty, expected_keywords。
"""


async def gen_batch(client: AsyncOpenAI, passages: List[Dict[str, str]], prompt: str, force_diff: str) -> List[Dict[str, Any]]:
    blocks = [f"### 段落{i}（{p['chapter']}）\n{p['text'][:1100]}" for i, p in enumerate(passages, 1)]
    resp = await client.chat.completions.create(
        model="qwen3.6-flash",
        temperature=0.2,
        max_tokens=1400,
        extra_body={"enable_thinking": False},
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": "\n\n".join(blocks)},
        ],
    )
    text = (resp.choices[0].message.content or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    m = re.search(r"\[.*\]", text, flags=re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        item["difficulty"] = force_diff
        best, best_c = passages[0], -1.0
        for p in passages:
            c = coverage(str(item.get("ground_truth") or ""), p["text"])
            if c > best_c:
                best, best_c = p, c
        item["chapter"] = best["chapter"]
        cleaned = valid_easy(item, best["text"]) if force_diff == "简单" else valid_item(item, best["text"])
        if cleaned:
            out.append(cleaned)
    return out


async def run_pass(passages: List[Dict[str, str]], prompt: str, force_diff: str, want: int) -> int:
    if want <= 0 or not passages:
        return 0
    client = AsyncOpenAI(
        api_key=os.environ["DASHSCOPE_API_KEY"],
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )
    keys = used_questions()
    sem = asyncio.Semaphore(6)
    batches = [passages[i : i + 6] for i in range(0, len(passages), 6)]
    added = 0

    async def one(batch: List[Dict[str, str]]) -> List[Dict[str, Any]]:
        async with sem:
            try:
                return await gen_batch(client, batch, prompt, force_diff)
            except Exception as e:
                print("llm_err", type(e).__name__, e)
                return []

    for i in range(0, len(batches), 16):
        if added >= want:
            break
        wave = batches[i : i + 16]
        results = await asyncio.gather(*[one(b) for b in wave])
        with RAW_PATH.open("a", encoding="utf-8") as f:
            for items in results:
                for it in items:
                    qn = normalize_q(it["question"])
                    if not qn or qn in keys:
                        continue
                    keys.add(qn)
                    f.write(json.dumps(it, ensure_ascii=False) + "\n")
                    added += 1
        print(f"{force_diff} wave {i // 16 + 1} added={added}/{want} raw={len(keys)}", flush=True)
    return added


def pack_and_write() -> None:
    raw = []
    if RAW_PATH.exists():
        raw = [json.loads(l) for l in RAW_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    packed = fill_quota(list(load_seed()) + raw)
    novel = NOVEL_PATH.read_text(encoding="utf-8")
    local_spotcheck(packed, novel)
    payload = {
        "name": "凡人修仙传 Golden Query V7",
        "description": (
            "在 V6 单跳事实题原则上扩容。题目由原著正文切段生成，"
            "参考答案须被同一段原文覆盖；已剔除虚构、反事实、多轮和拒答诱导题。"
        ),
        "items": packed,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT_PATH, "n", len(packed), dict(Counter(i["difficulty"] for i in packed)))


async def main() -> None:
    random.seed(21)
    novel = NOVEL_PATH.read_text(encoding="utf-8")
    chapters = split_chapters(novel)
    all_passages = pack_passages(chapters)
    used_text = {p["text"] for p in pick_passages(all_passages, limit=2400)}
    # 上一轮补题用过的简单段（同样随机种子）不再重复请求
    used_text |= {p["text"] for p in pick_unused(all_passages, used_text, limit=2214, hard=False)}

    raw = [json.loads(l) for l in RAW_PATH.read_text(encoding="utf-8").splitlines() if l.strip()] if RAW_PATH.exists() else []
    have = Counter(x["difficulty"] for x in raw)
    have["简单"] += sum(1 for x in load_seed() if x["difficulty"] == "简单")
    have["困难"] += sum(1 for x in load_seed() if x["difficulty"] == "困难")
    need_easy = max(0, QUOTA["简单"] - have["简单"] + 80)
    need_hard = max(0, QUOTA["困难"] - have["困难"] + 40)
    print("have", dict(have), "need_easy", need_easy, "need_hard", need_hard)

    easy_ps = pick_unused(all_passages, used_text, limit=min(4200, max(need_easy, 1) * 4), hard=False)
    hard_ps = pick_unused(all_passages, used_text | {p["text"] for p in easy_ps}, limit=min(800, max(need_hard, 1) * 6), hard=True)
    if need_hard <= 0:
        hard_ps = []
    print("easy_ps", len(easy_ps), "hard_ps", len(hard_ps))

    await run_pass(easy_ps, EASY_PROMPT, "简单", need_easy)
    await run_pass(hard_ps, HARD_PROMPT, "困难", need_hard)
    pack_and_write()


if __name__ == "__main__":
    asyncio.run(main())

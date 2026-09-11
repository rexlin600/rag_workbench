"""从本地原著正文生成 Golden Query V7，并按原文覆盖率硬过滤。"""
from __future__ import annotations

import asyncio
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / "src" / "rag_workbench" / ".env")

import os

from openai import AsyncOpenAI

NOVEL_PATH = Path("/Users/rexlin600/Desktop/RAG素材/凡人修仙传(忘语).txt")
SEED_PATH = ROOT / "sql" / "eval_golden_query_v6.json"
OUT_PATH = ROOT / "sql" / "eval_golden_query_v7.json"
RAW_PATH = ROOT / "sql" / "_v7_raw.jsonl"
PROGRESS_PATH = ROOT / "sql" / "_v7_progress.json"

CATEGORIES = [
    "人物认知",
    "修炼体系",
    "功法技能",
    "门派势力",
    "法宝道具",
    "地理场景",
    "丹药炼制",
    "情节剧情",
    "细节辨析",
]
DIFFS = ("简单", "中等", "困难")
QUOTA = {"简单": 1000, "中等": 650, "困难": 350}

STOP = set("的了是在有和与为等把被这那他她其就都还也着过来去到得对从又而并及或但则很更最已也把让给用把向于之上中下内外前后左右自己什么怎么如何为何是否可以不是没有因为所以然后于是这时此时忽然突然只是还是或者以及以及一个一名一种一些这是那是所谓所谓所谓".split())
NOTE_RE = re.compile(r"(忘语|求票|推荐票|月票|码字|礼拜[一二三四五六日天]|强推|催更|更新稳定|书友)")
BANNED_Q = re.compile(
    r"(如果|假如|假设|要是|若是他没|会不会|你觉得|请继续|上一题|下一题|反事实|上下文未提及|是否仍有可能|展开讲讲|多轮)"
)
CHAPTER_RE = re.compile(r"^第[0-9一二三四五六七八九十百千]+章[^\n]{0,40}$", re.M)
PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)


def split_chapters(text: str) -> List[Tuple[str, str]]:
    matches = list(CHAPTER_RE.finditer(text))
    if not matches:
        return [("全文", text)]
    chapters = []
    head = text[: matches[0].start()].strip()
    if len(head) > 80:
        chapters.append(("序", head))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        title = m.group(0).strip()
        body = text[m.end() : end].strip()
        if len(body) >= 80:
            chapters.append((title, body))
    return chapters


def pack_passages(chapters: List[Tuple[str, str]], target: int = 720) -> List[Dict[str, str]]:
    passages: List[Dict[str, str]] = []
    for title, body in chapters:
        paras = [p.strip() for p in re.split(r"\n+", body) if p.strip()]
        buf: List[str] = []
        n = 0
        for p in paras:
            if NOTE_RE.search(p) and len(p) < 220:
                continue
            if n + len(p) > target and buf:
                passages.append({"chapter": title, "text": "".join(buf)})
                buf, n = [p], len(p)
            else:
                buf.append(p)
                n += len(p)
        if buf and n >= 180:
            passages.append({"chapter": title, "text": "".join(buf)})
    return passages


def fact_score(text: str) -> int:
    hints = ("功", "诀", "丹", "剑", "宗", "门", "期", "层", "岁", "里", "州", "城", "谷", "瓶", "阵", "符", "灵根", "弟子", "掌门", "长老", "法宝", "禁地")
    return sum(text.count(h) for h in hints)


def pick_passages(passages: List[Dict[str, str]], limit: int = 2200) -> List[Dict[str, str]]:
    usable = []
    for p in passages:
        t = p["text"]
        if len(t) < 220 or len(t) > 1400:
            continue
        if NOTE_RE.search(t) and fact_score(t) < 3:
            continue
        if fact_score(t) < 2:
            continue
        usable.append(p)
    if not usable:
        return []
    buckets: Dict[int, List[Dict[str, str]]] = defaultdict(list)
    n = max(1, len(usable))
    for i, p in enumerate(usable):
        buckets[min(39, i * 40 // n)].append(p)
    picked: List[Dict[str, str]] = []
    per = max(1, limit // 40)
    for idx in range(40):
        group = buckets.get(idx, [])
        group.sort(key=lambda x: fact_score(x["text"]), reverse=True)
        picked.extend(group[:per])
    # 补高信息密度段，方便出困难题
    remain = [p for p in usable if p not in picked]
    remain.sort(key=lambda x: fact_score(x["text"]), reverse=True)
    picked.extend(remain[: max(0, limit - len(picked))])
    random.Random(7).shuffle(picked)
    return picked[:limit]


def terms(text: str) -> List[str]:
    compact = PUNCT_RE.sub("", text)
    out = []
    i = 0
    while i < len(compact):
        if i + 2 <= len(compact):
            tok = compact[i : i + 2]
            if tok not in STOP:
                out.append(tok)
        i += 2
    return out


def coverage(gt: str, passage: str) -> float:
    ts = [t for t in terms(gt) if t not in STOP]
    if len(ts) < 3:
        return 0.0
    hit = sum(1 for t in ts if t in passage)
    nums = re.findall(r"\d+", gt)
    if any(n not in passage and _num_cn(n) not in passage for n in nums):
        return 0.0
    return hit / len(ts)


def _num_cn(n: str) -> str:
    table = "零一二三四五六七八九"
    return "".join(table[int(c)] for c in n if c.isdigit())


def normalize_q(q: str) -> str:
    q = re.sub(r"^(请|请问|请简要说明|请结合原著分析|请基于原著回答|请详细说明)[:：]?", "", q.strip())
    return PUNCT_RE.sub("", q)


def valid_item(item: Dict[str, Any], passage: str) -> Optional[Dict[str, Any]]:
    q = (item.get("question") or "").strip()
    gt = (item.get("ground_truth") or "").strip()
    cat = (item.get("category") or "").strip()
    diff = (item.get("difficulty") or "").strip()
    if not q or not gt:
        return None
    if cat not in CATEGORIES or diff not in DIFFS:
        return None
    if BANNED_Q.search(q) or BANNED_Q.search(gt):
        return None
    if not (8 <= len(q) <= 60 and 18 <= len(gt) <= 180):
        return None
    if coverage(gt, passage) < 0.72:
        return None
    kws = item.get("expected_keywords") or ""
    if isinstance(kws, list):
        kws = ",".join(str(x) for x in kws)
    return {
        "category": cat,
        "difficulty": diff,
        "question": q,
        "ground_truth": gt,
        "expected_keywords": str(kws).strip(),
        "source": "原著正文",
        "remark": item.get("remark") or f"出处：{item.get('chapter', '')}",
    }


PROMPT = """你是 RAG 评测出题员。只根据给定【原文】出单跳事实题。
硬性规则：
1. 只问原文已经写明的事实，禁止用外部百科补全，禁止推测、反事实、多轮追问、拒答题。
2. 每段出 1-2 题。参考答案 1-2 句，必须能被这段原文直接覆盖。
3. category 只能是：人物认知、修炼体系、功法技能、门派势力、法宝道具、地理场景、丹药炼制、情节剧情、细节辨析。
4. difficulty：简单=单一人物/地点/物品的直接事实；中等=同段两个约束（谁+职务/何处+特征）；困难=原文写明的数字、条件、对比或因果。
5. 问句不要加「请结合原著」「扩展版」等套话。
只输出 JSON 数组，元素字段：question, ground_truth, category, difficulty, expected_keywords。
"""


def load_seed() -> List[Dict[str, Any]]:
    data = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    items = []
    for it in data.get("items", []):
        items.append({
            "category": it["category"],
            "difficulty": it["difficulty"],
            "question": it["question"],
            "ground_truth": it["ground_truth"],
            "expected_keywords": it.get("expected_keywords") or "",
            "source": it.get("source") or "原著正文",
            "remark": it.get("remark") or "V6 已核对",
        })
    return items


def already_raw() -> List[Dict[str, Any]]:
    if not RAW_PATH.exists():
        return []
    rows = []
    for line in RAW_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


async def call_llm(client: AsyncOpenAI, passages: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    blocks = []
    for i, p in enumerate(passages, 1):
        blocks.append(f"### 段落{i}（{p['chapter']}）\n{p['text'][:1200]}")
    user = "\n\n".join(blocks)
    resp = await client.chat.completions.create(
        model="qwen3.6-flash",
        temperature=0.3,
        max_tokens=1600,
        extra_body={"enable_thinking": False},
        messages=[
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": user},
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
    if not isinstance(data, list):
        return []
    # 把题尽量挂回覆盖最好的段落
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        best = passages[0]
        best_c = -1.0
        for p in passages:
            c = coverage(str(item.get("ground_truth") or ""), p["text"])
            if c > best_c:
                best, best_c = p, c
        item["chapter"] = best["chapter"]
        item["_passage"] = best["text"]
        out.append(item)
    return out


async def generate(passages: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    client = AsyncOpenAI(
        api_key=os.environ["DASHSCOPE_API_KEY"],
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )
    raw_existing = already_raw()
    done_keys = {normalize_q(r.get("question", "")) for r in raw_existing}
    sem = asyncio.Semaphore(6)
    batches = [passages[i : i + 5] for i in range(0, len(passages), 5)]

    async def one(batch: List[Dict[str, str]]) -> List[Dict[str, Any]]:
        async with sem:
            try:
                return await call_llm(client, batch)
            except Exception as e:
                print("llm_err", type(e).__name__, e)
                return []

    # 分波执行，便于中途落盘
    accepted: List[Dict[str, Any]] = []
    RAW_PATH.parent.mkdir(parents=True, exist_ok=True)
    start_wave = 0
    if PROGRESS_PATH.exists():
        try:
            start_wave = int(json.loads(PROGRESS_PATH.read_text(encoding="utf-8")).get("next_wave", 0))
        except Exception:
            start_wave = 0
    for wave_i in range(start_wave * 20, len(batches), 20):
        wave = batches[wave_i : wave_i + 20]
        results = await asyncio.gather(*[one(b) for b in wave])
        with RAW_PATH.open("a", encoding="utf-8") as f:
            for items in results:
                for item in items:
                    qn = normalize_q(item.get("question", ""))
                    if not qn or qn in done_keys:
                        continue
                    passage = item.get("_passage") or ""
                    cleaned = valid_item(item, passage)
                    if not cleaned:
                        continue
                    done_keys.add(qn)
                    accepted.append(cleaned)
                    f.write(json.dumps(cleaned, ensure_ascii=False) + "\n")
        next_wave = wave_i // 20 + 1
        PROGRESS_PATH.write_text(json.dumps({"next_wave": next_wave}), encoding="utf-8")
        print(f"wave {next_wave}/{(len(batches) + 19) // 20} accepted={len(already_raw())}", flush=True)
    return already_raw()


def fill_quota(items: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    uniq: Dict[str, Dict[str, Any]] = {}
    for it in items:
        key = normalize_q(it["question"])
        if key and key not in uniq:
            uniq[key] = it
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for it in uniq.values():
        grouped[it["difficulty"]].append(it)
    for d in DIFFS:
        grouped[d].sort(key=lambda x: (len(x["ground_truth"]), len(x["question"])))

    # 困难不足时，从中等里提拔含数字/条件的题
    def promote(src: str, dest: str, need: int) -> None:
        if need <= 0:
            return
        moved = []
        keep = []
        for it in grouped[src]:
            gtq = it["ground_truth"] + it["question"]
            if need > 0 and re.search(r"\d|[一二三四五六七八九十百千]层|必须|只有|顶多|至少|不到", gtq):
                it = dict(it)
                it["difficulty"] = dest
                moved.append(it)
                need -= 1
            else:
                keep.append(it)
        grouped[src] = keep
        grouped[dest].extend(moved)

    promote("中等", "困难", QUOTA["困难"] - len(grouped["困难"]))
    promote("简单", "中等", QUOTA["中等"] - len(grouped["中等"]))

    selected: List[Dict[str, Any]] = []
    for d in DIFFS:
        take = grouped[d][: QUOTA[d]]
        selected.extend(take)
        print(f"quota {d}: have={len(grouped[d])} take={len(take)} need={QUOTA[d]}")
    selected.sort(key=lambda x: (CATEGORIES.index(x["category"]) if x["category"] in CATEGORIES else 99, x["difficulty"], x["question"]))
    return selected


def local_spotcheck(items: List[Dict[str, Any]], novel: str, n: int = 40) -> None:
    rnd = random.Random(11)
    sample = items if len(items) <= n else rnd.sample(items, n)
    ok = 0
    for it in sample:
        if coverage(it["ground_truth"], novel) >= 0.72:
            ok += 1
    print(f"local_spotcheck {ok}/{len(sample)}")


async def main() -> None:
    random.seed(7)
    novel = NOVEL_PATH.read_text(encoding="utf-8")
    chapters = split_chapters(novel)
    passages = pack_passages(chapters)
    picked = pick_passages(passages, limit=2400)
    print(f"chapters={len(chapters)} passages={len(passages)} picked={len(picked)}")

    seed = load_seed()
    generated = await generate(picked)
    packed = fill_quota(list(seed) + list(generated))
    local_spotcheck(packed, novel)
    counts = Counter(i["difficulty"] for i in packed)
    cats = Counter(i["category"] for i in packed)
    payload = {
        "name": "凡人修仙传 Golden Query V7",
        "description": (
            "在 V6 单跳事实题原则上扩容。题目由原著正文切段生成，"
            "参考答案须被同一段原文覆盖；已剔除虚构、反事实、多轮和拒答诱导题。"
        ),
        "items": packed,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT_PATH, "n", len(packed), dict(counts), dict(cats))


if __name__ == "__main__":
    asyncio.run(main())

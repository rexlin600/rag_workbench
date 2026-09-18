"""从 v1 生成经已收录原著上下文核验的原子事实候选 JSON。"""

from __future__ import annotations

import asyncio
import json
import re
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from xml.etree import ElementTree as ET

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy import select

from rag_workbench.core.database.database import AsyncSessionLocal, close_database
from rag_workbench.engine.llm.factory import LLMFactory
from rag_workbench.models.llm_config import LLMConfig
from rag_workbench.rag.services.chat.qa_service import DocumentQAService
from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
from rag_workbench.utils.app_context_util import configure

SOURCE = Path("/Users/rexlin600/Desktop/RAG素材/凡人修仙传_单点事实评测集_v1.xlsx")
OUT = Path("/Users/rexlin600/Desktop/RAG素材/凡人修仙传_单点事实评测集_v2_rows.json")
AUDIT = Path("/Users/rexlin600/Desktop/RAG素材/凡人修仙传_单点事实评测集_v2_audit.json")
HEADERS = ["问题", "参考答案", "外部题号", "大类", "分类", "难度", "期望关键词", "扩展字段"]
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
SEM = asyncio.Semaphore(4)
RETRIEVE_SEM = asyncio.Semaphore(4)
# Run-18 的逐题人工复核已证明这些原题的标答与原著片段冲突或不稳定；
# 即使关键词或自动裁判偶然命中，也不能作为 v2 黄金题来源。
REJECTED_GLOBAL_IDS = {12, 13, 142, 144, 155}


def read_xlsx() -> list[dict[str, str]]:
    with zipfile.ZipFile(SOURCE) as archive:
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    rows: list[list[str]] = []
    for row in sheet.findall(".//m:sheetData/m:row", NS):
        values: dict[int, str] = {}
        for cell in row.findall("m:c", NS):
            ref = cell.attrib["r"]
            col = sum((ord(ch) - 64) * (26 ** index) for index, ch in enumerate(reversed(re.sub(r"\d+", "", ref)))) - 1
            if cell.attrib.get("t") == "inlineStr":
                values[col] = "".join(node.text or "" for node in cell.findall(".//m:t", NS))
            else:
                value = cell.find("m:v", NS)
                values[col] = value.text if value is not None else ""
        rows.append([values.get(index, "") for index in range(8)])
    if rows[0] != HEADERS:
        raise ValueError(f"v1 表头不匹配：{rows[0]!r}")
    return [dict(zip(HEADERS, row)) for row in rows[1:]]


async def build_llm() -> Any:
    async with AsyncSessionLocal() as session:
        config = (await session.execute(select(LLMConfig).where(LLMConfig.id == 16))).scalar_one()
        values = {column.name: getattr(config, column.name) for column in config.__table__.columns}
    values["provider_extra"] = {"enable_thinking": False, "incremental_output": False}
    values["default_parameters"] = {**values["default_parameters"], "temperature": 0, "max_tokens": 600}
    return LLMFactory.create(SimpleNamespace(**values))


async def as_json(llm: Any, system: str, user: str) -> Any:
    async with SEM:
        result = await llm.ainvoke([SystemMessage(content=system), HumanMessage(content=user)])
    text = (result.content or "").strip()
    match = re.search(r"\{.*\}|\[.*\]", text, re.S)
    if not match:
        raise ValueError(f"模型未返回 JSON：{text[:160]}")
    return json.loads(match.group(0))


async def split_row(llm: Any, row: dict[str, str]) -> list[dict[str, str]]:
    prompt = """你是《凡人修仙传》评测集编辑。把给定题目与参考答案改成一个或多个原子事实题。
每个题只能问一个名称、身份、地点、数量、境界、用途或关系；答案只能是该事实的最短结论，不得带解释。
不要新增原题没有明确给出的事实。若原题无法可靠拆分，返回空数组。只输出 JSON 数组，元素键为 question、answer、keywords。"""
    return await as_json(llm, prompt, json.dumps({"question": row["问题"], "answer": row["参考答案"], "keywords": row["期望关键词"]}, ensure_ascii=False))


async def retrieve_contexts(question: str) -> list[str]:
    request = DocumentQARequest(
        provider="Alibaba", vector_db_name="DashVector", collection_name="fanren_story",
        embedding_provider="Alibaba", embedding_model="text-embedding-v4", dimension=1024,
        question=question, force_rag=True, eval_mode=True,
    )
    async with RETRIEVE_SEM:
        async with AsyncSessionLocal() as session:
            result = await DocumentQAService(session).qa(request)
    return [
        item.content if hasattr(item, "content") else item.get("content", "")
        for item in result.get("effective_contexts", [])
        if (item.content if hasattr(item, "content") else item.get("content", ""))
    ]


async def verify(llm: Any, candidate: dict[str, str], contexts: list[str]) -> bool:
    if not contexts:
        return False
    prompt = """你是严格的原著事实核验员。只依据给出的《凡人修仙传》原著片段判断题目答案是否被直接支持。
仅当片段明确支持答案所述的唯一事实时返回 {"supported":true}；别称、部分匹配、推测或片段与答案冲突都返回 false。只输出 JSON。"""
    payload = {"question": candidate["question"], "answer": candidate["answer"], "contexts": contexts}
    result = await as_json(llm, prompt, json.dumps(payload, ensure_ascii=False))
    return bool(result.get("supported"))


async def process(llm: Any, row: dict[str, str]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    external_id = row["外部题号"]
    original_extra = json.loads(row["扩展字段"])
    if original_extra.get("global_id") in REJECTED_GLOBAL_IDS:
        return [], [{"external_id": external_id, "status": "excluded", "reason": "历史复核显示标答与原著冲突或不稳定"}]
    try:
        candidates = await split_row(llm, row)
    except Exception as exc:
        return [], [{"external_id": external_id, "status": "excluded", "reason": f"原子化失败：{exc}"}]
    accepted: list[dict[str, str]] = []
    audit: list[dict[str, str]] = []
    for index, candidate in enumerate(candidates):
        if isinstance(candidate.get("keywords"), list):
            candidate["keywords"] = ",".join(str(value).strip() for value in candidate["keywords"] if str(value).strip())
        if not all(isinstance(candidate.get(key), str) and candidate[key].strip() for key in ("question", "answer", "keywords")):
            audit.append({"external_id": external_id, "status": "excluded", "reason": "原子题字段不完整"})
            continue
        try:
            contexts = await retrieve_contexts(candidate["question"])
            if not await verify(llm, candidate, contexts):
                audit.append({"external_id": external_id, "status": "excluded", "reason": "原著片段未直接支持"})
                continue
        except Exception as exc:
            audit.append({"external_id": external_id, "status": "excluded", "reason": f"原著核验失败：{exc}"})
            continue
        copied = dict(row)
        copied["问题"] = candidate["question"].strip()
        copied["参考答案"] = candidate["answer"].strip().rstrip("。") + "。"
        copied["期望关键词"] = candidate["keywords"].strip()
        copied["外部题号"] = f"{external_id}-{chr(65 + index)}"
        extra = json.loads(copied["扩展字段"])
        extra["atomic_from"] = external_id
        extra["atomic_verified"] = True
        copied["扩展字段"] = json.dumps(extra, ensure_ascii=False)
        accepted.append(copied)
        audit.append({"external_id": copied["外部题号"], "status": "accepted", "reason": "原著片段直接支持"})
    return accepted, audit


async def main() -> None:
    configure(AsyncSessionLocal)
    llm = await build_llm()
    rows = read_xlsx()
    results = await asyncio.gather(*[process(llm, row) for row in rows])
    accepted = [row for rows, _ in results for row in rows]
    audit = [item for _, items in results for item in items]
    OUT.write_text(json.dumps({"headers": HEADERS, "rows": accepted}, ensure_ascii=False), encoding="utf-8")
    AUDIT.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"source_rows": len(rows), "accepted_rows": len(accepted), "audit_rows": len(audit)}, ensure_ascii=False))
    await close_database()


if __name__ == "__main__":
    asyncio.run(main())

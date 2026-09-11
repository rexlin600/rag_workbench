"""用 V6 Golden Query 覆盖评测集，并去掉 document_ids 列。"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from rag_workbench.core.config import DATABASE_URL
from rag_workbench.rag.models.eval_set import EvalSet, EvalSetItem

JSON_PATH = Path(__file__).resolve().parents[1] / "sql" / "eval_golden_query_v7.json"


async def main() -> None:
    payload = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    engine = create_async_engine(DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        await session.execute(text(
            "ALTER TABLE public.eval_set_items DROP COLUMN IF EXISTS document_ids"
        ))
        await session.commit()

        existing = (
            await session.execute(text("SELECT id FROM eval_sets WHERE deleted_flag = false ORDER BY id LIMIT 1"))
        ).scalar_one_or_none()
        if existing:
            set_id = int(existing)
            es = await session.get(EvalSet, set_id)
            assert es is not None
            es.name = payload["name"]
            es.description = payload["description"]
            await session.execute(text(
                "UPDATE eval_set_items SET deleted_flag = true "
                "WHERE eval_set_id = :sid AND deleted_flag = false"
            ), {"sid": set_id})
        else:
            es = EvalSet(name=payload["name"], description=payload["description"], item_count=0)
            session.add(es)
            await session.flush()
            set_id = int(es.id)

        added = 0
        for item in payload["items"]:
            session.add(EvalSetItem(
                eval_set_id=set_id,
                question=item["question"].strip(),
                ground_truth=item["ground_truth"].strip(),
                category=item.get("category"),
                difficulty=item.get("difficulty"),
                expected_keywords=item.get("expected_keywords"),
                source=item.get("source"),
                remark=item.get("remark") or None,
            ))
            added += 1
        es.item_count = added
        await session.commit()
        print(f"eval_set_id={set_id} name={es.name} added={added}")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

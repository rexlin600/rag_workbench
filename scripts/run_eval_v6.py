"""对 V6 Golden Query 发起一次分层抽样评测。"""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from rag_workbench.core.config import DATABASE_URL
from rag_workbench.rag.models.eval_set import EvalSet
from rag_workbench.rag.services.eval.eval_run_service import EvalRunService, execute_run

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

COLLECTION_CONFIG = {
    "provider": "Alibaba",
    "dimension": 1024,
    "vector_db_name": "DashVector",
    "collection_name": "story",
    "embedding_model": "text-embedding-v4",
    "embedding_provider": "Alibaba",
}
JUDGE_LLM_ID = 16
SAMPLE_SIZE = 18
SAMPLE_METHOD = "stratified"


async def main() -> None:
    engine = create_async_engine(DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        es = (
            await session.execute(
                select(EvalSet).where(EvalSet.deleted_flag == False).order_by(EvalSet.id.asc())
            )
        ).scalar_one()
        run = await EvalRunService(session).create_run(
            eval_set_id=es.id,
            name="V6-stratified-18",
            llm_config_id=JUDGE_LLM_ID,
            collection_config=COLLECTION_CONFIG,
        )
        run_id = run.id
    await engine.dispose()
    print(f"created run_id={run_id}, executing...")
    await execute_run(run_id, sample_method=SAMPLE_METHOD, sample_size=SAMPLE_SIZE)
    print(f"run_id={run_id} finished")


if __name__ == "__main__":
    asyncio.run(main())

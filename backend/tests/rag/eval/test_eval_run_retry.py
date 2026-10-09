import pytest
from foundation.domains.eval.models.eval_run import EvalRun, EvalRunItem
from foundation.domains.eval.services.eval_run_service import (
    ORPHAN_INTERRUPT_MESSAGE,
    EvalRunNotRetryableError,
    EvalRunService,
    _item_view_from_run_item,
    build_sample_config,
    resolve_sample_args,
)
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession


@pytest.fixture
async def run_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    tables = [EvalRun.__table__, EvalRunItem.__table__]
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: SQLModel.metadata.create_all(c, tables=tables))
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


_RUN_ID = 0


def _next_run_id() -> int:
    global _RUN_ID
    _RUN_ID += 1
    return _RUN_ID


async def _add_run(session, *, status="failed", deleted=False, **kwargs) -> EvalRun:
    run = EvalRun(
        id=kwargs.get("id") or _next_run_id(),
        eval_set_id=kwargs.get("eval_set_id", 1),
        name=kwargs.get("name", "run"),
        llm_config_id=kwargs.get("llm_config_id", 1),
        collection_config=kwargs.get("collection_config") or {"provider": "milvus"},
        sample_config=kwargs.get("sample_config"),
        status=status,
        total_items=kwargs.get("total_items", 2),
        scored_items=kwargs.get("scored_items", 1),
        avg_faithfulness=kwargs.get("avg_faithfulness", 0.8),
        qa_error_rate=kwargs.get("qa_error_rate", 0.5),
        eval_tokens_used=kwargs.get("eval_tokens_used", 100),
        error_message=kwargs.get("error_message", "boom"),
        deleted_flag=deleted,
    )
    session.add(run)
    await session.commit()
    await session.refresh(run)
    return run


class TestSampleConfigHelpers:
    def test_build_sample_config(self):
        assert build_sample_config("random", 25) == {
            "method": "random",
            "size": 25,
        }

    def test_resolve_prefers_request_over_stored(self):
        method, size = resolve_sample_args(
            "random",
            20,
            {"method": "random", "size": 10},
        )
        assert (method, size) == ("random", 20)

    def test_resolve_falls_back_to_stored_then_default(self):
        method, size = resolve_sample_args(None, None, {"method": "random", "size": 7})
        assert (method, size) == ("random", 7)
        method, size = resolve_sample_args(None, None, None)
        assert (method, size) == ("random", 10)

    def test_non_random_method_normalized(self):
        method, size = resolve_sample_args("stratified", 5, None)
        assert (method, size) == ("random", 5)


class TestItemView:
    def test_uses_eval_set_item_id_as_question_id(self):
        view = _item_view_from_run_item(
            EvalRunItem(
                eval_run_id=1,
                eval_set_item_id=88,
                question="韩立是谁？",
                ground_truth="主角",
            )
        )
        assert view.id == 88
        assert view.question == "韩立是谁？"
        assert view.ground_truth == "主角"


class TestFailOrphanedRuns:
    async def test_marks_pending_and_running(self, run_session):
        running = await _add_run(run_session, status="running", error_message=None)
        pending = await _add_run(run_session, status="pending", error_message=None)
        done = await _add_run(run_session, status="done", error_message=None)
        failed = await _add_run(run_session, status="failed", error_message="旧错误")
        deleted = await _add_run(run_session, status="running", deleted=True, error_message=None)

        n = await EvalRunService(run_session).fail_orphaned_runs()
        assert n == 2

        await run_session.refresh(running)
        await run_session.refresh(pending)
        await run_session.refresh(done)
        await run_session.refresh(failed)
        await run_session.refresh(deleted)

        assert running.status == "failed"
        assert running.error_message == ORPHAN_INTERRUPT_MESSAGE
        assert running.finished_at is not None
        assert pending.status == "failed"
        assert done.status == "done"
        assert failed.error_message == "旧错误"
        assert deleted.status == "running"


class TestRetryRun:
    async def test_rejects_non_failed(self, run_session):
        run = await _add_run(run_session, status="done")
        with pytest.raises(EvalRunNotRetryableError):
            await EvalRunService(run_session).retry_run(run.id)

    async def test_returns_none_when_missing(self, run_session):
        assert await EvalRunService(run_session).retry_run(999) is None

    async def test_resets_aggregates_and_clears_item_results(self, run_session):
        run = await _add_run(
            run_session,
            status="failed",
            sample_config={"method": "random", "size": 2},
        )
        run_session.add(
            EvalRunItem(
                id=1,
                eval_run_id=run.id,
                eval_set_item_id=11,
                question="韩立是谁？",
                ground_truth="主角",
                generated_answer="旧答",
                retrieved_contexts=["旧上下文"],
                faithfulness=0.9,
                answer_relevancy=0.8,
                item_tokens_used=12,
                error_message="超时",
            )
        )
        await run_session.commit()

        updated = await EvalRunService(run_session).retry_run(run.id)
        assert updated is not None
        assert updated.id == run.id
        assert updated.status == "pending"
        assert updated.error_message is None
        assert updated.scored_items == 0
        assert updated.eval_tokens_used == 0
        assert updated.avg_faithfulness is None
        assert updated.avg_ragas_score is None
        assert updated.qa_error_rate is None
        assert updated.finished_at is None

        from sqlalchemy import select
        item = (
            await run_session.execute(
                select(EvalRunItem).where(EvalRunItem.eval_run_id == run.id)
            )
        ).scalar_one()
        assert item.question == "韩立是谁？"
        assert item.ground_truth == "主角"
        assert item.generated_answer is None
        assert item.retrieved_contexts is None
        assert item.faithfulness is None
        assert item.ragas_score is None
        assert item.item_tokens_used == 0
        assert item.error_message is None
        assert item.status == "pending_answer"

    async def test_sample_config_roundtrip(self, run_session):
        run = await _add_run(
            run_session,
            status="pending",
            sample_config=build_sample_config("random", 15),
            error_message=None,
        )
        await run_session.refresh(run)
        assert run.sample_config == {
            "method": "random",
            "size": 15,
        }

import pytest
from foundation.domains.eval.models.eval_set import EvalSet, EvalSetItem
from foundation.domains.eval.services.eval_set_service import EvalSetService, _row_to_item_fields
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession


@pytest.fixture
async def eval_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    tables = [EvalSet.__table__, EvalSetItem.__table__]
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: SQLModel.metadata.create_all(c, tables=tables))
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


async def _add_item(
    session,
    set_id: int,
    *,
    item_id: int,
    question="q",
    ground_truth="a",
    external_id=None,
    deleted=False,
):
    session.add(
        EvalSetItem(
            id=item_id,
            eval_set_id=set_id,
            question=question,
            ground_truth=ground_truth,
            external_id=external_id,
            deleted_flag=deleted,
        )
    )


class TestEvalSetList:
    async def test_empty_set(self, eval_session):
        es = EvalSet(name="空集", item_count=0)
        eval_session.add(es)
        await eval_session.commit()

        rows = await EvalSetService(eval_session).list_sets()
        assert len(rows) == 1
        assert rows[0].item_count == 0
        assert rows[0].name == "空集"

    async def test_lists_active_sets(self, eval_session):
        eval_session.add(EvalSet(name="A", item_count=0))
        eval_session.add(EvalSet(name="B", item_count=1, deleted_flag=True))
        await eval_session.commit()

        rows = await EvalSetService(eval_session).list_sets()
        assert [r.name for r in rows] == ["A"]


class TestRowToItemFields:
    def test_requires_question_and_ground_truth(self):
        assert _row_to_item_fields({"question": "", "ground_truth": "a"}) is None
        assert _row_to_item_fields({"question": "q", "ground_truth": ""}) is None

    def test_merges_unknown_cols_into_raw_extra(self):
        fields = _row_to_item_fields({
            "question": "Q1",
            "ground_truth": "A1",
            "external_id": "e1",
            "category": "人物",
            "raw_extra": '{"source":"hf"}',
        })
        assert fields is not None
        assert fields["external_id"] == "e1"
        assert fields["raw_extra"]["source"] == "hf"
        assert fields["raw_extra"]["category"] == "人物"


class TestEvalSetItems:
    async def test_list_items_ordered_by_id(self, eval_session):
        es = EvalSet(name="列表", item_count=3)
        eval_session.add(es)
        await eval_session.commit()
        await eval_session.refresh(es)

        await _add_item(eval_session, es.id, item_id=30, question="c")
        await _add_item(eval_session, es.id, item_id=10, question="a", external_id="ext-1")
        await _add_item(eval_session, es.id, item_id=20, question="b")
        await eval_session.commit()

        rows, total = await EvalSetService(eval_session).list_items(es.id, page=1, page_size=20)
        assert total == 3
        assert [r.question for r in rows] == ["a", "b", "c"]
        assert rows[0].external_id == "ext-1"

    async def test_soft_deleted_excluded_from_list(self, eval_session):
        es = EvalSet(name="含删除", item_count=1)
        eval_session.add(es)
        await eval_session.commit()
        await eval_session.refresh(es)

        await _add_item(eval_session, es.id, item_id=1, question="keep")
        await _add_item(eval_session, es.id, item_id=2, question="gone", deleted=True)
        await eval_session.commit()

        rows, total = await EvalSetService(eval_session).list_items(es.id)
        assert total == 1
        assert rows[0].question == "keep"

import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from rag_workbench.rag.models.eval_set import EvalSet, EvalSetItem
from rag_workbench.rag.services.eval.eval_set_service import EvalSetService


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


async def _add_item(session, set_id: int, *, item_id: int, category=None, difficulty=None, question="q", deleted=False):
    session.add(
        EvalSetItem(
            id=item_id,
            eval_set_id=set_id,
            question=question,
            ground_truth="a",
            category=category,
            difficulty=difficulty,
            deleted_flag=deleted,
        )
    )


class TestEvalSetListStats:
    async def test_empty_set_has_zero_stats(self, eval_session):
        es = EvalSet(name="空集", item_count=0)
        eval_session.add(es)
        await eval_session.commit()

        rows = await EvalSetService(eval_session).list_sets()
        assert len(rows) == 1
        assert rows[0].item_count == 0
        assert rows[0].category_count == 0
        assert rows[0].easy_count == 0
        assert rows[0].medium_count == 0
        assert rows[0].hard_count == 0

    async def test_aggregates_category_and_difficulty(self, eval_session):
        es = EvalSet(name="凡人修仙传数据集v5", item_count=6)
        eval_session.add(es)
        await eval_session.commit()
        await eval_session.refresh(es)

        await _add_item(eval_session, es.id, item_id=1, category="人物", difficulty="简单", question="q1")
        await _add_item(eval_session, es.id, item_id=2, category="人物", difficulty="简单", question="q2")
        await _add_item(eval_session, es.id, item_id=3, category="功法", difficulty="中等", question="q3")
        await _add_item(eval_session, es.id, item_id=4, category="剧情", difficulty="困难", question="q4")
        await _add_item(eval_session, es.id, item_id=5, category="", difficulty="中等", question="q5")
        await _add_item(eval_session, es.id, item_id=6, category="剧情", difficulty=None, question="q6")
        await eval_session.commit()

        rows = await EvalSetService(eval_session).list_sets()
        assert len(rows) == 1
        row = rows[0]
        assert row.category_count == 3
        assert row.easy_count == 2
        assert row.medium_count == 2
        assert row.hard_count == 1

    async def test_soft_deleted_items_excluded(self, eval_session):
        es = EvalSet(name="含删除", item_count=1)
        eval_session.add(es)
        await eval_session.commit()
        await eval_session.refresh(es)

        await _add_item(eval_session, es.id, item_id=1, category="A", difficulty="简单", question="keep")
        await _add_item(
            eval_session, es.id, item_id=2, category="B", difficulty="困难", question="gone", deleted=True
        )
        await eval_session.commit()

        row = (await EvalSetService(eval_session).list_sets())[0]
        assert row.category_count == 1
        assert row.easy_count == 1
        assert row.hard_count == 0


class TestEvalSetItemSort:
    async def test_filter_options_follow_canonical_order(self, eval_session):
        es = EvalSet(name="排序集", item_count=6)
        eval_session.add(es)
        await eval_session.commit()
        await eval_session.refresh(es)

        await _add_item(eval_session, es.id, item_id=1, category="细节辨析", difficulty="困难")
        await _add_item(eval_session, es.id, item_id=2, category="人物认知", difficulty="中等")
        await _add_item(eval_session, es.id, item_id=3, category="丹药炼制", difficulty="简单")
        await eval_session.commit()

        cats, diffs = await EvalSetService(eval_session).get_filter_options(es.id)
        assert cats == ["人物认知", "丹药炼制", "细节辨析"]
        assert diffs == ["简单", "中等", "困难"]

    async def test_list_items_sorts_by_category_then_difficulty(self, eval_session):
        es = EvalSet(name="列表排序", item_count=5)
        eval_session.add(es)
        await eval_session.commit()
        await eval_session.refresh(es)

        await _add_item(eval_session, es.id, item_id=10, category="情节剧情", difficulty="简单", question="plot-easy")
        await _add_item(eval_session, es.id, item_id=11, category="人物认知", difficulty="困难", question="char-hard")
        await _add_item(eval_session, es.id, item_id=12, category="人物认知", difficulty="简单", question="char-easy")
        await _add_item(eval_session, es.id, item_id=13, category="人物认知", difficulty="中等", question="char-mid")
        await _add_item(eval_session, es.id, item_id=14, category="修炼体系", difficulty="中等", question="realm-mid")
        await eval_session.commit()

        rows, total = await EvalSetService(eval_session).list_items(es.id, page=1, page_size=20)
        assert total == 5
        assert [r.question for r in rows] == [
            "char-easy",
            "char-mid",
            "char-hard",
            "realm-mid",
            "plot-easy",
        ]

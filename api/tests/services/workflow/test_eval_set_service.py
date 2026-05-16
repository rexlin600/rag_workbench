"""Unit tests for EvalSetService."""

import asyncio
import io
from unittest.mock import MagicMock

import pandas as pd
import pytest

from src.services.workflow.eval_set_service import EvalSetService, REQUIRED_COLUMNS, EXPORT_COLUMNS
from src.schemas.workflow.evaluation import (
    EvalSetCreate,
    EvalSetUpdate,
    EvalQuestionCreate,
    EvalQuestionUpdate,
)


@pytest.fixture
def svc(mock_session):
    return EvalSetService(mock_session)


def _make_mock_set(id=1, name="Test Set", description=None, deleted_flag=False):
    obj = MagicMock()
    obj.id = id
    obj.name = name
    obj.description = description
    obj.deleted_flag = deleted_flag
    obj.created_at = None
    obj.updated_at = None
    return obj


def _make_mock_question(id=1, eval_set_id=1, question="Q?"):
    obj = MagicMock()
    obj.id = id
    obj.eval_set_id = eval_set_id
    obj.category = "concept"
    obj.question = question
    obj.expected_keywords = "key1,key2"
    obj.reference_answer = "answer"
    obj.difficulty = "easy"
    obj.source = None
    obj.notes = None
    obj.deleted_flag = False
    obj.created_at = None
    return obj


# ---------------------------------------------------------------------------
# create_set
# ---------------------------------------------------------------------------

class TestCreateSet:
    def test_adds_and_commits(self, svc, mock_session):
        async def _refresh(obj):
            obj.id = 1
        mock_session.refresh.side_effect = _refresh

        payload = EvalSetCreate(name="My Set", description="Desc")
        asyncio.run(svc.create_set(payload))

        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once()

    def test_returns_eval_set_with_correct_name(self, svc, mock_session):
        async def _refresh(obj):
            obj.id = 2
        mock_session.refresh.side_effect = _refresh

        payload = EvalSetCreate(name="RAG Bench")
        asyncio.run(svc.create_set(payload))

        added = mock_session.add.call_args[0][0]
        assert added.name == "RAG Bench"


# ---------------------------------------------------------------------------
# get_set
# ---------------------------------------------------------------------------

class TestGetSet:
    def test_returns_set_when_found(self, svc, mock_session):
        mock_set = _make_mock_set(id=1)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_set
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.get_set(1))
        assert result is mock_set

    def test_returns_none_when_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.get_set(999))
        assert result is None


# ---------------------------------------------------------------------------
# list_sets
# ---------------------------------------------------------------------------

class TestListSets:
    def test_returns_items_and_total(self, svc, mock_session):
        mock_set = _make_mock_set(id=1)

        # Row-like object returned by .all() with correlated subquery
        mock_row = MagicMock()
        mock_row.id = 1
        mock_row.name = "Test Set"
        mock_row.description = None
        mock_row.deleted_flag = False
        mock_row.created_at = None
        mock_row.updated_at = None
        mock_row.question_count = 5

        count_result = MagicMock()
        count_result.scalar.return_value = 1

        rows_result = MagicMock()
        rows_result.all.return_value = [mock_row]

        mock_session.execute.side_effect = [count_result, rows_result]

        items, total = asyncio.run(svc.list_sets())

        assert total == 1
        assert len(items) == 1
        assert items[0].question_count == 5

    def test_empty_list(self, svc, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0

        rows_result = MagicMock()
        rows_result.all.return_value = []

        mock_session.execute.side_effect = [count_result, rows_result]

        items, total = asyncio.run(svc.list_sets())
        assert total == 0
        assert items == []


# ---------------------------------------------------------------------------
# update_set
# ---------------------------------------------------------------------------

class TestUpdateSet:
    def test_returns_none_when_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.update_set(999, EvalSetUpdate(name="X")))
        assert result is None

    def test_updates_name_and_returns_set(self, svc, mock_session):
        mock_set = _make_mock_set(id=1, name="Old")

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_set
        mock_session.refresh.return_value = None

        # _question_count query
        qcount_result = MagicMock()
        qcount_result.scalar.return_value = 0

        mock_session.execute.side_effect = [mock_result, qcount_result]

        result = asyncio.run(svc.update_set(1, EvalSetUpdate(name="New Name")))

        assert mock_set.name == "New Name"
        mock_session.commit.assert_called_once()
        assert result.name == "New Name"
        assert result.question_count == 0

    def test_updates_description(self, svc, mock_session):
        mock_set = _make_mock_set(id=1)

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_set
        mock_session.execute.return_value = mock_result
        mock_session.refresh.return_value = None

        asyncio.run(svc.update_set(1, EvalSetUpdate(description="New Desc")))

        assert mock_set.description == "New Desc"


# ---------------------------------------------------------------------------
# delete_set
# ---------------------------------------------------------------------------

class TestDeleteSet:
    def test_returns_false_when_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.delete_set(999))
        assert result is False

    def test_soft_deletes_set_and_questions(self, svc, mock_session):
        mock_set = _make_mock_set(id=1)

        get_result = MagicMock()
        get_result.scalar_one_or_none.return_value = mock_set

        update_result = MagicMock()

        mock_session.execute.side_effect = [get_result, update_result]

        result = asyncio.run(svc.delete_set(1))

        assert result is True
        assert mock_set.deleted_flag is True
        mock_session.commit.assert_called_once()


# ---------------------------------------------------------------------------
# list_questions
# ---------------------------------------------------------------------------

class TestListQuestions:
    def test_returns_questions_and_total(self, svc, mock_session):
        q = _make_mock_question(id=1)

        count_result = MagicMock()
        count_result.scalar.return_value = 1

        rows_result = MagicMock()
        rows_result.scalars.return_value.all.return_value = [q]

        mock_session.execute.side_effect = [count_result, rows_result]

        rows, total = asyncio.run(svc.list_questions(eval_set_id=1))
        assert total == 1
        assert len(rows) == 1

    def test_empty_result(self, svc, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0

        rows_result = MagicMock()
        rows_result.scalars.return_value.all.return_value = []

        mock_session.execute.side_effect = [count_result, rows_result]

        rows, total = asyncio.run(svc.list_questions(eval_set_id=1))
        assert total == 0
        assert rows == []

    def test_category_filter_applied(self, svc, mock_session):
        q = _make_mock_question(id=1)
        q.category = "concept"

        count_result = MagicMock()
        count_result.scalar.return_value = 1

        rows_result = MagicMock()
        rows_result.scalars.return_value.all.return_value = [q]

        mock_session.execute.side_effect = [count_result, rows_result]

        rows, total = asyncio.run(svc.list_questions(eval_set_id=1, category="concept"))
        assert total == 1
        assert rows[0].category == "concept"


# ---------------------------------------------------------------------------
# list_all_questions
# ---------------------------------------------------------------------------

class TestListAllQuestions:
    def test_returns_all_questions(self, svc, mock_session):
        q1 = _make_mock_question(id=1)
        q2 = _make_mock_question(id=2)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [q1, q2]
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.list_all_questions(eval_set_id=1))
        assert len(result) == 2

    def test_returns_empty_list_when_no_questions(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.list_all_questions(eval_set_id=99))
        assert result == []


# ---------------------------------------------------------------------------
# create_question
# ---------------------------------------------------------------------------

class TestCreateQuestion:
    def test_adds_and_returns_question(self, svc, mock_session):
        async def _refresh(obj):
            obj.id = 10
        mock_session.refresh.side_effect = _refresh

        payload = EvalQuestionCreate(
            question="What is RAG?",
            expected_keywords="RAG,retrieval",
            reference_answer="RAG is...",
        )
        asyncio.run(svc.create_question(eval_set_id=1, payload=payload))

        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        added = mock_session.add.call_args[0][0]
        assert added.dedupe_key == svc._build_dedupe_key(
            "What is RAG?", "RAG,retrieval", "RAG is..."
        )


# ---------------------------------------------------------------------------
# update_question
# ---------------------------------------------------------------------------

class TestUpdateQuestion:
    def test_returns_none_when_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.update_question(1, 999, EvalQuestionUpdate(question="New?")))
        assert result is None

    def test_updates_fields_and_returns(self, svc, mock_session):
        mock_q = _make_mock_question(id=1)
        mock_q.dedupe_key = "old-key"

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_q
        mock_session.execute.return_value = mock_result
        mock_session.refresh.return_value = None

        result = asyncio.run(svc.update_question(1, 1, EvalQuestionUpdate(question="Updated?")))

        assert mock_q.question == "Updated?"
        assert mock_q.dedupe_key == svc._build_dedupe_key("Updated?", "key1,key2", "answer")
        mock_session.commit.assert_called_once()
        assert result is mock_q


# ---------------------------------------------------------------------------
# delete_question
# ---------------------------------------------------------------------------

class TestDeleteQuestion:
    def test_returns_false_when_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.delete_question(eval_set_id=1, question_id=999))
        assert result is False

    def test_soft_deletes_and_returns_true(self, svc, mock_session):
        mock_q = _make_mock_question(id=1)

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_q
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.delete_question(eval_set_id=1, question_id=1))

        assert result is True
        assert mock_q.deleted_flag is True
        mock_session.commit.assert_called_once()


# ---------------------------------------------------------------------------
# _parse_dataframe
# ---------------------------------------------------------------------------

class TestParseDataframe:
    def test_missing_required_columns_returns_error(self, svc):
        df = pd.DataFrame({"question": ["Q1"]})
        items, errors = svc._parse_dataframe(df)
        assert items == []
        assert len(errors) == 1
        assert "缺少必填列" in errors[0]

    def test_valid_dataframe_returns_items(self, svc):
        df = pd.DataFrame({
            "question": ["What is RAG?", "What is BM25?"],
            "expected_keywords": ["RAG,retrieval", "BM25,sparse"],
            "reference_answer": ["RAG is...", "BM25 is..."],
            "category": ["concept", "technical"],
        })
        items, errors = svc._parse_dataframe(df)
        assert len(items) == 2
        assert errors == []
        assert items[0].question == "What is RAG?"

    def test_skips_rows_with_empty_question(self, svc):
        df = pd.DataFrame({
            "question": ["", "Valid question"],
            "expected_keywords": ["k1", "k2"],
            "reference_answer": ["a1", "a2"],
        })
        items, errors = svc._parse_dataframe(df)
        assert len(items) == 1
        assert len(errors) == 1
        assert "已跳过" in errors[0]

    def test_optional_fields_set_to_none_when_empty(self, svc):
        df = pd.DataFrame({
            "question": ["Q?"],
            "expected_keywords": ["kw"],
            "reference_answer": ["ans"],
            "difficulty": [""],
            "source": [""],
        })
        items, errors = svc._parse_dataframe(df)
        assert len(items) == 1
        assert items[0].difficulty is None
        assert items[0].source is None

    def test_column_names_stripped_and_lowercased(self, svc):
        df = pd.DataFrame({
            "  question  ": ["Q?"],
            "expected_keywords": ["kw"],
            "reference_answer": ["ans"],
        })
        items, errors = svc._parse_dataframe(df)
        assert len(items) == 1

    def test_nan_optional_fields_are_converted_to_none(self, svc):
        df = pd.DataFrame({
            "question": ["Q?"],
            "expected_keywords": ["kw"],
            "reference_answer": ["ans"],
            "difficulty": [pd.NA],
            "source": [float("nan")],
            "notes": [pd.NA],
        })
        items, errors = svc._parse_dataframe(df)
        assert errors == []
        assert len(items) == 1
        assert items[0].difficulty is None
        assert items[0].source is None
        assert items[0].notes is None

    def test_nan_required_fields_are_treated_as_empty(self, svc):
        df = pd.DataFrame({
            "question": [pd.NA],
            "expected_keywords": ["kw"],
            "reference_answer": ["ans"],
        })
        items, errors = svc._parse_dataframe(df)
        assert items == []
        assert len(errors) == 1
        assert "question 为空" in errors[0]


# ---------------------------------------------------------------------------
# dedupe helpers / bulk insert
# ---------------------------------------------------------------------------

class TestDedupeHelpers:
    def test_normalize_dedupe_text_collapses_whitespace(self, svc):
        assert svc._normalize_dedupe_text("  foo \n  bar\tbaz  ") == "foo bar baz"

    def test_build_dedupe_key_ignores_whitespace_differences(self, svc):
        key1 = svc._build_dedupe_key("What is RAG?", "RAG, retrieval", "RAG is ...")
        key2 = svc._build_dedupe_key("  What is RAG?  ", "RAG, retrieval", "RAG   is ...")
        assert key1 == key2

    def test_build_dedupe_key_treats_nan_like_empty(self, svc):
        key1 = svc._build_dedupe_key("Q1", float("nan"), pd.NA)
        key2 = svc._build_dedupe_key("Q1", "", "")
        assert key1 == key2


class TestBulkInsert:
    def test_skips_duplicates_within_same_import_batch(self, svc, mock_session):
        existing_result = MagicMock()
        existing_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = existing_result

        items = [
            EvalQuestionCreate(question="Q1", expected_keywords="k1", reference_answer="a1"),
            EvalQuestionCreate(question="Q1", expected_keywords="k1", reference_answer="a1"),
            EvalQuestionCreate(question="Q2", expected_keywords="k2", reference_answer="a2"),
        ]

        inserted = asyncio.run(svc._bulk_insert(eval_set_id=1, items=items))

        assert inserted == 2
        assert mock_session.add.call_count == 2
        mock_session.commit.assert_called_once()

    def test_skips_duplicates_already_existing_in_database(self, svc, mock_session):
        existing_key = svc._build_dedupe_key("Q1", "k1", "a1")
        existing_result = MagicMock()
        existing_result.scalars.return_value.all.return_value = [existing_key]
        mock_session.execute.return_value = existing_result

        items = [
            EvalQuestionCreate(question="Q1", expected_keywords="k1", reference_answer="a1"),
            EvalQuestionCreate(question="Q2", expected_keywords="k2", reference_answer="a2"),
        ]

        inserted = asyncio.run(svc._bulk_insert(eval_set_id=1, items=items))

        assert inserted == 1
        assert mock_session.add.call_count == 1
        added = mock_session.add.call_args[0][0]
        assert added.question == "Q2"
        mock_session.commit.assert_called_once()


# ---------------------------------------------------------------------------
# import_csv
# ---------------------------------------------------------------------------

class TestImportCsv:
    def test_imports_valid_csv(self, svc, mock_session):
        csv_content = (
            "category,question,expected_keywords,reference_answer\n"
            "concept,What is RAG?,RAG,RAG stands for...\n"
        ).encode("utf-8")

        result_count, errors = asyncio.run(svc.import_csv(eval_set_id=1, content=csv_content))

        assert result_count == 1
        assert errors == []
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

    def test_returns_errors_for_missing_columns(self, svc, mock_session):
        csv_content = "question\nQ1\n".encode("utf-8")

        result_count, errors = asyncio.run(svc.import_csv(eval_set_id=1, content=csv_content))

        assert result_count == 0
        assert len(errors) == 1
        mock_session.add.assert_not_called()


# ---------------------------------------------------------------------------
# import_excel
# ---------------------------------------------------------------------------

class TestImportExcel:
    def test_imports_valid_excel(self, svc, mock_session):
        import io as _io
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["category", "question", "expected_keywords", "reference_answer"])
        ws.append(["concept", "What is RAG?", "RAG", "RAG stands for..."])
        buf = _io.BytesIO()
        wb.save(buf)
        excel_bytes = buf.getvalue()

        result_count, errors = asyncio.run(svc.import_excel(eval_set_id=1, content=excel_bytes))

        assert result_count == 1
        assert errors == []
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

    def test_returns_errors_for_missing_columns_in_excel(self, svc, mock_session):
        import io as _io
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["question"])
        ws.append(["Q1"])
        buf = _io.BytesIO()
        wb.save(buf)
        excel_bytes = buf.getvalue()

        result_count, errors = asyncio.run(svc.import_excel(eval_set_id=1, content=excel_bytes))

        assert result_count == 0
        assert len(errors) == 1
        mock_session.add.assert_not_called()


# ---------------------------------------------------------------------------
# export_csv
# ---------------------------------------------------------------------------

class TestExportCsv:
    def test_exports_all_questions_as_csv(self, svc, mock_session):
        mock_q = _make_mock_question(id=1)
        mock_q.category = "concept"
        mock_q.question = "What is RAG?"
        mock_q.expected_keywords = "RAG"
        mock_q.reference_answer = "RAG is..."
        mock_q.difficulty = "easy"
        mock_q.source = None
        mock_q.notes = None

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_q]
        mock_session.execute.return_value = mock_result

        data = asyncio.run(svc.export_csv(eval_set_id=1))

        assert isinstance(data, bytes)
        text = data.decode("utf-8-sig")
        assert "question" in text
        assert "What is RAG?" in text

    def test_empty_export_has_header_only(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        data = asyncio.run(svc.export_csv(eval_set_id=1))
        text = data.decode("utf-8-sig")

        for col in EXPORT_COLUMNS:
            assert col in text

        lines = [l for l in text.strip().split("\n") if l]
        assert len(lines) == 1  # just the header

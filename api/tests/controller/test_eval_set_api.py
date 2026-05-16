"""Controller tests for EvalSet API endpoints."""

import io
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

EVAL_SET_SVC = "src.controller.workflow.eval_set_api.EvalSetService"


def _mock_set(id=1, name="Test Set", description=None, q_count=0):
    """Return a mock EvalSet-like object."""
    obj = MagicMock()
    obj.id = id
    obj.name = name
    obj.description = description
    obj.deleted_flag = False
    obj.created_at = None
    obj.updated_at = None
    return obj, q_count


def _mock_question(id=1, eval_set_id=1):
    obj = MagicMock()
    obj.id = id
    obj.eval_set_id = eval_set_id
    obj.category = "concept"
    obj.question = "What is RAG?"
    obj.expected_keywords = "RAG"
    obj.reference_answer = "RAG is..."
    obj.difficulty = "easy"
    obj.source = None
    obj.notes = None
    obj.deleted_flag = False
    obj.created_at = None
    return obj


# ---------------------------------------------------------------------------
# GET /api/v1/eval-sets
# ---------------------------------------------------------------------------

class TestListEvalSets:
    def test_returns_200_with_items(self, client):
        from src.schemas.workflow.evaluation import EvalSetInfo

        info = EvalSetInfo(
            id=1, name="Set A", description=None,
            question_count=5, deleted_flag=False,
            created_at=None, updated_at=None,
        )

        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_sets.return_value = ([info], 1)

            resp = client.get("/api/v1/eval-sets")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert body["items"][0]["name"] == "Set A"

    def test_returns_empty_list(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_sets.return_value = ([], 0)

            resp = client.get("/api/v1/eval-sets")

        assert resp.status_code == 200
        assert resp.json()["total"] == 0


# ---------------------------------------------------------------------------
# POST /api/v1/eval-sets
# ---------------------------------------------------------------------------

class TestCreateEvalSet:
    def test_creates_and_returns_201(self, client):
        from src.schemas.workflow.evaluation import EvalSetInfo

        info = EvalSetInfo(
            id=1, name="New Set", description=None,
            question_count=0, deleted_flag=False,
            created_at=None, updated_at=None,
        )

        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_set.return_value = info

            resp = client.post("/api/v1/eval-sets", json={"name": "New Set"})

        assert resp.status_code == 200
        body = resp.json()
        assert body["name"] == "New Set"
        assert body["question_count"] == 0

    def test_missing_name_returns_422(self, client):
        resp = client.post("/api/v1/eval-sets", json={})
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/v1/eval-sets/{id}
# ---------------------------------------------------------------------------

class TestGetEvalSet:
    def test_returns_set_when_found(self, client):
        from src.schemas.workflow.evaluation import EvalSetInfo

        info = EvalSetInfo(
            id=1, name="Found Set", description=None,
            question_count=3, deleted_flag=False,
            created_at=None, updated_at=None,
        )

        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set_info.return_value = info

            resp = client.get("/api/v1/eval-sets/1")

        assert resp.status_code == 200
        assert resp.json()["question_count"] == 3

    def test_returns_404_when_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set_info.return_value = None

            resp = client.get("/api/v1/eval-sets/999")

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# PUT /api/v1/eval-sets/{id}
# ---------------------------------------------------------------------------

class TestUpdateEvalSet:
    def test_updates_and_returns_set(self, client):
        from src.schemas.workflow.evaluation import EvalSetInfo

        info = EvalSetInfo(
            id=1, name="Updated", description=None,
            question_count=0, deleted_flag=False,
            created_at=None, updated_at=None,
        )

        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.update_set.return_value = info

            resp = client.put("/api/v1/eval-sets/1", json={"name": "Updated"})

        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated"

    def test_returns_404_when_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.update_set.return_value = None

            resp = client.put("/api/v1/eval-sets/999", json={"name": "X"})

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /api/v1/eval-sets/{id}
# ---------------------------------------------------------------------------

class TestDeleteEvalSet:
    def test_deletes_and_returns_success(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_set.return_value = True

            resp = client.delete("/api/v1/eval-sets/1")

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_returns_404_when_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_set.return_value = False

            resp = client.delete("/api/v1/eval-sets/999")

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GET /api/v1/eval-sets/{id}/questions
# ---------------------------------------------------------------------------

class TestListQuestions:
    def test_returns_questions(self, client):
        from src.schemas.workflow.evaluation import EvalQuestionInfo

        q = EvalQuestionInfo(
            id=1, eval_set_id=1, category="concept",
            question="What?", expected_keywords="kw",
            reference_answer="ans", difficulty=None,
            source=None, notes=None, created_at=None,
        )

        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = MagicMock()
            mock_svc.list_questions.return_value = ([q], 1)

            resp = client.get("/api/v1/eval-sets/1/questions")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1

    def test_returns_404_when_set_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = None

            resp = client.get("/api/v1/eval-sets/999/questions")

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /api/v1/eval-sets/{id}/questions
# ---------------------------------------------------------------------------

class TestCreateQuestion:
    def test_creates_question(self, client):
        obj = _mock_question(id=1)

        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = MagicMock()
            mock_svc.create_question.return_value = obj

            payload = {
                "question": "What is RAG?",
                "expected_keywords": "RAG",
                "reference_answer": "RAG is...",
            }
            resp = client.post("/api/v1/eval-sets/1/questions", json=payload)

        assert resp.status_code == 200
        assert resp.json()["question"] == "What is RAG?"

    def test_missing_question_returns_422(self, client):
        resp = client.post("/api/v1/eval-sets/1/questions", json={})
        assert resp.status_code == 422

    def test_returns_404_when_set_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = None

            resp = client.post("/api/v1/eval-sets/999/questions", json={
                "question": "Q?", "expected_keywords": "k", "reference_answer": "a"
            })

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# PUT /api/v1/eval-sets/{id}/questions/{qid}
# ---------------------------------------------------------------------------

class TestUpdateQuestion:
    def test_updates_question(self, client):
        obj = _mock_question(id=1)
        obj.question = "Updated?"

        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.update_question.return_value = obj

            resp = client.put("/api/v1/eval-sets/1/questions/1", json={"question": "Updated?"})

        assert resp.status_code == 200
        assert resp.json()["question"] == "Updated?"

    def test_returns_404_when_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.update_question.return_value = None

            resp = client.put("/api/v1/eval-sets/1/questions/999", json={"question": "X?"})

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /api/v1/eval-sets/{id}/questions/{qid}
# ---------------------------------------------------------------------------

class TestDeleteQuestion:
    def test_deletes_question(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_question.return_value = True

            resp = client.delete("/api/v1/eval-sets/1/questions/1")

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_returns_404_when_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_question.return_value = False

            resp = client.delete("/api/v1/eval-sets/1/questions/999")

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /api/v1/eval-sets/{id}/import/csv
# ---------------------------------------------------------------------------

class TestImportCsv:
    def test_imports_csv_and_returns_count(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = MagicMock()
            mock_svc.import_csv.return_value = (3, [])

            csv_bytes = (
                "category,question,expected_keywords,reference_answer\n"
                "concept,Q1,k1,a1\nconcept,Q2,k2,a2\nconcept,Q3,k3,a3\n"
            ).encode()

            resp = client.post(
                "/api/v1/eval-sets/1/import/csv",
                files={"file": ("test.csv", io.BytesIO(csv_bytes), "text/csv")},
            )

        assert resp.status_code == 200
        assert resp.json()["imported"] == 3

    def test_returns_404_when_set_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = None

            resp = client.post(
                "/api/v1/eval-sets/999/import/csv",
                files={"file": ("t.csv", io.BytesIO(b"q,e,r\n"), "text/csv")},
            )

        assert resp.status_code == 404

    def test_returns_400_on_parse_error(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = MagicMock()
            mock_svc.import_csv.side_effect = ValueError("bad format")

            resp = client.post(
                "/api/v1/eval-sets/1/import/csv",
                files={"file": ("bad.csv", io.BytesIO(b"garbage"), "text/csv")},
            )

        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# POST /api/v1/eval-sets/{id}/import/excel
# ---------------------------------------------------------------------------

class TestImportExcel:
    def test_imports_excel_and_returns_count(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = MagicMock()
            mock_svc.import_excel.return_value = (2, [])

            excel_bytes = b"PK\x03\x04"  # minimal xlsx-like bytes (service is mocked)
            resp = client.post(
                "/api/v1/eval-sets/1/import/excel",
                files={"file": ("test.xlsx", io.BytesIO(excel_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )

        assert resp.status_code == 200
        assert resp.json()["imported"] == 2

    def test_returns_404_when_set_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = None

            resp = client.post(
                "/api/v1/eval-sets/999/import/excel",
                files={"file": ("t.xlsx", io.BytesIO(b"PK"), "application/vnd.ms-excel")},
            )

        assert resp.status_code == 404

    def test_returns_400_on_parse_error(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = MagicMock()
            mock_svc.import_excel.side_effect = ValueError("bad xlsx")

            resp = client.post(
                "/api/v1/eval-sets/1/import/excel",
                files={"file": ("bad.xlsx", io.BytesIO(b"garbage"), "application/vnd.ms-excel")},
            )

        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# GET /api/v1/eval-sets/{id}/export/csv
# ---------------------------------------------------------------------------

class TestExportCsv:
    def test_exports_csv_content(self, client):
        csv_data = "category,question\nconcept,Q1\n".encode("utf-8-sig")

        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = MagicMock()
            mock_svc.export_csv.return_value = csv_data

            resp = client.get("/api/v1/eval-sets/1/export/csv")

        assert resp.status_code == 200
        assert b"question" in resp.content

    def test_returns_404_when_set_not_found(self, client):
        with patch(EVAL_SET_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_set.return_value = None

            resp = client.get("/api/v1/eval-sets/999/export/csv")

        assert resp.status_code == 404

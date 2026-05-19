import pytest

if __name__ == "__main__":
    pytest.main(["-v", "api/tests/controller/test_evaluation_task_api.py::TestListEvaluationRuns::test_returns_list", "--tb=short"])

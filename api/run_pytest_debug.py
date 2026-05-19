import pytest
import os
import sys
import logging

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    sys.exit(pytest.main(["-v", "tests/controller/test_evaluation_task_api.py::TestListEvaluationRuns::test_returns_list", "-o", "log_cli=true", "-o", "log_cli_level=DEBUG"]))

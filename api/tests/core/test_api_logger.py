from src.core.api_logger.api_logger import MAX_LOG_LENGTH, truncate_log_string
from src.core.config import API_LOG_MAX_LENGTH


def test_api_log_max_length_comes_from_config():
    assert MAX_LOG_LENGTH == API_LOG_MAX_LENGTH


def test_truncate_log_string_uses_configured_limit():
    content = "a" * (MAX_LOG_LENGTH + 10)

    truncated = truncate_log_string(content)

    assert truncated.startswith("a" * MAX_LOG_LENGTH)
    assert "... (" in truncated

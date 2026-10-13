"""评测执行客户端：QAQueryPort 实现（HTTP / inproc 双承载）。"""

from eval_runner.client.qa_http_client import (  # noqa: F401
    QaAnswerError,
    QaHttpClient,
    execution_mode,
)

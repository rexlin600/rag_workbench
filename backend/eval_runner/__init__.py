"""RAG Workbench 评测执行服务（R2 自 benchmark 包更名迁入）。

- ``python -m eval_runner``：评测 worker 进程（领取 eval_runs pending 行执行）；
- ``eval_runner.api``：服务门面（claim / execute / cancel 钩子，供路由与测试）；
- ``eval_runner.ragas``：domains.eval RAGAS 沙箱的再导出（保持原位只读复用）；
- ``eval_runner.client.qa_http_client``：QAQueryPort 的 HTTP 实现（回打 core）。

依赖方向：eval_runner → foundation（架构测试强制，禁止反向/横向）。
"""

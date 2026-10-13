"""后台任务设置：worker 并发 / 轮询 / 评测预算。

消费方（ingest / benchmark worker、graph 抽取、评测执行）逐步从直接读环境
变量迁移到这里；未迁移前 env 覆盖行为不变（同名变量、同默认值）。
"""

import os

# ─── 图谱抽取（worker 并发窗口 + 限流退避）───────────────────────────────────

# 图谱抽取并发窗口数：纯 IO 等待型任务，上限受 LLM 供应商有效并发约束；
# 超额请求由 429 指数退避兜底，只会拖慢不会打挂。sweep 实测：4/8/16/32 → 259/137/134/133s，
# 拐点在 8，16/32 持平属平台侧排队压并发，加并发零收益
GRAPH_EXTRACT_CONCURRENCY = int(os.getenv("GRAPH_EXTRACT_CONCURRENCY", "8"))
# 限流退避重试次数（2/4/8/16/30s 指数退避）
GRAPH_EXTRACT_RATE_RETRIES = int(os.getenv("GRAPH_EXTRACT_RATE_RETRIES", "5"))

# ─── worker 轮询（ingest / benchmark 出进程 worker 的队列轮询间隔）──────────

GRAPH_WORKER_POLL_INTERVAL = float(os.getenv("GRAPH_WORKER_POLL_INTERVAL", "2"))
EVAL_WORKER_POLL_INTERVAL = float(os.getenv("EVAL_WORKER_POLL_INTERVAL", "2"))

# ─── 评测预算（评测执行的单题/单指标开销上限）────────────────────────────────

# 单题 QA 执行与评分的超时预算（秒）
EVAL_QA_ITEM_TIMEOUT = int(os.getenv("EVAL_QA_ITEM_TIMEOUT", "500"))
EVAL_QA_ATTEMPT_TIMEOUT = float(os.getenv("EVAL_QA_ATTEMPT_TIMEOUT", "240"))
EVAL_QA_MAX_ATTEMPTS = int(os.getenv("EVAL_QA_MAX_ATTEMPTS", "2"))
EVAL_QA_RETRY_DELAY = float(os.getenv("EVAL_QA_RETRY_DELAY", "1"))
EVAL_SCORE_ITEM_TIMEOUT = float(os.getenv("EVAL_SCORE_ITEM_TIMEOUT", "360"))
# RAGAS：单指标预算（秒）与上下文截断
RAGAS_TIMEOUT = int(os.getenv("RAGAS_TIMEOUT", "300"))
RAGAS_MAX_CONTEXTS = int(os.getenv("EVAL_RAGAS_MAX_CONTEXTS", "8"))

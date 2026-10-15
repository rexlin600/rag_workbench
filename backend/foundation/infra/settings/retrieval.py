"""检索与问答设置：QA 编排 / 上下文 / 重排 / 图检索预算。

QA 与检索域原先散落在 domains/qa 各服务里的 ``os.getenv`` 统一收口在这里。
接口约定：大写常量在进程 import 时固化；小写函数每次调用现读环境变量
（测试需要 monkeypatch.setenv 运行时覆盖的参数用函数形态，
如 ``graph_*_total_timeout_seconds``）。
"""

import os

# ─── 问答编排 ────────────────────────────────────────────────────────────────

# 问答编排解析结果缓存秒数
QA_CONFIG_CACHE_TTL = int(os.getenv("QA_CONFIG_CACHE_TTL", "30"))
# 单次检索上下文文档上限
MAX_CONTEXT_DOCS = int(os.getenv("MAX_CONTEXT_DOCS", "50"))
# 首 Token 优化：无对话历史也无记忆注入时首轮免改写（改写是首 Token 前的
# 一次完整 LLM 往返）；设为 0/false 可恢复逐轮改写
REWRITE_SKIP_NO_HISTORY = os.getenv("REWRITE_SKIP_NO_HISTORY", "1").strip().lower() not in {
    "0", "false", "no", "off",
}

# ─── 重排 ────────────────────────────────────────────────────────────────────

# 精排预算：超时/失败降级为精排前排序，保证回答可用性优先于精排收益
RERANK_TIMEOUT_SECONDS = float(os.getenv("RERANK_TIMEOUT_SECONDS", "3"))

# ─── 图检索预算（阶段配比由代码内部推导，任一阶段超时 fail-open）────────────

def graph_local_total_timeout_seconds() -> float:
    """局部图检索路径总预算（秒），运行时读 env。"""
    return float(os.getenv("GRAPH_LOCAL_TOTAL_TIMEOUT_SECONDS", "45"))


def graph_global_total_timeout_seconds() -> float:
    """全局图检索路径总预算（秒），运行时读 env。"""
    return float(os.getenv("GRAPH_GLOBAL_TOTAL_TIMEOUT_SECONDS", "60"))

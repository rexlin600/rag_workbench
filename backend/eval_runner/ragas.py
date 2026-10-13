"""RAGAS 评测子包再导出（方案 B 的 ragas/ 迁入改为原位复用）。

``foundation/domains/eval/services/ragas/`` 保留原位（RAGAS 沙箱、指标构建、
适配层），domains 既有文件禁改——本模块做纯再导出，eval_runner 内部与外部
调用方统一从 ``eval_runner.ragas`` 取用，后续若 ragas 物理迁入只需改本文件。
"""

from foundation.domains.eval.services.ragas.compat import (  # noqa: F401
    ensure_ragas_importable as ensure_ragas_importable,
)
from foundation.domains.eval.services.ragas.metrics import (  # noqa: F401
    build_offline_metrics as build_offline_metrics,
)
from foundation.domains.eval.services.ragas.ragas_adapters import (  # noqa: F401
    build_ragas_embeddings as build_ragas_embeddings,
    build_ragas_llm as build_ragas_llm,
)
from foundation.domains.eval.services.ragas.ragas_sandbox import (  # noqa: F401
    RagasSandboxError as RagasSandboxError,
    RagasSandboxTimeout as RagasSandboxTimeout,
    aevaluate_in_sandbox as aevaluate_in_sandbox,
)

"""RAGAS 离线评估指标构建器（需 ground truth）"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from foundation.domains.eval.services.ragas.compat import ensure_ragas_importable

ensure_ragas_importable()  # 必须先于 ragas 导入（langchain-community vertexai 兼容）

from ragas.metrics import (  # noqa: E402
    AnswerRelevancy,
    ContextRecall,
    Faithfulness,
)
from ragas.metrics._context_precision import (  # noqa: E402
    QAC,
    LLMContextPrecisionWithReference,
    Verification,
)
from ragas.metrics.base import ensembler  # noqa: E402
from ragas.prompt import PydanticPrompt  # noqa: E402
from foundation.domains.ai_config.schemas.runtime_config import PromptTemplateRuntime  # noqa: E402
from foundation.domains.ai_config.services.required_prompt_template_service import (  # noqa: E402
    render_required_template,
)


class ConfiguredContextPrecisionPrompt(PydanticPrompt[QAC, Verification]):
    """配置驱动的 ContextPrecision Prompt。

    提示词由外部「提示词模板管理（cfg_prompt_template）」统一驱动，
    严格禁止在代码中写死提示词正文与判断准则。
    """

    name: str = "context_precision"
    input_model = QAC
    output_model = Verification

    def __init__(self, template: PromptTemplateRuntime):
        super().__init__()
        self.name = "context_precision"
        self.template = template

    def to_string(self, data: Optional[QAC] = None) -> str:
        if data is None:
            return ""
        rendered_user = render_required_template(
            self.template,
            question=data.question,
            context=data.context,
            answer=data.answer,
        )
        system = (self.template.system_prompt or "").strip()
        if system:
            return f"{system}\n\n{rendered_user.strip()}\n\nOutput: "
        return f"{rendered_user.strip()}\n\nOutput: "


@dataclass
class ConfiguredContextPrecision(LLMContextPrecisionWithReference):
    """配置驱动的 ContextPrecision 指标。

    name 必须保持 "context_precision"：aevaluate 结果按 metric.name 映射分数列。
    """

    name: str = "context_precision"
    context_precision_prompt: PydanticPrompt = field(default=None)

    def __init__(self, llm=None, *, template: PromptTemplateRuntime):
        super().__init__(llm=llm)
        self.name = "context_precision"
        self.context_precision_prompt = ConfiguredContextPrecisionPrompt(template)

    async def _ascore(self, row: Dict[str, Any], callbacks) -> float:
        """受控并行计算每条上下文的 verdict。

        RAGAS 原实现逐条串行请求 Judge；top-k=20 时单一 ContextPrecision
        指标就可能耗尽整题预算。这里最多并行 2 条，且底层 RAGAS LLM 已有
        跨进程 Provider semaphore，因此不与 QA/图任务形成无界并发。
        """
        assert self.llm is not None, "LLM is not set"
        question, contexts, answer = self._get_row_attributes(row)
        # ContextPrecision 是逐上下文的结构化 Judge 调用。供应商偶发长尾时，
        # 8 条证据会线性放大成数分钟评分，且不会改善 QA 本身。仅取检索排序
        # 最靠前的少量证据作为可复现的评测样本；检索/生成仍保留完整上下文。
        try:
            context_limit = int(os.getenv("EVAL_RAGAS_PRECISION_CONTEXTS", "2"))
        except ValueError:
            context_limit = 2
        contexts = contexts[: min(4, max(1, context_limit))]
        try:
            concurrency = int(os.getenv("EVAL_RAGAS_CONTEXT_PRECISION_CONCURRENCY", "2"))
        except ValueError:
            concurrency = 2
        concurrency = min(2, max(1, concurrency))
        semaphore = asyncio.Semaphore(concurrency)

        async def _judge(context: str):
            async with semaphore:
                verdicts = await self.context_precision_prompt.generate_multiple(
                    data=QAC(question=question, context=context, answer=answer),
                    llm=self.llm,
                    callbacks=callbacks,
                )
                return [result.model_dump() for result in verdicts]

        responses = await asyncio.gather(*(_judge(context) for context in contexts))
        answers = []
        for response in responses:
            aggregate = ensembler.from_discrete([response], "verdict")
            answers.append(Verification(**aggregate[0]))
        return self._calculate_average_precision(answers)


# 保留别名以兼容外部引用
PartialUsefulContextPrecision = ConfiguredContextPrecision


def build_offline_metrics(
    ragas_llm,
    ragas_embeddings,
    *,
    eval_prompt_template: Optional[PromptTemplateRuntime] = None,
    include_context_metrics: bool = True,
) -> Dict[str, Any]:
    """
    构建离线评估指标集。返回 {metric_key: metric_instance}，仅含可运行的指标。
    AnswerRelevancy 需要 embedding，未配置时不包含在返回值中。
    key 名与 EvalRunItem 字段名一致，可直接用于 ragas.evaluate() 结果映射。

    评测任务必须提供配置的 eval_prompt_template，不允许在代码中写死提示词。
    """
    if include_context_metrics and eval_prompt_template is None:
        raise ValueError("评测任务必须提供配置的提示词模板（eval_prompt_template），不允许在代码中写死提示词")

    metrics: Dict[str, Any] = {}
    if include_context_metrics:
        metrics.update({
            "faithfulness": Faithfulness(llm=ragas_llm),
            "context_precision": ConfiguredContextPrecision(
                llm=ragas_llm,
                template=eval_prompt_template,
            ),
            "context_recall": ContextRecall(llm=ragas_llm),
        })
    if ragas_embeddings is not None:
        metrics["answer_relevancy"] = AnswerRelevancy(llm=ragas_llm, embeddings=ragas_embeddings)
    return metrics

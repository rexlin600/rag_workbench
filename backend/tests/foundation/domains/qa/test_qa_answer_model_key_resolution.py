"""QA 应答模型 model_key 解析：目录键精确命中 + provider/model_name 回退。

契约口径 model_key = provider/model（响应不含 model_key 列，前端只能拼接
provider/model 下发）；UI 自定义端点模型该列为空，必须靠回退才能解析，
否则问答侧报「model_key 未找到可用模型配置」。
"""

import pytest

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.qa.services.qa_answer_service import (
    QaInvalidRequestError,
    _resolve_llm_config_id_by_model_key,
)


def _llm(**over) -> LLMConfig:
    base = dict(
        provider="aliyun",
        provider_display_name="Aliyun",
        model_name="qwen3.8-flash",
        model_display_name="Qwen3.8-Flash",
        model_type="chat",
        is_enabled=True,
        deleted_flag=False,
    )
    base.update(over)
    return LLMConfig(**base)


async def test_model_key_exact_column_hit(async_session):
    row = _llm(model_key="Alibaba/qwen3.8-flash")
    async_session.add(row)
    await async_session.commit()
    got = await _resolve_llm_config_id_by_model_key(async_session, "Alibaba/qwen3.8-flash")
    assert got == row.id


async def test_model_key_falls_back_to_provider_model_name(async_session):
    """model_key 列为空（UI 自建模型）→ 回退 provider/model_name 匹配（大小写不敏感）。"""
    row = _llm(model_key=None)
    async_session.add(row)
    await async_session.commit()
    got = await _resolve_llm_config_id_by_model_key(async_session, "aliyun/Qwen3.8-Flash")
    assert got == row.id


async def test_model_key_skips_disabled_rows(async_session):
    async_session.add(_llm(model_key=None, is_enabled=False))
    await async_session.commit()
    with pytest.raises(QaInvalidRequestError):
        await _resolve_llm_config_id_by_model_key(async_session, "aliyun/qwen3.8-flash")


async def test_model_key_no_match_raises(async_session):
    async_session.add(_llm(model_key=None))
    await async_session.commit()
    with pytest.raises(QaInvalidRequestError):
        await _resolve_llm_config_id_by_model_key(async_session, "aliyun/missing-model")

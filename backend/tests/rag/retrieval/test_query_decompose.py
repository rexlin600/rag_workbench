"""查询分解单测：聚合问句判定 / 输出契约解析 / fail-open。"""
from types import SimpleNamespace

import pytest

from foundation.domains.qa.services.retrieval.query_decompose import (
    decompose_query,
    is_aggregation_query,
    parse_sub_queries,
)


def test_is_aggregation_query_matches_global_set_phrasing():
    """全局题集句式（主要涉及/概括/主题级）触发；单跳事实题不触发。"""
    assert is_aggregation_query("围绕华住集团，知识库中主要涉及哪些方面的信息？")
    assert is_aggregation_query("2023年，山西在知识库中主要涉及哪些重要事件？请分点概括")
    assert is_aggregation_query("欧盟委员会的工作发展趋势如何？")
    assert not is_aggregation_query("珠肇高铁什么时候通车")
    assert not is_aggregation_query("")


def test_parse_sub_queries_contract():
    valid = parse_sub_queries(
        '{"sub_queries": ["华住集团 财报 业绩", "华住集团 门店扩张", "华住集团 品牌矩阵"]}',
        max_sub_queries=4, max_query_chars=200, question="围绕华住集团主要涉及什么",
    )
    assert len(valid) == 3
    assert valid[0] == "华住集团 财报 业绩"


def test_parse_sub_queries_dedup_and_self_exclusion():
    out = parse_sub_queries(
        '{"sub_queries": ["a b", "a b", "c d", "  ", "围绕华住集团主要涉及什么"]}',
        max_sub_queries=4, max_query_chars=200, question="围绕华住集团主要涉及什么",
    )
    assert out == ["a b", "c d"]  # 去重 + 剔空 + 剔与原问句相同


def test_parse_sub_queries_truncates_and_caps():
    out = parse_sub_queries(
        '{"sub_queries": ["%s", "b", "c", "d", "e"]}' % ("长" * 500),
        max_sub_queries=3, max_query_chars=100, question="q",
    )
    assert len(out) == 3
    assert out[0].endswith("…") and len(out[0]) <= 101


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        '["a", "b"]',                    # 不是对象
        '{"queries": ["a", "b"]}',       # 缺 sub_queries 键
        '{"sub_queries": "a,b"}',        # 不是数组
        '{"sub_queries": ["唯一一条"]}',  # 有效条数 < 2
        '{"sub_queries": []}',
    ],
)
def test_parse_sub_queries_rejects_invalid(raw):
    with pytest.raises(ValueError):
        parse_sub_queries(raw, max_sub_queries=4, max_query_chars=200, question="q")


async def test_decompose_query_ok_path():
    template = SimpleNamespace(
        id=1, template_type=7, system_prompt="SYS", user_prompt_template="{{question}}"
    )
    llm = SimpleNamespace(provider="Alibaba", model_name="qwen")

    async def call_llm(system, user, llm_obj, params, *, purpose):
        assert system == "SYS" and "{{" not in user
        return SimpleNamespace(content='{"sub_queries": ["s1 财报", "s2 扩张"]}')

    subs, trace = await decompose_query(
        "围绕 X 主要涉及什么", llm=llm, llm_parameters=None, template=template,
        max_sub_queries=4, max_query_chars=100, call_llm=call_llm,
    )
    assert subs == ["s1 财报", "s2 扩张"]
    assert trace["status"] == "ok"


async def test_decompose_query_template_missing_skips():
    async def call_llm(*a, **k):  # pragma: no cover - 不应被调用
        raise AssertionError("模板缺失时不应调用 LLM")

    subs, trace = await decompose_query(
        "q", llm=SimpleNamespace(), llm_parameters=None, template=None,
        max_sub_queries=4, max_query_chars=100, call_llm=call_llm,
    )
    assert subs == []
    assert trace["status"] == "skipped"


async def test_decompose_query_llm_failure_fails_open():
    template = SimpleNamespace(
        id=1, template_type=7, system_prompt="SYS", user_prompt_template="{{question}}"
    )

    async def call_llm(*a, **k):
        raise RuntimeError("LLM 超时")

    subs, trace = await decompose_query(
        "q", llm=SimpleNamespace(), llm_parameters=None, template=template,
        max_sub_queries=4, max_query_chars=100, call_llm=call_llm,
    )
    assert subs == []
    assert trace["status"] == "error"

import asyncio

import pytest


@pytest.fixture(autouse=True)
def _ensure_event_loop():
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())


def without_trace(d: dict) -> dict:
    """graph_node_tracer 向所有节点返回值注入 trace 键；测试时排除它以验证业务逻辑。"""
    return {k: v for k, v in d.items() if k != "trace"}


@pytest.fixture
def without_trace_fn():
    return without_trace

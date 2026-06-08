import pytest


def test_scorer_module_is_stub():
    from graphrag_app.engine.bm25 import scorer
    assert scorer.__doc__ is not None
    assert "暂未实现" in scorer.__doc__

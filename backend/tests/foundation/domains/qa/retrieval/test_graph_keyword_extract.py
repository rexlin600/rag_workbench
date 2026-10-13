"""graph_global 双层关键词抽取单测：解析/归一/缓存命中/fail-open。"""
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import pytest

from foundation.domains.qa.services.retrieval.graph_keyword_extract import (
    GraphKeywordService,
    _normalize_keywords,
)


class _Resp:
    def __init__(self, content: str):
        self.content = content


class _FakeRunnable:
    """记录调用并返回预设内容；可注入异常模拟 LLM 失败。"""

    last_calls: List[Any] = []
    responses: List[Any] = []
    raise_exc: Optional[Exception] = None

    def __init__(self, llm_config, fresh_model=True, runtime_params=None):
        pass

    async def ainvoke(self, messages):
        type(self).last_calls.append(messages)
        if type(self).raise_exc is not None:
            raise type(self).raise_exc
        return type(self).responses.pop(0)

    @classmethod
    def reset(cls, responses=None, raise_exc=None):
        cls.last_calls = []
        cls.responses = list(responses or [])
        cls.raise_exc = raise_exc


class _FakeCache:
    def __init__(self, stored: Optional[Dict[str, Any]] = None):
        self.stored = stored
        self.puts: List[tuple] = []

    async def get(self, scene, model_identity, prompt):
        return self.stored

    async def put(self, scene, model_identity, prompt, result, **kw):
        self.puts.append((scene, prompt, result))


@pytest.fixture
def llm_config():
    return SimpleNamespace(provider="zhipu", model_name="test-llm")


def _service(llm_config, cache=None):
    return GraphKeywordService(llm_config=llm_config, cache=cache)


async def test_extract_parses_llm_json(llm_config, monkeypatch):
    monkeypatch.setattr(
        "foundation.engine.provider.adapters.llm.runnable.LLMRunnable", _FakeRunnable)
    _FakeRunnable.reset(responses=[
        _Resp('{"ll_keywords": ["韩立", "辟邪神雷"], "hl_keywords": ["击杀", "斗法结果"]}'),
    ])
    out = await _service(llm_config).extract("韩立如何击杀天哭老人")
    assert out["ll_keywords"] == ["韩立", "辟邪神雷"]
    assert out["hl_keywords"] == ["击杀", "斗法结果"]


async def test_extract_normalizes_and_dedupes(llm_config, monkeypatch):
    monkeypatch.setattr(
        "foundation.engine.provider.adapters.llm.runnable.LLMRunnable", _FakeRunnable)
    _FakeRunnable.reset(responses=[
        _Resp('{"ll_keywords": "韩立，韩立、墨大夫", "hl_keywords": ["斗法"]}'),
    ])
    out = await _service(llm_config).extract("韩立与墨大夫")
    assert out["ll_keywords"] == ["韩立", "墨大夫"]  # 字符串逗号归一 + 去重


async def test_extract_caps_six_keywords_per_level(llm_config, monkeypatch):
    monkeypatch.setattr(
        "foundation.engine.provider.adapters.llm.runnable.LLMRunnable", _FakeRunnable)
    _FakeRunnable.reset(responses=[
        _Resp('{"ll_keywords": ["a","b","c","d","e","f","g"], "hl_keywords": ["x"]}'),
    ])
    out = await _service(llm_config).extract("q")
    assert len(out["ll_keywords"]) == 6


async def test_extract_empty_question_returns_empty(llm_config):
    assert await _service(llm_config).extract("  ") == {}


async def test_extract_llm_failure_fails_open(llm_config, monkeypatch):
    monkeypatch.setattr(
        "foundation.engine.provider.adapters.llm.runnable.LLMRunnable", _FakeRunnable)
    _FakeRunnable.reset(raise_exc=RuntimeError("供应商超时"))
    assert await _service(llm_config).extract("韩立如何击杀天哭") == {}


async def test_extract_invalid_json_returns_empty(llm_config, monkeypatch):
    monkeypatch.setattr(
        "foundation.engine.provider.adapters.llm.runnable.LLMRunnable", _FakeRunnable)
    _FakeRunnable.reset(responses=[_Resp("这不是 JSON")])
    assert await _service(llm_config).extract("q") == {}


async def test_extract_all_empty_groups_returns_empty(llm_config, monkeypatch):
    monkeypatch.setattr(
        "foundation.engine.provider.adapters.llm.runnable.LLMRunnable", _FakeRunnable)
    _FakeRunnable.reset(responses=[_Resp('{"ll_keywords": [], "hl_keywords": []}')])
    assert await _service(llm_config).extract("q") == {}


async def test_cache_hit_skips_llm(llm_config):
    _FakeRunnable.reset()
    cache = _FakeCache(stored={"ll_keywords": ["韩立"], "hl_keywords": ["击杀"]})
    out = await _service(llm_config, cache=cache).extract("韩立如何击杀天哭")
    assert out == {"ll_keywords": ["韩立"], "hl_keywords": ["击杀"]}
    assert _FakeRunnable.last_calls == []  # 未触 LLM


async def test_cache_put_after_success(llm_config, monkeypatch):
    monkeypatch.setattr(
        "foundation.engine.provider.adapters.llm.runnable.LLMRunnable", _FakeRunnable)
    _FakeRunnable.reset(responses=[
        _Resp('{"ll_keywords": ["a"], "hl_keywords": ["b"]}'),
    ])
    cache = _FakeCache()
    await _service(llm_config, cache=cache).extract("q")
    assert len(cache.puts) == 1
    scene, prompt, result = cache.puts[0]
    assert scene == "graph_keywords"
    assert result == {"ll_keywords": ["a"], "hl_keywords": ["b"]}


def test_render_prompts_includes_question(llm_config):
    system, user = _service(llm_config).render_prompts("韩立如何击杀天哭")
    assert "韩立如何击杀天哭" in user
    assert "ll_keywords" in system and "hl_keywords" in system


def test_normalize_keywords_garbage_input():
    assert _normalize_keywords(None) == []
    assert _normalize_keywords(123) == []
    assert _normalize_keywords(["  ", "a", "a"]) == ["a"]

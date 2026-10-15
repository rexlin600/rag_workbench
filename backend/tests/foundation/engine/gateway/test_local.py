"""进程内网关（gateway.local）测试：配置装配 + chat/embed/rerank/stream 分发。

适配器全部用假实现（monkeypatch 工厂/LLMRunnable），不打任何真实 API；
DB 访问经假会话工厂注入，覆盖「行缺失 → ConfigNotFoundError」。
"""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from foundation.contracts.gateway import (
    ChatRequest,
    ConfigRef,
    EmbedRequest,
    RerankRequest,
    StreamChunkType,
)
from foundation.engine.gateway.local import ConfigNotFoundError, LocalModelGateway

# --------------------------------------------------------------------- 假 DB
_LLM_ROW = SimpleNamespace(
    id=1,
    provider="zhipu",
    model_name="glm-4",
    base_url=None,
    api_key_env=None,
    default_parameters={"temperature": 0.3},
    provider_extra={},
    extra_headers=None,
    supports_streaming=True,
    supports_reasoning=False,
)
_EMBED_ROW = SimpleNamespace(
    id=2,
    provider="zhipu",
    model_name="embedding-3",
    is_local=False,
    dimensions=[1024],
    max_input_length=8192,
    tokenizer_path=None,
    base_url=None,
    api_key_env=None,
    model_config_extra={"request_timeout": 20},
)
_RERANK_ROW = SimpleNamespace(
    id=3,
    provider="zhipu",
    model_name="rerank-2",
    base_url=None,
    tokenizer_path=None,
    parameters=[{"name": "top_n", "value": 5}],
    score_min=0.0,
    score_max=1.0,
)
_ROWS = {"ai_llm_configs": _LLM_ROW, "ai_embedding_configs": _EMBED_ROW, "ai_rerank_configs": _RERANK_ROW}


class _FakeResult:
    def __init__(self, row: SimpleNamespace | None) -> None:
        self._row = row

    def mappings(self) -> "_FakeResult":
        return self

    def first(self) -> SimpleNamespace | None:
        return self._row


class _FakeSession:
    async def execute(self, stmt, params: dict | None = None) -> _FakeResult:
        table = next((t for t in _ROWS if t in str(stmt)), None)
        wanted = (params or {}).get("config_id")
        row = _ROWS.get(table) if table else None
        if row is not None and wanted != row.id:
            row = None
        return _FakeResult(row)


def _gateway() -> LocalModelGateway:
    @asynccontextmanager
    async def factory():
        yield _FakeSession()

    return LocalModelGateway(session_factory=factory)


def _chat_request() -> ChatRequest:
    return ChatRequest(
        config_ref=ConfigRef(kind="llm", config_id=1),
        messages=[{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}],
    )


# ---------------------------------------------------------------------- chat
class _FakeRunnable:
    last_instance: "_FakeRunnable | None" = None

    def __init__(self, cfg, runtime_params: dict | None = None):
        self.cfg = cfg
        self.runtime_params = runtime_params or {}
        _FakeRunnable.last_instance = self

    async def ainvoke(self, messages):
        from foundation.engine.provider.adapters.llm.types import LLMResponse

        assert messages[0] == {"role": "system", "content": "s"}
        return LLMResponse(
            content="hello",
            reasoning_content="thinking",
            input_tokens=3,
            output_tokens=5,
            total_tokens=8,
            model=self.cfg.model_name,
        )


async def test_chat_dispatches_to_llm_runnable(monkeypatch):
    from foundation.engine.provider.adapters.llm import runnable as runnable_mod

    monkeypatch.setattr(runnable_mod, "LLMRunnable", _FakeRunnable)
    result = await _gateway().chat(_chat_request())
    assert result.text == "hello"
    assert result.reasoning == "thinking"
    assert result.usage["total_tokens"] == 8
    # 配置视图装配正确（duck-type 字段）
    assert _FakeRunnable.last_instance.cfg.model_name == "glm-4"
    assert _FakeRunnable.last_instance.cfg.default_parameters == {"temperature": 0.3}


async def test_chat_config_missing_raises(monkeypatch):
    from foundation.engine.provider.adapters.llm import runnable as runnable_mod

    monkeypatch.setattr(runnable_mod, "LLMRunnable", _FakeRunnable)
    gateway = _gateway()
    bad = ChatRequest(
        config_ref=ConfigRef(kind="llm", config_id=999),
        messages=[{"role": "user", "content": "hi"}],
    )
    with pytest.raises(ConfigNotFoundError):
        await gateway.chat(bad)


# --------------------------------------------------------------- stream_chat
async def test_stream_chat_maps_chunks_and_appends_done(monkeypatch):
    from foundation.engine.provider.adapters.llm import runnable as runnable_mod
    from foundation.engine.provider.adapters.llm.types import StreamChunk as LLMChunk
    from foundation.engine.provider.adapters.llm.types import StreamChunkType as LLMType

    class _StreamRunnable(_FakeRunnable):
        async def astream_chunks(self, messages):
            yield LLMChunk(type=LLMType.REASONING, content="th")
            yield LLMChunk(type=LLMType.TOKEN, content="he")
            yield LLMChunk(type=LLMType.USAGE, input_tokens=2, output_tokens=3)

    monkeypatch.setattr(runnable_mod, "LLMRunnable", _StreamRunnable)
    chunks = [chunk async for chunk in _gateway().stream_chat(_chat_request())]
    assert [c.type for c in chunks] == [
        StreamChunkType.REASONING,
        StreamChunkType.TOKEN,
        StreamChunkType.USAGE,
        StreamChunkType.DONE,
    ]
    assert chunks[1].text == "he"
    assert chunks[2].usage == {"input_tokens": 2, "output_tokens": 3}


# --------------------------------------------------------------------- embed
async def test_embed_uses_strategy_with_row_config(monkeypatch):
    from foundation.engine.provider.adapters.embed import factory as embed_factory_mod

    captured: dict = {}

    class _FakeStrategy:
        def embed(self, text: str, dimension: int) -> list[float]:
            captured["texts"].append(text)
            captured["dims"].append(dimension)
            return [0.1, 0.2]

    def fake_create(provider, model_name, model_config):
        captured["create"] = (provider, model_name, model_config)
        return _FakeStrategy()

    monkeypatch.setattr(embed_factory_mod.EmbeddingStrategyFactory, "create", fake_create)
    captured["texts"] = []
    captured["dims"] = []

    request = EmbedRequest(
        config_ref=ConfigRef(kind="embedding", config_id=2),
        texts=["a", "b"],
        purpose="query",
    )
    result = await _gateway().embed(request)
    assert result.vectors == [[0.1, 0.2], [0.1, 0.2]]
    provider, model_name, model_config = captured["create"]
    assert (provider, model_name) == ("zhipu", "embedding-3")
    # 显式列覆盖 extra：dimensions 来自列，request_timeout 来自 model_config_extra
    assert model_config["dimensions"] == [1024]
    assert model_config["request_timeout"] == 20
    # 维度取白名单首项
    assert captured["dims"] == [1024, 1024]


# -------------------------------------------------------------------- rerank
async def test_rerank_maps_scores_back_to_document_order(monkeypatch):
    from foundation.engine.provider.adapters.rerank import factory as rerank_factory_mod
    from foundation.engine.provider.adapters.rerank.types import RerankResponse, RerankResult

    captured: dict = {}

    class _FakeStrategy:
        async def rerank(self, query, search_results, top_n=None):
            captured["query"] = query
            captured["docs"] = [d.content for d in search_results]
            captured["top_n"] = top_n
            return RerankResponse(
                results=[
                    RerankResult(
                        id="doc-1", original_rank=2, original_score=0.0,
                        original_raw_score=0.0, content="b", rerank_score=0.9,
                        rerank_rank=1, score_delta=0.9, rank_delta=0,
                    ),
                    RerankResult(
                        id="doc-0", original_rank=1, original_score=0.0,
                        original_raw_score=0.0, content="a", rerank_score=0.4,
                        rerank_rank=2, score_delta=0.4, rank_delta=-1,
                    ),
                ],
                total=2, query=query, model_used="rerank-2",
                execution_time=1.0, provider="zhipu",
                recall_count=2, rerank_count=2,
            )

    monkeypatch.setattr(
        rerank_factory_mod.RerankStrategyFactory, "create", lambda *a, **k: _FakeStrategy()
    )

    request = RerankRequest(
        config_ref=ConfigRef(kind="rerank", config_id=3),
        query="q",
        documents=["a", "b"],
        top_n=5,
    )
    result = await _gateway().rerank(request)
    assert result.scores == [0.4, 0.9]  # 按原文档顺序回填
    assert captured["docs"] == ["a", "b"]
    assert captured["top_n"] == 5


# -------------------------------------------------------------- capabilities
async def test_capabilities_healthy():
    caps = await _gateway().capabilities()
    assert caps.healthy is True
    assert caps.version == "local"

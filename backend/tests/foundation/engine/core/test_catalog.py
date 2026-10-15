"""模型目录读取（core.catalog）测试：DB 优先 / JSON 降级 / TTL 缓存。"""

from contextlib import asynccontextmanager
from types import SimpleNamespace

from foundation.engine.core.catalog import EngineCatalogReader


class _FakeResult:
    def __init__(self, rows: list[SimpleNamespace]) -> None:
        self._rows = rows

    def mappings(self) -> "_FakeResult":
        return self

    def all(self) -> list[SimpleNamespace]:
        return list(self._rows)

    def first(self) -> SimpleNamespace | None:
        return self._rows[0] if self._rows else None


class _FakeSession:
    def __init__(self, rows: list[SimpleNamespace], counter: dict[str, int]) -> None:
        self._rows = rows
        self._counter = counter

    async def execute(self, stmt, params: dict | None = None) -> _FakeResult:
        self._counter["queries"] += 1
        return _FakeResult(self._rows)


def _factory_with(rows: list[SimpleNamespace], counter: dict[str, int]):
    @asynccontextmanager
    async def factory():
        yield _FakeSession(rows, counter)

    return factory


def _catalog_row(key: str, provider: str = "deepseek", mode: str = "chat") -> SimpleNamespace:
    return SimpleNamespace(
        model_key=key,
        provider=provider,
        display_name=key.split("/", 1)[1],
        mode=mode,
        context_window=8192,
        max_output_tokens=1024,
        output_vector_size=None,
        input_modalities=["text"],
        supports_vision=False,
        supports_audio_input=False,
        supports_reasoning=False,
        source="builtin_catalog",
        status="active",
    )


async def test_db_rows_take_priority():
    counter = {"queries": 0}
    reader = EngineCatalogReader(
        session_factory=_factory_with([_catalog_row("deepseek/deepseek-chat")], counter)
    )
    entry = await reader.get_model("deepseek/deepseek-chat")
    assert entry is not None
    assert entry["mode"] == "chat"
    assert reader.source == "db"
    assert counter["queries"] == 1


async def test_ttl_cache_skips_second_query():
    counter = {"queries": 0}
    reader = EngineCatalogReader(
        session_factory=_factory_with([_catalog_row("zhipu/glm-4")], counter), ttl_seconds=600
    )
    await reader.snapshot()
    await reader.snapshot()
    assert counter["queries"] == 1
    reader.invalidate()
    await reader.snapshot()
    assert counter["queries"] == 2


async def test_empty_table_falls_back_to_builtin_json():
    counter = {"queries": 0}
    reader = EngineCatalogReader(session_factory=_factory_with([], counter))
    snapshot = await reader.snapshot()
    assert reader.source == "builtin_json"
    assert snapshot, "内置 JSON 目录不应为空"
    assert any(key.startswith("deepseek/") for key in snapshot)


async def test_db_error_falls_back_to_builtin_json():
    @asynccontextmanager
    async def broken_factory():
        raise RuntimeError("db down")
        yield  # pragma: no cover

    reader = EngineCatalogReader(session_factory=broken_factory)
    snapshot = await reader.snapshot()
    assert reader.source == "builtin_json"
    assert snapshot


async def test_list_models_filters_by_provider():
    rows = [
        _catalog_row("deepseek/deepseek-chat"),
        _catalog_row("zhipu/glm-4", provider="zhipu"),
    ]
    reader = EngineCatalogReader(session_factory=_factory_with(rows, {"queries": 0}))
    keys = [entry["model_key"] for entry in await reader.list_models("zhipu")]
    assert keys == ["zhipu/glm-4"]

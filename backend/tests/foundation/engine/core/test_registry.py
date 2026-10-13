"""能力注册表（core.registry）测试：能力分发 / 注册 / 能力矩阵描述。"""

import pytest

from foundation.engine.core.registry import (
    Capability,
    CapabilityRegistry,
    UnknownCapabilityError,
    get_capability_registry,
)


def test_default_capabilities_registered():
    registry = CapabilityRegistry()
    assert registry.registered_capabilities() == [
        Capability.CHAT,
        Capability.EMBEDDING,
        Capability.RERANK,
    ]
    assert registry.is_registered("chat")
    assert registry.is_registered(Capability.RERANK)
    assert not registry.is_registered("asr")


def test_create_dispatches_to_registered_factory():
    registry = CapabilityRegistry()
    sentinel = object()
    registry.register("chat", lambda *args, **kwargs: sentinel)
    assert registry.create(Capability.CHAT, "config") is sentinel


def test_create_unknown_capability_raises():
    registry = CapabilityRegistry()
    with pytest.raises(UnknownCapabilityError):
        registry.create("asr", object())


def test_register_overrides_existing_factory():
    registry = CapabilityRegistry()
    first, second = object(), object()
    registry.register("rerank", lambda: first)
    registry.register("rerank", lambda: second)
    assert registry.create("rerank") is second


def test_describe_returns_capability_matrix():
    data = CapabilityRegistry.describe()
    assert set(data["capabilities"].keys()) == {"llm", "embed", "rerank"}
    assert data["capabilities"]["llm"]["endpoint"] == "/chat/completions"
    assert data["capabilities"]["embed"]["endpoint"] == "/embeddings"
    assert data["providers"]["zhipu"] == "ZHIPUAI_API_KEY"


def test_singleton_returns_same_instance():
    assert get_capability_registry() is get_capability_registry()

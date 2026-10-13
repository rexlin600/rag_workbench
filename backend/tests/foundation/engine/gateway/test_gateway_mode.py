"""网关形态选择（gateway）测试：GATEWAY__MODE 分发与 grpc 桩语义。"""

import pytest

from foundation.contracts.gateway import ChatRequest, ConfigRef
from foundation.engine.gateway import GATEWAY_MODE_ENV, get_model_gateway
from foundation.engine.gateway.grpc_client import GrpcModelGateway
from foundation.engine.gateway.local import LocalModelGateway
from foundation.engine.provider.errors import ProviderNotSupportedError


def test_default_mode_is_local(monkeypatch):
    monkeypatch.delenv(GATEWAY_MODE_ENV, raising=False)
    assert isinstance(get_model_gateway(), LocalModelGateway)


def test_grpc_mode_returns_stub(monkeypatch):
    monkeypatch.setenv(GATEWAY_MODE_ENV, "grpc")
    assert isinstance(get_model_gateway(), GrpcModelGateway)


@pytest.mark.asyncio
async def test_grpc_stub_raises_not_supported(monkeypatch):
    monkeypatch.setenv(GATEWAY_MODE_ENV, "grpc")
    gateway = get_model_gateway()
    request = ChatRequest(
        config_ref=ConfigRef(kind="llm", config_id=1),
        messages=[{"role": "user", "content": "hi"}],
    )
    with pytest.raises(ProviderNotSupportedError):
        await gateway.chat(request)
    with pytest.raises(ProviderNotSupportedError):
        await gateway.embed(
            type("R", (), {"config_ref": request.config_ref, "texts": ["x"], "purpose": "query"})()
        )
    with pytest.raises(ProviderNotSupportedError):
        gateway.stream_chat(request)

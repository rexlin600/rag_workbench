import os
from unittest.mock import MagicMock, patch

import pytest


def _make_config(**kwargs):
    cfg = MagicMock()
    cfg.id = kwargs.get("id", 1)
    cfg.model_name = kwargs.get("model_name", "gpt-4o")
    cfg.provider = kwargs.get("provider", "openai")
    cfg.base_url = kwargs.get("base_url", None)
    cfg.api_key_env = kwargs.get("api_key_env", "")
    cfg.api_key_cipher = kwargs.get("api_key_cipher", None)
    cfg.credential_id = kwargs.get("credential_id", None)
    cfg.default_parameters = kwargs.get("default_parameters", {})
    cfg.provider_extra = kwargs.get("provider_extra", {})
    cfg.extra_headers = kwargs.get("extra_headers", None)
    # 屏蔽 MagicMock 自动生成的 .get()：_get 的映射式兜底会拿到自动 mock 值，
    # 连带把凭据查找打到真实开发库（有无 backend/.env 结果不同）
    cfg.get = None
    return cfg


class TestLLMFactory:
    def setup_method(self):
        from foundation.engine.provider.adapters.llm import factory as f
        f.clear_cache()

    def test_route_params_temperature(self):
        from foundation.engine.provider.adapters.llm.factory import _route_params
        cfg = _make_config(default_parameters={"temperature": 0.7})
        init_kw, model_kw = _route_params(cfg)
        assert init_kw["temperature"] == 0.7

    def test_route_params_max_tokens(self):
        from foundation.engine.provider.adapters.llm.factory import _route_params
        cfg = _make_config(default_parameters={"max_tokens": 2048})
        init_kw, model_kw = _route_params(cfg)
        assert init_kw["max_tokens"] == 2048

    def test_route_params_o_series_skips_temperature(self):
        from foundation.engine.provider.adapters.llm.factory import _route_params
        cfg = _make_config(model_name="o1-mini", default_parameters={"temperature": 0.5})
        init_kw, model_kw = _route_params(cfg)
        assert "temperature" not in init_kw

    def test_route_params_o_series_max_tokens_becomes_max_completion(self):
        from foundation.engine.provider.adapters.llm.factory import _route_params
        cfg = _make_config(model_name="o3", default_parameters={"max_tokens": 1000})
        init_kw, model_kw = _route_params(cfg)
        assert "max_completion_tokens" in init_kw
        assert "max_tokens" not in init_kw

    def test_normalize_base_url_strips_chat_completions(self):
        from foundation.engine.provider.adapters.llm.factory import _normalize_base_url
        url = "https://api.example.com/v1/chat/completions"
        result = _normalize_base_url(url)
        assert result == "https://api.example.com/v1"

    def test_normalize_base_url_none_returns_none(self):
        from foundation.engine.provider.adapters.llm.factory import _normalize_base_url
        assert _normalize_base_url(None) is None

    def test_resolve_api_key_from_credential(self):
        # 严格口径：唯一合法密钥源是凭据库（按配置厂商匹配 ai_credentials）
        from foundation.engine.provider.adapters.llm.factory import _resolve_api_key
        cfg = _make_config(provider="openai")
        with patch(
            "foundation.engine.provider.credentials.resolve_runtime_api_key",
            return_value="sk-from-credential",
        ):
            key = _resolve_api_key(cfg)
        assert key == "sk-from-credential"

    def test_resolve_api_key_cipher_only_raises(self):
        # 严格口径：配置行密文（历史 .env 导入）不再是密钥来源
        from foundation.engine.provider.adapters.llm.factory import _resolve_api_key
        from foundation.infra.secrets import encrypt_secret
        cfg = _make_config(provider="openai", api_key_cipher=encrypt_secret("sk-legacy"))
        with pytest.raises(ValueError, match="凭据库"):
            _resolve_api_key(cfg)

    def test_resolve_api_key_missing_raises(self):
        from foundation.engine.provider.adapters.llm.factory import _resolve_api_key
        cfg = _make_config(provider="openai")
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError):
                _resolve_api_key(cfg)

    def test_resolve_api_key_unknown_provider_raises(self):  # 无凭据时提示按厂商创建
        from foundation.engine.provider.adapters.llm.factory import _resolve_api_key
        cfg = _make_config(provider="unknown_provider_xyz", api_key_env="")
        with pytest.raises(ValueError, match="请到凭据库为本配置的厂商创建凭据"):
            _resolve_api_key(cfg)

    def test_clear_cache_removes_entries(self):
        from foundation.engine.provider.adapters.llm import factory as f
        f._cache["dummy"] = MagicMock()
        f.clear_cache()
        assert len(f._cache) == 0

    def test_is_o_series_pattern(self):
        from foundation.engine.provider.adapters.llm.factory import _is_o_series
        assert _is_o_series("o1") is True
        assert _is_o_series("o3-mini") is True
        assert _is_o_series("gpt-4o") is False
        assert _is_o_series("") is False

    def test_split_runtime_overrides_flat(self):
        from foundation.engine.provider.adapters.llm.factory import split_runtime_overrides
        params = {"temperature": 0.5, "max_tokens": 100}
        defaults, extra, hdrs = split_runtime_overrides(params)
        assert defaults["temperature"] == 0.5
        assert defaults["max_tokens"] == 100
        assert extra == {}

    def test_split_runtime_overrides_nested(self):
        from foundation.engine.provider.adapters.llm.factory import split_runtime_overrides
        params = {"default_parameters": {"temperature": 0.3}, "provider_extra": {"key": "val"}}
        defaults, extra, hdrs = split_runtime_overrides(params)
        assert defaults["temperature"] == 0.3
        assert extra["key"] == "val"

    def test_llm_factory_create_returns_chat_model(self):
        from foundation.engine.provider.adapters.llm.factory import LLMFactory
        cfg = _make_config(provider="openai", model_name="gpt-4o", credential_id=5)

        mock_chat = MagicMock()
        with patch(
            "foundation.engine.provider.credentials.resolve_runtime_api_key",
            return_value="sk-from-credential",
        ), patch("foundation.engine.provider.transport.openai_sdk.ChatOpenAIExtended", mock_chat):
            result = LLMFactory.create(cfg)

        assert result is mock_chat.return_value
        kwargs = mock_chat.call_args.kwargs
        assert kwargs["request_timeout"] == 90.0
        assert kwargs["timeout"] == 90.0
        assert kwargs["max_retries"] == 1

    def test_ragas_config_does_not_force_alibaba_incremental_output(self):
        from foundation.engine.provider.adapters.llm.factory import _get_or_build_chat_model

        cfg = _make_config(provider="Alibaba", model_name="qwen-test", credential_id=5)
        cfg.disable_incremental_output = True
        mock_chat = MagicMock()
        with patch(
            "foundation.engine.provider.credentials.resolve_runtime_api_key",
            return_value="sk-from-credential",
        ), patch(
            "foundation.engine.provider.transport.openai_sdk.ChatOpenAIExtended", mock_chat
        ):
            _get_or_build_chat_model(cfg, fresh=True)

        assert mock_chat.call_args.kwargs["extra_body"] is None

    def test_llm_factory_honors_explicit_client_budget_overrides(self):
        from foundation.engine.provider.adapters.llm.factory import _get_or_build_chat_model

        cfg = _make_config(provider="openai", model_name="gpt-4o", credential_id=5)
        cfg.request_timeout_override = 30
        cfg.max_retries_override = 0
        mock_chat = MagicMock()
        with patch(
            "foundation.engine.provider.credentials.resolve_runtime_api_key",
            return_value="sk-from-credential",
        ), patch(
            "foundation.engine.provider.transport.openai_sdk.ChatOpenAIExtended", mock_chat
        ):
            _get_or_build_chat_model(cfg, fresh=True)

        assert mock_chat.call_args.kwargs["request_timeout"] == 30.0
        assert mock_chat.call_args.kwargs["timeout"] == 30.0
        assert mock_chat.call_args.kwargs["max_retries"] == 0

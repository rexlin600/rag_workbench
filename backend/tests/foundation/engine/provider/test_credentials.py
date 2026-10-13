"""凭据优先链（engine.provider.credentials.resolve_runtime_api_key）测试。

覆盖：credential_id 命中（api_key / ak_sk）/ 配置行 api_key_cipher 解密 /
密文损坏降级 / api_key_env 显式 / provider 默认映射 / 全空返回 None；
查询用假 session 工厂，不打真实数据库。
"""

import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from foundation.engine.provider.credentials import resolve_runtime_api_key
from foundation.infra.secrets import encrypt_secret


class _FakeResult:
    def __init__(self, row: dict | None) -> None:
        self._row = row

    def mappings(self) -> "_FakeResult":
        return self

    def first(self) -> dict | None:
        return self._row


def _fake_session_factory(row: dict | None, calls: list | None = None):
    class _Session:
        def execute(self, stmt, params=None):
            if calls is not None:
                calls.append((str(stmt), params))
            return _FakeResult(row)

        def close(self) -> None:
            pass

    return lambda: _Session()


class TestCredentialChain:
    def test_credential_id_hit_api_key(self):
        row = {
            "credential_type": "api_key",
            "api_key_cipher": encrypt_secret("sk-from-credential"),
            "access_key_cipher": None,
            "secret_key_cipher": None,
        }
        cfg = SimpleNamespace(credential_id=7, provider="openai", api_key_env=None)
        key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(row))
        assert key == "sk-from-credential"

    def test_credential_id_ak_sk_combined(self):
        row = {
            "credential_type": "ak_sk",
            "api_key_cipher": None,
            "access_key_cipher": encrypt_secret("AKID"),
            "secret_key_cipher": encrypt_secret("SKSECRET"),
        }
        cfg = SimpleNamespace(credential_id=8)
        key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(row))
        assert key == "AKID:SKSECRET"

    def test_credential_id_archived_row_misses(self):
        row = None  # 模拟不存在 / 已归档 / 已删除
        cfg = SimpleNamespace(credential_id=9, provider="openai")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-env-fallback"}):
            key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(row))
        # 凭据未命中 → 降级 provider 默认环境变量
        assert key == "sk-env-fallback"

    def test_credential_lookup_db_error_degrades(self):
        def broken_factory():
            raise RuntimeError("db down")

        cfg = SimpleNamespace(credential_id=10, provider="openai")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-fallback"}):
            key = resolve_runtime_api_key(cfg, session_factory=broken_factory)
        assert key == "sk-fallback"

    def test_cipher_hit(self):
        cfg = SimpleNamespace(
            credential_id=None,
            api_key_cipher=encrypt_secret("sk-inline-cipher"),
            provider="zhipu",
        )
        key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        assert key == "sk-inline-cipher"

    def test_broken_cipher_degrades_to_env(self):
        cfg = SimpleNamespace(
            credential_id=None,
            api_key_cipher="v1:not:valid-cipher!!!",
            api_key_env="MY_EXPLICIT_KEY",
        )
        with patch.dict(os.environ, {"MY_EXPLICIT_KEY": "sk-explicit"}):
            key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        assert key == "sk-explicit"

    def test_explicit_env_var(self):
        cfg = SimpleNamespace(credential_id=None, api_key_cipher=None, api_key_env="MY_EXPLICIT_KEY", provider="openai")
        with patch.dict(os.environ, {"MY_EXPLICIT_KEY": "sk-explicit", "OPENAI_API_KEY": "sk-default"}):
            key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        # 显式 api_key_env 优先于 provider 默认映射
        assert key == "sk-explicit"

    def test_provider_default_env(self):
        cfg = SimpleNamespace(credential_id=None, api_key_env=None, provider="deepseek")
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-deepseek"}):
            key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        assert key == "sk-deepseek"

    def test_empty_returns_none(self):
        cfg = SimpleNamespace(credential_id=None, api_key_cipher=None, api_key_env=None, provider="unknown_provider_xyz")
        with patch.dict(os.environ, {}, clear=True):
            key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        assert key is None

    def test_dict_config_supported(self):
        cfg = {
            "credential_id": None,
            "api_key_cipher": encrypt_secret("sk-dict"),
            "api_key_env": None,
            "provider": "openai",
        }
        key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        assert key == "sk-dict"

    def test_credential_beats_cipher_and_env(self):
        row = {
            "credential_type": "api_key",
            "api_key_cipher": encrypt_secret("sk-credential-wins"),
            "access_key_cipher": None,
            "secret_key_cipher": None,
        }
        cfg = SimpleNamespace(
            credential_id=3,
            api_key_cipher=encrypt_secret("sk-cipher"),
            api_key_env="MY_EXPLICIT_KEY",
            provider="openai",
        )
        with patch.dict(os.environ, {"MY_EXPLICIT_KEY": "sk-env", "OPENAI_API_KEY": "sk-default"}):
            key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(row))
        assert key == "sk-credential-wins"


class TestLLMFactoryChain:
    """_resolve_api_key 经凭据链解析（签名与抛错口径保持兼容）。"""

    def _make_config(self, **kwargs):
        cfg = SimpleNamespace(
            id=1,
            model_name="glm-4",
            provider=kwargs.get("provider", "openai"),
            base_url=None,
            api_key_env=kwargs.get("api_key_env", ""),
            credential_id=kwargs.get("credential_id"),
            api_key_cipher=kwargs.get("api_key_cipher"),
        )
        return cfg

    def test_resolve_via_credential(self):
        from foundation.engine.provider.adapters.llm.factory import _resolve_api_key

        row = {
            "credential_type": "api_key",
            "api_key_cipher": encrypt_secret("sk-cred-llm"),
            "access_key_cipher": None,
            "secret_key_cipher": None,
        }
        cfg = self._make_config(credential_id=5)
        # session_factory 无法经签名注入（保持兼容）：monkeypatch get_sync_db
        from foundation.infra import database as db_mod

        class _Session:
            def execute(self, stmt, params=None):
                return _FakeResult(row)

            def close(self):
                pass

        with patch.object(db_mod, "get_sync_db", return_value=_Session()):
            key = _resolve_api_key(cfg)
        assert key == "sk-cred-llm"

    def test_resolve_via_cipher(self):
        from foundation.engine.provider.adapters.llm.factory import _resolve_api_key

        cfg = self._make_config(api_key_cipher=encrypt_secret("sk-cipher-llm"))
        assert _resolve_api_key(cfg) == "sk-cipher-llm"

    def test_resolve_env_still_works(self):
        from foundation.engine.provider.adapters.llm.factory import _resolve_api_key

        cfg = self._make_config(api_key_env="MY_LLM_KEY")
        with patch.dict(os.environ, {"MY_LLM_KEY": "sk-env-llm"}):
            assert _resolve_api_key(cfg) == "sk-env-llm"

    def test_resolve_missing_raises_original_message(self):
        from foundation.engine.provider.adapters.llm.factory import _resolve_api_key

        cfg = self._make_config(provider="openai", api_key_env="")
        with patch.dict(os.environ, {}, clear=True), pytest.raises(ValueError, match="未设置或为空"):
            _resolve_api_key(cfg)

    def test_resolve_unknown_provider_raises(self):
        from foundation.engine.provider.adapters.llm.factory import _resolve_api_key

        cfg = self._make_config(provider="unknown_provider_xyz", api_key_env="")
        with patch.dict(os.environ, {}, clear=True), pytest.raises(ValueError, match="无法确定"):
            _resolve_api_key(cfg)


class TestRerankChain:
    def test_zhipuai_rerank_uses_cipher(self):
        from foundation.engine.provider.adapters.rerank.strategies.zhipuai_rerank import (
            ZhipuRerankStrategy,
        )

        with patch.dict(os.environ, {"ZHIPUAI_API_KEY": ""}, clear=False):
            os.environ.pop("ZHIPUAI_API_KEY", None)
            strategy = ZhipuRerankStrategy(
                "ZhipuAI", "rerank-2", {"api_key_cipher": encrypt_secret("sk-cipher-rerank")}
            )
            assert strategy.api_key == "sk-cipher-rerank"

    def test_zhipuai_rerank_env_fallback(self):
        from foundation.engine.provider.adapters.rerank.strategies.zhipuai_rerank import (
            ZhipuRerankStrategy,
        )

        with patch.dict(os.environ, {"ZHIPUAI_API_KEY": "test-zhipu-key"}):
            strategy = ZhipuRerankStrategy("ZhipuAI", "rerank-2", {})
            assert strategy.api_key == "test-zhipu-key"


class TestWebSearchFactoryChain:
    def _cfg(self, **kwargs):
        kwargs.setdefault("api_key", "")
        return SimpleNamespace(**kwargs)

    def test_factory_resolves_cipher(self):
        from foundation.engine.provider.websearch.factory import (
            WebSearchStrategyFactory,
        )

        WebSearchStrategyFactory.clear_cache()
        cfg = self._cfg(provider="Tavily", api_key_cipher=encrypt_secret("tvly-cipher"))
        instance = WebSearchStrategyFactory.create("Tavily", cfg)
        assert instance.config.api_key == "tvly-cipher"
        # 原配置对象不被修改
        assert getattr(cfg, "api_key", "") == ""

    def test_factory_keeps_existing_api_key(self):
        from foundation.engine.provider.websearch.factory import (
            WebSearchStrategyFactory,
        )

        WebSearchStrategyFactory.clear_cache()
        cfg = self._cfg(provider="Tavily", api_key="tvly-plain", api_key_cipher=encrypt_secret("x"))
        instance = WebSearchStrategyFactory.create("Tavily", cfg)
        assert instance.config.api_key == "tvly-plain"

    def test_factory_no_binding_passthrough(self):
        from foundation.engine.provider.websearch.factory import (
            WebSearchStrategyFactory,
        )

        WebSearchStrategyFactory.clear_cache()
        cfg = SimpleNamespace(api_key="")
        instance = WebSearchStrategyFactory.create("Tavily", cfg)
        assert instance.config is cfg

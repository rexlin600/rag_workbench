"""LLM 连通性探针（llm_connection_probe）测试。

核心口径（R4 收紧）：探针取钥与运行时同源——**凭据库（ai_credentials）
是唯一合法密钥源，且只认配置行的 ``credential_id`` 显式绑定**。配置行
api_key_cipher（历史 .env 导入密文，列已退役）与环境变量（.env /
api_key_env / provider 默认映射）都不是密钥来源：即使环境变量里残留
有效 key，配置未绑定凭据时也必须测试失败。
"""

import os
from types import SimpleNamespace
from unittest.mock import patch

from foundation.domains.ai_config.services import llm_connection_probe
from foundation.infra.secrets import encrypt_secret

_CRED_ROW = {
    "credential_type": "api_key",
    "api_key_cipher": encrypt_secret("sk-from-credential"),
    "access_key_cipher": None,
    "secret_key_cipher": None,
}


class _FakeSession:
    def execute(self, stmt, params=None):
        assert params == {"cid": 5}
        return SimpleNamespace(
            mappings=lambda: SimpleNamespace(first=lambda: _CRED_ROW)
        )

    def close(self):
        pass


def _resp(status: int):
    return SimpleNamespace(status_code=status)


def _patch_sync_db():
    from foundation.infra import database as db_mod

    return patch.object(db_mod, "get_sync_db", return_value=_FakeSession())


class TestResolveLLMApiKey:
    def test_bound_credential_hit(self):
        cfg = SimpleNamespace(provider="openai", credential_id=5)
        with _patch_sync_db():
            key, source = llm_connection_probe.resolve_llm_api_key(cfg)
        assert key == "sk-from-credential"
        assert source == "credential_id=5 显式绑定"

    def test_unbound_is_miss(self):
        # R4 收紧：未绑定（credential_id=None）即未命中，无厂商兜底
        cfg = SimpleNamespace(provider="openai", credential_id=None)
        key, source = llm_connection_probe.resolve_llm_api_key(cfg)
        assert key is None
        assert "绑定凭据" in source and "唯一合法密钥源" in source

    def test_env_linger_is_not_a_source(self):
        # BUG 回归守卫：环境变量残留 key 时，未绑定必须解析失败
        cfg = SimpleNamespace(provider="openai", credential_id=None)
        with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "sk-lingers"}):
            key, source = llm_connection_probe.resolve_llm_api_key(cfg)
        assert key is None
        assert source == (
            "配置未绑定凭据（credential_id 为空或凭据不可用）："
            "请在配置中绑定凭据库凭据（凭据库是唯一合法密钥源）"
        )


class TestProbeConnection:
    def _cfg(self, **kwargs):
        return SimpleNamespace(
            base_url=kwargs.get("base_url", "https://api.example.com/v1"),
            provider=kwargs.get("provider", "openai"),
            credential_id=kwargs.get("credential_id"),
        )

    def test_missing_base_url(self):
        ok, msg = llm_connection_probe.test_llm_config_connection(self._cfg(base_url=""))
        assert ok is False
        assert "base_url" in msg

    def test_success_via_bound_credential_reports_source(self):
        cfg = self._cfg(credential_id=5)
        with _patch_sync_db():
            with patch.object(
                llm_connection_probe.requests, "get", return_value=_resp(200)
            ) as get:
                ok, msg = llm_connection_probe.test_llm_config_connection(cfg)
        assert ok is True
        assert "凭据来源：credential_id=5 显式绑定" in msg
        assert get.call_args.kwargs["headers"] == {"Authorization": "Bearer sk-from-credential"}

    def test_fail_when_unbound(self):
        # 未绑定（历史行密文/环境变量都不是源）→ 必须失败并指向「绑定凭据」
        cfg = self._cfg(credential_id=None)
        ok, msg = llm_connection_probe.test_llm_config_connection(cfg)
        assert ok is False
        assert "绑定凭据" in msg

    def test_fail_without_credentials_even_if_env_set(self):
        cfg = self._cfg(credential_id=None)
        with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "sk-lingers"}):
            ok, msg = llm_connection_probe.test_llm_config_connection(cfg)
        assert ok is False
        assert "配置未绑定凭据" in msg

    def test_auth_failure_reports_source(self):
        cfg = self._cfg(credential_id=5)
        with _patch_sync_db():
            with patch.object(
                llm_connection_probe.requests, "get", return_value=_resp(401)
            ):
                ok, msg = llm_connection_probe.test_llm_config_connection(cfg)
        assert ok is False
        assert "认证失败" in msg and "credential_id=5 显式绑定" in msg


class TestExplicitCredentialProbe:
    """credential_id 显式指定：以该凭据为唯一密钥源（测试指定凭据场景）。"""

    def _cfg(self):
        return SimpleNamespace(
            base_url="https://api.example.com/v1",
            provider="openai",
            credential_id=11,
        )

    def test_explicit_credential_used_as_key_source(self):
        cfg = self._cfg()
        with patch(
            "foundation.engine.provider.credentials.resolve_runtime_api_key_with_source",
            return_value=("sk-explicit", "credential_id=77 显式绑定"),
        ) as resolve:
            with patch.object(
                llm_connection_probe.requests, "get", return_value=_resp(200)
            ) as get:
                ok, msg = llm_connection_probe.test_llm_config_connection(
                    cfg, credential_id=77
                )
        assert ok is True
        resolve.assert_called_once_with({"credential_id": 77})
        assert get.call_args.kwargs["headers"] == {"Authorization": "Bearer sk-explicit"}
        assert "credential_id=77 显式绑定" in msg

    def test_explicit_credential_unresolvable_fails_cleanly(self):
        cfg = self._cfg()
        with patch(
            "foundation.engine.provider.credentials.resolve_runtime_api_key_with_source",
            return_value=(None, "凭据库中未找到该凭据"),
        ):
            ok, msg = llm_connection_probe.test_llm_config_connection(
                cfg, credential_id=77
            )
        assert ok is False
        assert "credential_id=77" in msg and "指定凭据" in msg

    def test_default_path_uses_config_credential_id(self):
        # 不传 credential_id → 走配置自身绑定（credential_id=11）
        cfg = self._cfg()
        with patch(
            "foundation.engine.provider.credentials.resolve_runtime_api_key_with_source",
            return_value=("sk-config-bound", "credential_id=11 显式绑定"),
        ) as resolve:
            with patch.object(
                llm_connection_probe.requests, "get", return_value=_resp(200)
            ):
                ok, msg = llm_connection_probe.test_llm_config_connection(cfg)
        assert ok is True
        resolve.assert_called_once_with(cfg)
        assert "credential_id=11 显式绑定" in msg

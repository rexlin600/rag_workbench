"""凭据库唯一合法密钥源（engine.provider.credentials）测试。

R4 收紧口径：运行时取钥**只认 ``credential_id`` 显式绑定**——
- 绑定命中（api_key / ak_sk）/ 绑定行不存在、已归档、解密失败 → None；
- 未绑定（credential_id 为空）→ 直接 None（厂商匹配兜底已移除，存量行由
  启动迁移回填 credential_id）；
- 配置行 api_key_cipher 与环境变量（含 api_key_env / <PROVIDER>_API_KEY）
  均不是密钥来源；
- 查库失败静默降级。查询用假 session 工厂，不打真实数据库。

``provider_lookup_candidates`` 仅服务于绑定兼容性校验（credential_binding）。
"""

import os
from types import SimpleNamespace
from unittest.mock import patch

from foundation.engine.provider.credentials import (
    provider_lookup_candidates,
    resolve_runtime_api_key,
    resolve_runtime_api_key_with_source,
    resolve_runtime_credential,
)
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


def _api_key_row(plaintext: str) -> dict:
    return {
        "credential_type": "api_key",
        "api_key_cipher": encrypt_secret(plaintext),
        "access_key_cipher": None,
        "secret_key_cipher": None,
    }


class TestProviderLookup:
    """别名组仅用于绑定兼容性校验（配置 provider ≡ 凭据 provider）。"""

    def test_candidates_exact_first(self):
        assert provider_lookup_candidates("openai") == ["openai"]

    def test_candidates_aliyun_group(self):
        """阿里云百炼目录值 aliyun 与历史行值 Alibaba 同组互认。"""
        cands = provider_lookup_candidates("aliyun")
        assert {"alibaba", "dashscope", "qwen"} <= set(cands)
        assert "aliyun" in provider_lookup_candidates("Alibaba")

    def test_candidates_alias_group(self):
        cands = provider_lookup_candidates("zhipuai")
        assert cands[0] == "zhipuai"
        assert "zhipu" in cands

    def test_candidates_pgvector_group(self):
        """向量库配置行工厂风格值 PostgreSQL 与注册表 slug pgvector 互认。"""
        assert "pgvector" in provider_lookup_candidates("PostgreSQL")

    def test_candidates_empty(self):
        assert provider_lookup_candidates(None) == []
        assert provider_lookup_candidates("  ") == []


class TestCredentialChain:
    def test_bound_credential_hit_api_key(self):
        cfg = SimpleNamespace(provider="openai", credential_id=5)
        key = resolve_runtime_api_key(
            cfg, session_factory=_fake_session_factory(_api_key_row("sk-from-credential"))
        )
        assert key == "sk-from-credential"

    def test_bound_credential_ak_sk_combined(self):
        row = {
            "credential_type": "ak_sk",
            "api_key_cipher": None,
            "access_key_cipher": encrypt_secret("AKID"),
            "secret_key_cipher": encrypt_secret("SKSECRET"),
        }
        cfg = SimpleNamespace(provider="volcengine", credential_id=9)
        key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(row))
        assert key == "AKID:SKSECRET"

    def test_unbound_returns_none_even_if_credential_exists(self):
        """R4 收紧回归守卫：未绑定（credential_id=None）不再按厂商兜底取钥。"""
        cfg = SimpleNamespace(provider="openai", credential_id=None)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-env-fallback"}):
            key = resolve_runtime_api_key(
                cfg, session_factory=_fake_session_factory(_api_key_row("sk-orphan"))
            )
        assert key is None

    def test_bound_row_missing_returns_none(self):
        cfg = SimpleNamespace(provider="openai", credential_id=404)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-env-fallback"}):
            key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        assert key is None

    def test_credential_lookup_db_error_degrades(self):
        def broken_factory():
            raise RuntimeError("db down")

        cfg = SimpleNamespace(provider="openai", credential_id=1)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-fallback"}):
            key = resolve_runtime_api_key(cfg, session_factory=broken_factory)
        assert key is None

    def test_cipher_on_config_ignored(self):
        # 严格口径：配置行自带 api_key_cipher 从来不是密钥来源（死列已删）
        cfg = SimpleNamespace(
            credential_id=None,
            api_key_cipher=encrypt_secret("sk-inline-cipher"),
            provider="zhipu",
        )
        key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        assert key is None

    def test_explicit_env_var_ignored(self):
        # env 分支已移除（凭据唯一依据）：显式 api_key_env 不再产生运行时密钥
        cfg = SimpleNamespace(credential_id=None, api_key_env="MY_EXPLICIT_KEY", provider="openai")
        with patch.dict(os.environ, {"MY_EXPLICIT_KEY": "sk-explicit"}):
            key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        assert key is None

    def test_provider_default_env_ignored(self):
        # provider 默认环境变量映射分支已移除
        cfg = SimpleNamespace(credential_id=None, provider="deepseek")
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-deepseek"}):
            key = resolve_runtime_api_key(cfg, session_factory=_fake_session_factory(None))
        assert key is None

    def test_dict_config_supported(self):
        cfg = {"credential_id": 12, "provider": "openai"}
        key = resolve_runtime_api_key(
            cfg, session_factory=_fake_session_factory(_api_key_row("sk-dict"))
        )
        assert key == "sk-dict"

    def test_bound_credential_beats_env_and_cipher(self):
        # 绑定命中即出钥；环境变量/行密文不参与竞争
        cfg = SimpleNamespace(credential_id=3, provider="openai")
        with patch.dict(os.environ, {"MY_EXPLICIT_KEY": "sk-env", "OPENAI_API_KEY": "sk-default"}):
            key = resolve_runtime_api_key(
                cfg,
                session_factory=_fake_session_factory(_api_key_row("sk-credential-wins")),
            )
        assert key == "sk-credential-wins"


class TestCredentialChainWithSource:
    """带来源标注的解析（探针「测试连接」共用同一解析）。"""

    def test_source_credential_hit(self):
        cfg = SimpleNamespace(provider="openai", credential_id=5)
        key, source = resolve_runtime_api_key_with_source(
            cfg, session_factory=_fake_session_factory(_api_key_row("sk-from-credential"))
        )
        assert key == "sk-from-credential"
        assert source == "credential_id=5 显式绑定"

    def test_source_unbound_misses_with_guidance(self):
        # R4 收紧：未绑定即未命中，提示指向「绑定凭据」
        cfg = SimpleNamespace(provider="openai", credential_id=None)
        key, source = resolve_runtime_api_key_with_source(
            cfg, session_factory=_fake_session_factory(None)
        )
        assert key is None
        assert "绑定凭据" in source and "唯一合法密钥源" in source

    def test_source_miss_env_is_not_a_source(self):
        # BUG 回归守卫：环境变量里留着 key 也必须未命中（不得读 .env）
        cfg = SimpleNamespace(provider="openai", credential_id=None)
        with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "sk-env-lingers"}):
            key, source = resolve_runtime_api_key_with_source(
                cfg, session_factory=_fake_session_factory(None)
            )
        assert key is None
        assert "配置未绑定凭据" in source


class TestResolveRuntimeCredential:
    """结构化解密视图（云服务中间件 endpoint + key 一次取全，走 credential_id）。"""

    def test_full_view(self):
        row = {
            "credential_type": "api_key",
            "api_key_cipher": encrypt_secret("sk-dv"),
            "access_key_cipher": None,
            "secret_key_cipher": None,
            "username_cipher": None,
            "password_cipher": None,
            "endpoint": "vrs-xxx.dashvector.aliyuncs.com",
        }
        view = resolve_runtime_credential(
            {"credential_id": 7, "provider": "dashvector"},
            session_factory=_fake_session_factory(row),
        )
        assert view is not None
        assert view["api_key"] == "sk-dv"
        assert view["endpoint"] == "vrs-xxx.dashvector.aliyuncs.com"
        assert view["username"] is None and view["password"] is None

    def test_basic_view(self):
        row = {
            "credential_type": "basic",
            "api_key_cipher": None,
            "access_key_cipher": None,
            "secret_key_cipher": None,
            "username_cipher": encrypt_secret("neo4j"),
            "password_cipher": encrypt_secret("pwd-000"),
            "endpoint": "bolt://localhost:7687",
        }
        view = resolve_runtime_credential(
            {"credential_id": 8, "provider": "milvus-内网"},
            session_factory=_fake_session_factory(row),
        )
        assert view is not None
        assert view["username"] == "neo4j"
        assert view["password"] == "pwd-000"

    def test_unbound_returns_none(self):
        """R4 收紧：厂商字符串入参 / 未绑定对象不再兜底解析。"""
        assert (
            resolve_runtime_credential("dashvector", session_factory=_fake_session_factory(None))
            is None
        )
        assert (
            resolve_runtime_credential(
                {"provider": "dashvector"}, session_factory=_fake_session_factory(None)
            )
            is None
        )

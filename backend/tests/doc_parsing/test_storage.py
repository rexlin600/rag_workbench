"""doc_parsing.storage 单测：MinIO 连接主源为文件存储注册表（ai_file_storages）。

口径（2026-10 env 精简后）：
- 零个启用的 minio 实例 → StorageNotConfigured（提示去「文件存储」页注册）；
- 多个启用实例 → StorageNotConfigured（档 B storage_key 未携带实例归属）；
- connection_config 缺 bucket → StorageNotConfigured；
- credential_id 绑定的 AccessKey/SecretKey 运行时合并进连接配置；
- endpoint scheme 推导 secure（注册表 secure 字段优先）。
"""

from types import SimpleNamespace

import pytest

import doc_parsing.storage as storage
from doc_parsing.storage import StorageNotConfigured


def _row(name: str = "文档桶", **kw) -> SimpleNamespace:
    return SimpleNamespace(
        id=1,
        storage_type="minio",
        storage_name=name,
        connection_config={"endpoint": "http://127.0.0.1:19000", "bucket": "ragwb-documents"},
        credential_id=None,
        enabled=True,
        deleted_flag=False,
        **kw,
    )


def _patch_registry(monkeypatch, rows: list) -> None:
    """把 _resolve_minio_target 的 DB 查询替换为内存行集。"""

    class _FakeResult:
        def all(self):
            return rows

    class _FakeSession:
        def scalars(self, stmt):
            return _FakeResult()

        def close(self):
            pass

    import foundation.infra.database as db_mod

    monkeypatch.setattr(db_mod, "get_sync_db", lambda: _FakeSession())


# ── 注册表解析 ───────────────────────────────────────────────────────────────


def test_zero_instance_raises_actionable_error(monkeypatch):
    _patch_registry(monkeypatch, [])
    with pytest.raises(StorageNotConfigured, match="文件存储"):
        storage._resolve_minio_target()


def test_multiple_enabled_instances_rejected(monkeypatch):
    _patch_registry(monkeypatch, [_row("桶甲"), _row("桶乙")])
    with pytest.raises(StorageNotConfigured, match="不唯一"):
        storage._resolve_minio_target()


def test_missing_bucket_rejected(monkeypatch):
    row = _row()
    row.connection_config = {"endpoint": "http://127.0.0.1:19000"}
    _patch_registry(monkeypatch, [row])
    with pytest.raises(StorageNotConfigured, match="bucket"):
        storage._resolve_minio_target()


def test_credential_merge_into_config(monkeypatch):
    row = _row()
    row.credential_id = 7
    import foundation.engine.provider.credentials as cred_mod

    monkeypatch.setattr(
        cred_mod,
        "resolve_runtime_credential",
        lambda cfg, session_factory=None: {"access_key": "ak-1", "secret_key": "sk-1"},
    )
    _patch_registry(monkeypatch, [row])
    config = storage._resolve_minio_target()
    assert config["access_key"] == "ak-1"
    assert config["secret_key"] == "sk-1"
    assert config["bucket"] == "ragwb-documents"


# ── 客户端构造 ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("endpoint", "secure_field", "expect_host", "expect_secure"),
    [
        ("http://127.0.0.1:19000", None, "127.0.0.1:19000", False),
        ("https://s3.example.com", None, "s3.example.com", True),
        # 注册表显式声明 secure 优先于 scheme
        ("http://127.0.0.1:19000", True, "127.0.0.1:19000", True),
        ("s3.example.com", None, "s3.example.com", False),
    ],
)
def test_build_client_endpoint_normalization(
    monkeypatch, endpoint, secure_field, expect_host, expect_secure
):
    captured = {}

    class _FakeMinio:
        def __init__(self, host, access_key="", secret_key="", secure=False):
            captured.update(
                host=host, access_key=access_key, secret_key=secret_key, secure=secure
            )

    monkeypatch.setattr(storage, "_minio_cls", lambda: _FakeMinio)
    config = {"endpoint": endpoint, "access_key": "ak", "secret_key": "sk"}
    if secure_field is not None:
        config["secure"] = secure_field
    storage._build_client(config)
    assert captured["host"] == expect_host
    assert captured["secure"] is expect_secure
    assert captured["access_key"] == "ak"


# ── 读写链路（假 SDK）────────────────────────────────────────────────────────


class _FakeMinioClient:
    """bucket_exists=True 的假客户端：捕获 fget/fput 调用。"""

    def __init__(self):
        self.calls: list[tuple] = []

    def bucket_exists(self, bucket):
        return True

    def fget_object(self, bucket, key, path):
        self.calls.append(("get", bucket, key))
        from pathlib import Path

        Path(path).write_bytes(b"hello-doc")

    def fput_object(self, bucket, key, path):
        self.calls.append(("put", bucket, key, path))


@pytest.fixture()
def fake_client(monkeypatch):
    config = {
        "endpoint": "http://127.0.0.1:19000",
        "bucket": "ragwb-documents",
        "access_key": "ak",
        "secret_key": "sk",
    }
    monkeypatch.setattr(storage, "_resolve_minio_target", lambda: config)
    client = _FakeMinioClient()
    monkeypatch.setattr(storage, "_minio_cls", lambda: lambda *a, **kw: client)
    return client


def test_download_to_temp_roundtrip(fake_client, monkeypatch, tmp_path):
    monkeypatch.setattr(storage.tempfile, "gettempdir", lambda: str(tmp_path))
    target = storage.download_to_temp("kb1/doc.pdf")
    assert fake_client.calls == [("get", "ragwb-documents", "kb1/doc.pdf")]
    from pathlib import Path

    assert Path(target).read_bytes() == b"hello-doc"


def test_upload_file_roundtrip(fake_client, tmp_path):
    src = tmp_path / "artifact.txt"
    src.write_bytes(b"parsed")
    key = storage.upload_file(str(src))
    assert key == "artifact.txt"
    assert fake_client.calls == [("put", "ragwb-documents", "artifact.txt", str(src))]


def test_download_empty_key_rejected(fake_client):
    with pytest.raises(ValueError, match="storage_key"):
        storage.download_to_temp("")

"""StorageDriver SPI 测试：key 校验、local 驱动读写/安全、注册表行为。

MinIO 驱动的真连接行为由 data-extension 探针测试覆盖（boto3 真桶），
此处只测配置校验与注册表分发。
"""

from collections.abc import AsyncIterator

import pytest

from foundation.engine.provider.storage import (
    LocalStorageDriver,
    MinioStorageDriver,
    StorageKeyError,
    build_storage_driver,
    supported_storage_types,
    validate_object_key,
)


# ---- key 校验 ----

@pytest.mark.parametrize(
    "key",
    [
        "knowledge-bases/1/documents/2/source/abc",
        "a/b/c.jsonl",
        "knowledge-bases/12/documents/482/images/9af2e341",
    ],
)
def test_validate_object_key_accepts_relative(key):
    assert validate_object_key(key) == key


@pytest.mark.parametrize(
    "key",
    [
        "",
        "   ",
        "/abs/path",
        "\\abs\\path",
        "~/home",
        "C:/windows",
        "a/../../etc/passwd",
        "../escape",
        "a/..",
    ],
)
def test_validate_object_key_rejects_illegal(key):
    with pytest.raises(StorageKeyError):
        validate_object_key(key)


def test_validate_object_key_normalizes():
    assert validate_object_key("a//b/./c") == "a/b/c"
    assert validate_object_key("a\\b\\c") == "a/b/c"


# ---- local 驱动 ----

async def _stream_of(data: bytes, chunk: int = 7) -> AsyncIterator[bytes]:
    for i in range(0, len(data), chunk):
        yield data[i : i + chunk]


@pytest.fixture
def local_driver(tmp_path):
    return LocalStorageDriver(1, {"root_path": str(tmp_path / "storage")})


async def test_local_put_open_stat_roundtrip(local_driver):
    payload = b"hello knowledge storage" * 100
    key = "knowledge-bases/1/documents/2/source/abc123"
    stat = await local_driver.put_stream(key, _stream_of(payload), length=len(payload))
    assert stat.bytes == len(payload)
    assert await local_driver.exists(key) is True
    got = b"".join([chunk async for chunk in local_driver.open_stream(key)])
    assert got == payload
    stat2 = await local_driver.stat(key)
    assert stat2 is not None and stat2.bytes == len(payload)


async def test_local_length_mismatch_removes_partial(local_driver):
    key = "x/y/z"
    with pytest.raises(ValueError):
        await local_driver.put_stream(key, _stream_of(b"short"), length=1024)
    assert await local_driver.exists(key) is False


async def test_local_delete_is_idempotent(local_driver):
    key = "a/b"
    await local_driver.put_stream(key, _stream_of(b"data"))
    await local_driver.delete(key)
    await local_driver.delete(key)  # 二次删除不抛
    assert await local_driver.exists(key) is False


async def test_local_copy(local_driver):
    await local_driver.put_stream("src/a", _stream_of(b"12345"))
    stat = await local_driver.copy("src/a", "dst/b")
    assert stat.bytes == 5
    assert b"".join([c async for c in local_driver.open_stream("dst/b")]) == b"12345"


async def test_local_open_missing_raises(local_driver):
    with pytest.raises(FileNotFoundError):
        _ = [c async for c in local_driver.open_stream("missing/key")]


async def test_local_rejects_traversal_escape(local_driver):
    with pytest.raises(StorageKeyError):
        await local_driver.stat("ok/../../../../etc/passwd")


async def test_local_symlink_escape_rejected(local_driver, tmp_path):
    """根内目录换成指向根外的符号链接后，resolve 必须拒绝写入。"""
    outside = tmp_path / "outside"
    outside.mkdir()
    inside_root = tmp_path / "storage"
    (inside_root / "knowledge-bases").mkdir(parents=True, exist_ok=True)
    link = inside_root / "knowledge-bases" / "evil"
    link.symlink_to(outside, target_is_directory=True)
    driver = LocalStorageDriver(1, {"root_path": str(inside_root)})
    with pytest.raises(StorageKeyError):
        await driver.put_stream("knowledge-bases/evil/pwned", _stream_of(b"x"))


def test_local_validate_config_ok(local_driver):
    assert local_driver.validate_config() == []


def test_local_validate_config_unwritable_root(tmp_path):
    driver = LocalStorageDriver(1, {"root_path": str(tmp_path / "blocked")})
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    blocked.chmod(0o500)  # 去掉写权限（单用户运行测试进程即属主）
    try:
        errors = driver.validate_config()
        assert errors, "只读根目录应报错"
    finally:
        blocked.chmod(0o700)


def test_local_default_root_uses_data_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "foundation.engine.provider.storage.local_driver.default_local_root",
        lambda: tmp_path / "storage",
    )
    driver = LocalStorageDriver(1, {"root_path": ""})
    assert driver.root == (tmp_path / "storage").resolve()


async def test_local_health_check(local_driver):
    result = await local_driver.health_check()
    assert result["ok"] is True


# ---- MinIO 驱动（无真连接）----

def test_minio_validate_config_requires_bucket():
    driver = MinioStorageDriver(2, {"endpoint": "http://127.0.0.1:19000"})
    errors = driver.validate_config()
    assert any("bucket" in e for e in errors)


def test_minio_validate_config_pairs_credentials():
    driver = MinioStorageDriver(2, {"endpoint": "http://x", "bucket": "b", "access_key": "ak"})
    errors = driver.validate_config()
    assert any("成对" in e for e in errors)


def test_minio_validate_config_ok():
    driver = MinioStorageDriver(
        2, {"endpoint": "http://127.0.0.1:19000", "bucket": "docs", "access_key": "a", "secret_key": "s"}
    )
    assert driver.validate_config() == []


def test_minio_presign_capability_declared():
    assert MinioStorageDriver.capabilities["presign"] is True


# ---- 注册表 ----

def test_supported_types_cover_local_and_minio():
    assert set(supported_storage_types()) >= {"local", "minio"}


def test_build_storage_driver_dispatch():
    driver = build_storage_driver("local", 7, {"root_path": "/tmp/x"})
    assert isinstance(driver, LocalStorageDriver)
    assert driver.storage_instance_id == 7


def test_build_storage_driver_unknown_type_raises():
    with pytest.raises(ValueError, match="未接入运行时驱动"):
        build_storage_driver("oss", 7, {})

import importlib
import os
import sys


def _reload_runtime_paths():
    sys.modules.pop("src.core.runtime_paths", None)
    return importlib.import_module("src.core.runtime_paths")


def test_runtime_paths_use_explicit_env_vars(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    cache_dir = tmp_path / "cache"
    log_dir = tmp_path / "log"

    monkeypatch.setenv("RAGWB_DATA_DIR", str(data_dir))
    monkeypatch.setenv("RAGWB_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("RAGWB_LOG_DIR", str(log_dir))

    runtime_paths = _reload_runtime_paths()

    assert runtime_paths.RUNTIME_DATA_ROOT == data_dir.resolve()
    assert runtime_paths.RUNTIME_CACHE_ROOT == cache_dir.resolve()
    assert runtime_paths.RUNTIME_LOG_ROOT == log_dir.resolve()
    assert runtime_paths.LOAD_DIR == (cache_dir / "temp" / "loaded_document").resolve()
    assert runtime_paths.TOKENIZER_CACHE_ROOT == (cache_dir / "tokenizer").resolve()
    assert runtime_paths.LOG_DIR == (log_dir / "api").resolve()


def test_runtime_paths_linux_defaults(monkeypatch, tmp_path):
    monkeypatch.delenv("RAGWB_DATA_DIR", raising=False)
    monkeypatch.delenv("RAGWB_CACHE_DIR", raising=False)
    monkeypatch.delenv("RAGWB_LOG_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg-cache"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg-state"))
    monkeypatch.setattr(os, "name", "posix", raising=False)
    monkeypatch.setattr(sys, "platform", "linux", raising=False)

    runtime_paths = _reload_runtime_paths()

    assert runtime_paths.RUNTIME_DATA_ROOT == (tmp_path / "xdg-data" / "rag-workbench").resolve()
    assert runtime_paths.RUNTIME_CACHE_ROOT == (tmp_path / "xdg-cache" / "rag-workbench").resolve()
    assert runtime_paths.RUNTIME_LOG_ROOT == (tmp_path / "xdg-state" / "rag-workbench").resolve()

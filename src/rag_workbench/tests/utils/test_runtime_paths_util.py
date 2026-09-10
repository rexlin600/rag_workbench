import os
from pathlib import Path
from unittest.mock import patch

from rag_workbench.utils.runtime_paths_util import (
    _expand_path,
    _platform_cache_dir,
    _platform_data_dir,
    _platform_log_dir,
    _resolve_root,
    ensure_dir,
)


class TestExpandPath:
    def test_tilde_expanded(self):
        result = _expand_path("~/test_path")
        assert "~" not in str(result)
        assert str(Path.home()) in str(result)

    def test_returns_absolute_path(self, tmp_path):
        result = _expand_path(str(tmp_path))
        assert result.is_absolute()

    def test_resolves_dot(self):
        result = _expand_path("~/.")
        assert result == Path.home().resolve()


class TestPlatformDirs:
    def test_data_dir_returns_path(self):
        assert isinstance(_platform_data_dir(), Path)

    def test_cache_dir_returns_path(self):
        assert isinstance(_platform_cache_dir(), Path)

    def test_log_dir_returns_path(self):
        assert isinstance(_platform_log_dir(), Path)

    def test_darwin_data_dir(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "darwin"
            result = _platform_data_dir()
            assert "RAG Workbench" in str(result)

    def test_darwin_cache_dir(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "darwin"
            result = _platform_cache_dir()
            assert "RAG Workbench" in str(result)

    def test_linux_data_dir_uses_xdg(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "linux"
            with patch.dict(os.environ, {"XDG_DATA_HOME": "/xdg/data"}):
                result = _platform_data_dir()
                assert "/xdg/data" in str(result)

    def test_linux_cache_dir_uses_xdg(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "linux"
            with patch.dict(os.environ, {"XDG_CACHE_HOME": "/xdg/cache"}):
                result = _platform_cache_dir()
                assert "/xdg/cache" in str(result)


class TestResolveRoot:
    def test_env_var_overrides_factory(self, tmp_path):
        var = "TEST_DS_RESOLVE_ROOT_ABC"
        with patch.dict(os.environ, {var: str(tmp_path)}):
            result = _resolve_root(var, lambda: Path("/fallback"))
        assert result == tmp_path.resolve()

    def test_factory_used_when_env_not_set(self):
        var = "TEST_DS_RESOLVE_ROOT_NOTSET"
        os.environ.pop(var, None)
        result = _resolve_root(var, lambda: Path("/my/default"))
        assert result == Path("/my/default")

    def test_tilde_expanded_from_env(self):
        var = "TEST_DS_RESOLVE_ROOT_TILDE"
        with patch.dict(os.environ, {var: "~/tilde_test_dir"}):
            result = _resolve_root(var, lambda: Path("/fallback"))
        assert "~" not in str(result)


class TestPlatformDirsWin32:
    def test_win32_data_dir_uses_appdata(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch.dict(os.environ, {"APPDATA": "/fake/appdata"}):
                result = _platform_data_dir()
                assert "RAG Workbench" in str(result)

    def test_win32_cache_dir_uses_localappdata(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch.dict(os.environ, {"LOCALAPPDATA": "/fake/localappdata"}):
                result = _platform_cache_dir()
                assert "RAG Workbench" in str(result)

    def test_win32_log_dir_uses_localappdata(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch.dict(os.environ, {"LOCALAPPDATA": "/fake/localappdata"}):
                result = _platform_log_dir()
                assert "RAG Workbench" in str(result)

    def test_linux_data_dir_without_xdg_uses_home(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "linux"
            env = {k: v for k, v in os.environ.items() if k != "XDG_DATA_HOME"}
            with patch.dict(os.environ, env, clear=True):
                result = _platform_data_dir()
                assert "rag-workbench" in str(result)

    def test_linux_cache_dir_without_xdg_uses_home(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "linux"
            env = {k: v for k, v in os.environ.items() if k != "XDG_CACHE_HOME"}
            with patch.dict(os.environ, env, clear=True):
                result = _platform_cache_dir()
                assert "rag-workbench" in str(result)

    def test_linux_log_dir_uses_xdg_state(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "linux"
            with patch.dict(os.environ, {"XDG_STATE_HOME": "/xdg/state"}):
                result = _platform_log_dir()
                assert "/xdg/state" in str(result)

    def test_darwin_log_dir(self):
        with patch("rag_workbench.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "darwin"
            result = _platform_log_dir()
            assert "RAG Workbench" in str(result)


class TestEnsureDir:
    def test_creates_nested_directory(self, tmp_path):
        d = tmp_path / "a" / "b" / "c"
        result = ensure_dir(d)
        assert d.exists() and d.is_dir()
        assert result == d

    def test_existing_dir_not_raises(self, tmp_path):
        result = ensure_dir(tmp_path)
        assert result == tmp_path

    def test_returns_path_instance(self, tmp_path):
        d = tmp_path / "new_dir"
        assert isinstance(ensure_dir(d), Path)

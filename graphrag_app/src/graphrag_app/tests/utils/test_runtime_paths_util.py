import os
import pytest
from pathlib import Path
from unittest.mock import patch

from graphrag_app.utils.runtime_paths_util import (
    _expand_path,
    _platform_data_dir,
    _platform_cache_dir,
    _platform_log_dir,
    _resolve_root,
    ensure_dir,
)


class TestExpandPath:
    def test_tilde_expanded_to_home(self):
        result = _expand_path("~/some/path")
        assert str(Path.home()) in str(result)
        assert "~" not in str(result)

    def test_absolute_path_resolved(self, tmp_path):
        result = _expand_path(str(tmp_path))
        assert result.is_absolute()

    def test_path_is_resolved(self):
        result = _expand_path("~/.")
        assert result == Path.home().resolve()


class TestPlatformDirs:
    def test_platform_data_dir_returns_path(self):
        result = _platform_data_dir()
        assert isinstance(result, Path)
        assert len(result.parts) > 0

    def test_platform_cache_dir_returns_path(self):
        result = _platform_cache_dir()
        assert isinstance(result, Path)

    def test_platform_log_dir_returns_path(self):
        result = _platform_log_dir()
        assert isinstance(result, Path)

    def test_platform_data_dir_darwin(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "darwin"
            result = _platform_data_dir()
            assert "Application Support" in str(result) or "RAG Workbench" in str(result)

    def test_platform_cache_dir_darwin(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "darwin"
            result = _platform_cache_dir()
            assert "Caches" in str(result) or "RAG Workbench" in str(result)

    def test_platform_data_dir_linux(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "linux"
            result = _platform_data_dir()
            assert "rag-workbench" in str(result) or "share" in str(result)

    def test_platform_data_dir_linux_xdg_override(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "linux"
            with patch.dict(os.environ, {"XDG_DATA_HOME": "/custom/data"}):
                result = _platform_data_dir()
                assert "/custom/data" in str(result)


class TestResolveRoot:
    def test_env_var_overrides_default(self, tmp_path):
        env_name = "TEST_RESOLVE_ROOT_VAR_XYZ"
        with patch.dict(os.environ, {env_name: str(tmp_path)}):
            result = _resolve_root(env_name, lambda: Path("/default"))
            assert result == tmp_path.resolve()

    def test_default_factory_used_when_env_not_set(self):
        env_name = "TEST_RESOLVE_ROOT_NONEXISTENT_VAR"
        os.environ.pop(env_name, None)
        default_path = Path("/some/default")
        result = _resolve_root(env_name, lambda: default_path)
        assert result == default_path

    def test_tilde_in_env_var_expanded(self, tmp_path):
        env_name = "TEST_RESOLVE_ROOT_TILDE_VAR"
        with patch.dict(os.environ, {env_name: "~/tmp_test_resolve"}):
            result = _resolve_root(env_name, lambda: Path("/fallback"))
            assert "~" not in str(result)
            assert str(Path.home()) in str(result)


class TestEnsureDir:
    def test_creates_directory_if_not_exists(self, tmp_path):
        new_dir = tmp_path / "sub" / "nested"
        result = ensure_dir(new_dir)
        assert new_dir.exists()
        assert new_dir.is_dir()
        assert result == new_dir

    def test_existing_directory_not_raises(self, tmp_path):
        result = ensure_dir(tmp_path)
        assert result == tmp_path

    def test_returns_path_object(self, tmp_path):
        new_dir = tmp_path / "test_dir"
        result = ensure_dir(new_dir)
        assert isinstance(result, Path)


class TestPlatformDirsWindows:
    def test_platform_data_dir_windows_with_appdata(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch.dict(os.environ, {"APPDATA": "C:\\Users\\test\\AppData\\Roaming"}):
                result = _platform_data_dir()
                assert "RAG Workbench" in str(result)

    def test_platform_data_dir_windows_without_appdata(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "win32"
            env_without_appdata = {k: v for k, v in os.environ.items() if k != "APPDATA"}
            with patch.dict(os.environ, env_without_appdata, clear=True):
                result = _platform_data_dir()
                assert "RAG Workbench" in str(result)

    def test_platform_cache_dir_windows_with_localappdata(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch.dict(os.environ, {"LOCALAPPDATA": "C:\\Users\\test\\AppData\\Local"}):
                result = _platform_cache_dir()
                assert "RAG Workbench" in str(result)
                assert "Cache" in str(result)

    def test_platform_cache_dir_windows_without_localappdata(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "win32"
            env_without = {k: v for k, v in os.environ.items() if k != "LOCALAPPDATA"}
            with patch.dict(os.environ, env_without, clear=True):
                result = _platform_cache_dir()
                assert "RAG Workbench" in str(result)

    def test_platform_log_dir_windows_with_localappdata(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "win32"
            with patch.dict(os.environ, {"LOCALAPPDATA": "C:\\Users\\test\\AppData\\Local"}):
                result = _platform_log_dir()
                assert "RAG Workbench" in str(result)
                assert "Logs" in str(result)

    def test_platform_log_dir_windows_without_localappdata(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "win32"
            env_without = {k: v for k, v in os.environ.items() if k != "LOCALAPPDATA"}
            with patch.dict(os.environ, env_without, clear=True):
                result = _platform_log_dir()
                assert "RAG Workbench" in str(result)

    def test_platform_cache_dir_linux_xdg_override(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "linux"
            with patch.dict(os.environ, {"XDG_CACHE_HOME": "/custom/cache"}):
                result = _platform_cache_dir()
                assert "/custom/cache" in str(result)

    def test_platform_log_dir_linux_xdg_state_override(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "linux"
            with patch.dict(os.environ, {"XDG_STATE_HOME": "/custom/state"}):
                result = _platform_log_dir()
                assert "/custom/state" in str(result)

    def test_platform_log_dir_darwin(self):
        with patch("graphrag_app.utils.runtime_paths_util.sys") as mock_sys:
            mock_sys.platform = "darwin"
            result = _platform_log_dir()
            assert "Logs" in str(result) or "RAG Workbench" in str(result)

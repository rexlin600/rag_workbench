"""Unit tests for src.utils.tokenizer_utils."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.utils.tokenizer_utils import (
    DEFAULT_TOKENIZER_PATH,
    TOKENIZER_CACHE_DIR,
    TOKENIZER_INDEX_FILE,
    count_llm_tokens,
    count_tokens,
    download_tokenizer,
    get_llm_tokenizer_path,
    get_local_tokenizer_path,
    get_tokenizer,
    is_tokenizer_cached,
    load_tokenizer_index,
    save_tokenizer_index,
    truncate_by_tokens,
    update_tokenizer_index,
)


# ===================================================================
# get_llm_tokenizer_path
# ===================================================================
class TestGetLlmTokenizerPath:
    def test_alibaba_default(self):
        result = get_llm_tokenizer_path("alibaba", "some-model")
        assert result == "cl100k_base"

    def test_alibaba_qwen(self):
        result = get_llm_tokenizer_path("alibaba", "qwen-max")
        assert result == "cl100k_base"

    def test_alibaba_qwq(self):
        result = get_llm_tokenizer_path("alibaba", "qwq-32b")
        assert result == "cl100k_base"

    def test_deepseek_default(self):
        result = get_llm_tokenizer_path("deepseek", "deepseek-chat")
        assert result == "cl100k_base"

    def test_bytedance_default(self):
        result = get_llm_tokenizer_path("bytedance", "some-model")
        assert result == "cl100k_base"

    def test_bytedance_doubao(self):
        result = get_llm_tokenizer_path("bytedance", "doubao-pro")
        assert result == "cl100k_base"

    def test_openai_default(self):
        result = get_llm_tokenizer_path("openai", "gpt-4o")
        assert result == "cl100k_base"

    def test_openai_gpt4(self):
        result = get_llm_tokenizer_path("openai", "gpt-4-turbo")
        assert result == "cl100k_base"

    def test_openai_gpt35(self):
        result = get_llm_tokenizer_path("openai", "gpt-3.5-turbo")
        assert result == "cl100k_base"

    def test_zhipuai_default(self):
        result = get_llm_tokenizer_path("zhipuai", "some-model")
        assert result == "THUDM/glm-4-9b-chat"

    def test_zhipuai_glm4(self):
        result = get_llm_tokenizer_path("zhipuai", "glm-4")
        assert result == "THUDM/glm-4-9b-chat"

    def test_zhipuai_glm3(self):
        result = get_llm_tokenizer_path("zhipuai", "glm-3")
        assert result == "THUDM/chatglm3-6b"

    def test_unknown_provider_returns_cl100k_base(self):
        result = get_llm_tokenizer_path("unknown_vendor", "some-model")
        assert result == "cl100k_base"

    def test_case_insensitive_provider(self):
        result = get_llm_tokenizer_path("Alibaba", "model")
        assert result == "cl100k_base"

    def test_case_insensitive_model_matching(self):
        result = get_llm_tokenizer_path("alibaba", "QWEN-max")
        assert result == "cl100k_base"


# ===================================================================
# get_local_tokenizer_path
# ===================================================================
class TestGetLocalTokenizerPath:
    def test_converts_hf_name(self):
        result = get_local_tokenizer_path("Qwen/Qwen3-Embedding-8B")
        assert result == Path(TOKENIZER_CACHE_DIR) / "Qwen_Qwen3-Embedding-8B"

    def test_converts_bge(self):
        result = get_local_tokenizer_path("BAAI/bge-m3")
        assert result == Path(TOKENIZER_CACHE_DIR) / "BAAI_bge-m3"

    def test_no_slash(self):
        result = get_local_tokenizer_path("simple-model")
        assert result == Path(TOKENIZER_CACHE_DIR) / "simple-model"


# ===================================================================
# is_tokenizer_cached
# ===================================================================
class TestIsTokenizerCached:
    def test_returns_true_when_all_required_and_optional_exist(self, tmp_path: Path):
        (tmp_path / "tokenizer_config.json").write_text("{}")
        (tmp_path / "tokenizer.json").write_text("{}")
        assert is_tokenizer_cached(tmp_path) is True

    def test_returns_false_when_required_missing(self, tmp_path: Path):
        (tmp_path / "tokenizer.json").write_text("{}")
        assert is_tokenizer_cached(tmp_path) is False

    def test_returns_false_when_optional_missing(self, tmp_path: Path):
        (tmp_path / "tokenizer_config.json").write_text("{}")
        assert is_tokenizer_cached(tmp_path) is False

    def test_returns_true_with_different_optional(self, tmp_path: Path):
        (tmp_path / "tokenizer_config.json").write_text("{}")
        (tmp_path / "config.json").write_text("{}")
        assert is_tokenizer_cached(tmp_path) is True

    def test_returns_true_with_vocab_txt(self, tmp_path: Path):
        (tmp_path / "tokenizer_config.json").write_text("{}")
        (tmp_path / "vocab.txt").write_text("")
        assert is_tokenizer_cached(tmp_path) is True

    def test_returns_true_with_merges_txt(self, tmp_path: Path):
        (tmp_path / "tokenizer_config.json").write_text("{}")
        (tmp_path / "merges.txt").write_text("")
        assert is_tokenizer_cached(tmp_path) is True

    def test_returns_true_with_tokenizer_model(self, tmp_path: Path):
        (tmp_path / "tokenizer_config.json").write_text("{}")
        (tmp_path / "tokenizer.model").write_bytes(b"")
        assert is_tokenizer_cached(tmp_path) is True

    def test_returns_false_for_nonexistent_dir(self, tmp_path: Path):
        assert is_tokenizer_cached(tmp_path / "nope") is False


# ===================================================================
# load_tokenizer_index
# ===================================================================
class TestLoadTokenizerIndex:
    def test_returns_empty_when_file_missing(self, tmp_path: Path):
        with patch.object(
            type(TOKENIZER_INDEX_FILE).__class__,
            "exists",
            return_value=False,
        ) if False else patch(
            "src.utils.tokenizer_utils.TOKENIZER_INDEX_FILE",
            tmp_path / "nonexistent.json",
        ):
            result = load_tokenizer_index()
            assert result == {"tokenizers": {}, "version": "1.0.0"}

    def test_loads_valid_index(self, tmp_path: Path):
        idx_file = tmp_path / "models.json"
        data = {"tokenizers": {"model/a": {"status": "ready"}}, "version": "2.0.0"}
        idx_file.write_text(json.dumps(data))
        with patch("src.utils.tokenizer_utils.TOKENIZER_INDEX_FILE", idx_file):
            result = load_tokenizer_index()
            assert result["version"] == "2.0.0"
            assert "model/a" in result["tokenizers"]

    def test_returns_default_on_invalid_json(self, tmp_path: Path):
        idx_file = tmp_path / "models.json"
        idx_file.write_text("not valid json")
        with patch("src.utils.tokenizer_utils.TOKENIZER_INDEX_FILE", idx_file):
            result = load_tokenizer_index()
            assert result == {"tokenizers": {}, "version": "1.0.0"}

    def test_returns_default_on_io_error(self, tmp_path: Path):
        idx_file = tmp_path / "models.json"
        idx_file.write_text("{}")
        with patch("src.utils.tokenizer_utils.TOKENIZER_INDEX_FILE", idx_file):
            with patch("builtins.open", side_effect=IOError("disk error")):
                result = load_tokenizer_index()
                assert result == {"tokenizers": {}, "version": "1.0.0"}


# ===================================================================
# save_tokenizer_index
# ===================================================================
class TestSaveTokenizerIndex:
    def test_saves_with_timestamp(self, tmp_path: Path):
        idx_file = tmp_path / "models.json"
        with patch("src.utils.tokenizer_utils.TOKENIZER_INDEX_FILE", idx_file):
            save_tokenizer_index({"tokenizers": {}, "version": "1.0.0"})

        data = json.loads(idx_file.read_text())
        assert "updated_at" in data

    def test_creates_parent_directories(self, tmp_path: Path):
        idx_file = tmp_path / "sub" / "dir" / "models.json"
        with patch("src.utils.tokenizer_utils.TOKENIZER_INDEX_FILE", idx_file):
            save_tokenizer_index({"tokenizers": {}})

        assert idx_file.exists()

    def test_io_error_is_silently_ignored(self, tmp_path: Path):
        idx_file = tmp_path / "models.json"
        with patch("src.utils.tokenizer_utils.TOKENIZER_INDEX_FILE", idx_file):
            with patch("builtins.open", side_effect=IOError("write error")):
                # Should not raise
                save_tokenizer_index({"tokenizers": {}})


# ===================================================================
# update_tokenizer_index
# ===================================================================
class TestUpdateTokenizerIndex:
    def test_updates_index_with_new_entry(self, tmp_path: Path):
        idx_file = tmp_path / "models.json"
        with patch("src.utils.tokenizer_utils.TOKENIZER_INDEX_FILE", idx_file):
            local_path = tmp_path / "tokenizer" / "my_model"
            local_path.mkdir(parents=True, exist_ok=True)
            update_tokenizer_index("org/model", local_path, size_bytes=1234)

        data = json.loads(idx_file.read_text())
        assert "org/model" in data["tokenizers"]
        entry = data["tokenizers"]["org/model"]
        assert entry["status"] == "ready"
        assert entry["size_bytes"] == 1234
        assert entry["local_path"] == str(local_path.resolve())
        assert "downloaded_at" in entry


# ===================================================================
# download_tokenizer
# ===================================================================
class TestDownloadTokenizer:
    def test_returns_cached_if_exists_and_not_force(self, tmp_path: Path):
        # Create a "cached" tokenizer dir
        cache_dir = tmp_path / "cached_model"
        cache_dir.mkdir()
        (cache_dir / "tokenizer_config.json").write_text("{}")
        (cache_dir / "tokenizer.json").write_text("{}")

        with patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=cache_dir):
            result = download_tokenizer("org/model", force=False)
            assert result == cache_dir

    def test_returns_none_in_offline_mode(self, tmp_path: Path):
        cache_dir = tmp_path / "no_cache"
        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=cache_dir),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", return_value=False),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", True),
        ):
            result = download_tokenizer("org/model")
            assert result is None

    def test_downloads_and_returns_path(self, tmp_path: Path):
        cache_dir = tmp_path / "download"

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=cache_dir),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", side_effect=[False, True]),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils._get_download_endpoints", return_value=["https://huggingface.co"]),
            patch("src.utils.tokenizer_utils.snapshot_download") as mock_snapshot,
            patch("src.utils.tokenizer_utils.update_tokenizer_index"),
        ):
            def _create_files(**_kwargs):
                cache_dir.mkdir(parents=True, exist_ok=True)
                (cache_dir / "tokenizer_config.json").write_text("{}")
                (cache_dir / "tokenizer.json").write_text("{}")

            mock_snapshot.side_effect = _create_files
            result = download_tokenizer("org/model")

            mock_snapshot.assert_called_once()
            assert result == cache_dir

    def test_returns_none_on_exception(self, tmp_path: Path):
        cache_dir = tmp_path / "fail_dir"
        cache_dir.mkdir()  # exists but empty

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=cache_dir),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", side_effect=[False, False]),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils._get_download_endpoints", return_value=["https://huggingface.co"]),
            patch("src.utils.tokenizer_utils.snapshot_download", side_effect=Exception("network error")),
        ):
            result = download_tokenizer("org/model")
            assert result is None

    def test_cleans_up_empty_dir_on_failure(self, tmp_path: Path):
        cache_dir = tmp_path / "cleanup_dir"

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=cache_dir),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", side_effect=[False, False]),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils._get_download_endpoints", return_value=["https://huggingface.co"]),
            patch("src.utils.tokenizer_utils.snapshot_download", side_effect=Exception("fail")),
        ):
            download_tokenizer("org/model")
            assert not cache_dir.exists()

    def test_force_redownload(self, tmp_path: Path):
        cache_dir = tmp_path / "cached_model"
        cache_dir.mkdir()
        (cache_dir / "tokenizer_config.json").write_text("{}")
        (cache_dir / "tokenizer.json").write_text("{}")

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=cache_dir),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils._get_download_endpoints", return_value=["https://huggingface.co"]),
            patch("src.utils.tokenizer_utils.snapshot_download") as mock_snapshot,
            patch("src.utils.tokenizer_utils.update_tokenizer_index"),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", return_value=True),
        ):
            download_tokenizer("org/model", force=True)
            assert mock_snapshot.call_args.kwargs["force_download"] is True

    def test_falls_back_to_second_endpoint(self, tmp_path: Path):
        cache_dir = tmp_path / "download"

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=cache_dir),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", side_effect=[False, True]),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch(
                "src.utils.tokenizer_utils._get_download_endpoints",
                return_value=["https://mirror.example", "https://huggingface.co"],
            ),
            patch("src.utils.tokenizer_utils.update_tokenizer_index"),
            patch("src.utils.tokenizer_utils.snapshot_download") as mock_snapshot,
        ):
            def _download_side_effect(**kwargs):
                if kwargs["endpoint"] == "https://mirror.example":
                    raise RuntimeError("mirror failed")
                cache_dir.mkdir(parents=True, exist_ok=True)
                (cache_dir / "tokenizer_config.json").write_text("{}")
                (cache_dir / "tokenizer.json").write_text("{}")

            mock_snapshot.side_effect = _download_side_effect
            result = download_tokenizer("org/model")

            assert result == cache_dir
            assert mock_snapshot.call_count == 2


# ===================================================================
# get_tokenizer
# ===================================================================
class TestGetTokenizer:
    def setup_method(self):
        """Clear tokenizer cache before each test."""
        from src.utils import tokenizer_utils
        tokenizer_utils._tokenizer_cache.clear()

    def test_uses_default_path_when_none(self):
        mock_tokenizer = MagicMock()
        dl_path = Path("/downloaded/default")

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=Path("/fake")),
            patch("src.utils.tokenizer_utils.download_tokenizer", return_value=dl_path) as mock_dl,
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", side_effect=[False, True]),
            patch("src.utils.tokenizer_utils.TOKENIZER_AUTO_DOWNLOAD", True),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils.AutoTokenizer") as mock_at,
        ):
            mock_at.from_pretrained.return_value = mock_tokenizer
            result = get_tokenizer(None)
            mock_dl.assert_called_once_with(DEFAULT_TOKENIZER_PATH)
            mock_at.from_pretrained.assert_called_once_with(
                str(dl_path),
                trust_remote_code=True,
                local_files_only=True,
            )
            assert result == mock_tokenizer

    def test_loads_from_local_cache(self):
        mock_tokenizer = MagicMock()
        local_path = Path("/local/cache/model")

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=local_path),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", return_value=True),
            patch("src.utils.tokenizer_utils.AutoTokenizer") as mock_at,
        ):
            mock_at.from_pretrained.return_value = mock_tokenizer
            result = get_tokenizer("some-model")
            mock_at.from_pretrained.assert_called_once_with(
                str(local_path),
                trust_remote_code=True,
                local_files_only=True,
            )
            assert result == mock_tokenizer

    def test_local_load_fails_auto_download_succeeds(self):
        mock_tokenizer = MagicMock()
        local_path = Path("/local/fail")
        dl_path = Path("/downloaded/path")

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=local_path),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", return_value=True),
            patch("src.utils.tokenizer_utils.TOKENIZER_AUTO_DOWNLOAD", True),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils.download_tokenizer", return_value=dl_path) as mock_dl,
            patch("src.utils.tokenizer_utils.AutoTokenizer") as mock_at,
        ):
            # First call (local) fails, second (downloaded) succeeds
            mock_at.from_pretrained.side_effect = [Exception("local fail"), mock_tokenizer]
            result = get_tokenizer("model-x")
            assert result == mock_tokenizer
            mock_dl.assert_called_once_with("model-x")

    def test_local_load_fails_download_fails_falls_back_to_hf(self):
        local_path = Path("/local/fail")

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=local_path),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", return_value=True),
            patch("src.utils.tokenizer_utils.TOKENIZER_AUTO_DOWNLOAD", True),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils.download_tokenizer", return_value=None),
            patch("src.utils.tokenizer_utils.AutoTokenizer") as mock_at,
        ):
            mock_at.from_pretrained.side_effect = Exception("local fail")
            result = get_tokenizer("model-x")
            assert result is None

    def test_local_load_fails_no_auto_download(self):
        local_path = Path("/local/fail")

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=local_path),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", return_value=True),
            patch("src.utils.tokenizer_utils.TOKENIZER_AUTO_DOWNLOAD", False),
            patch("src.utils.tokenizer_utils.AutoTokenizer") as mock_at,
        ):
            mock_at.from_pretrained.side_effect = Exception("local fail")
            result = get_tokenizer("model-x")
            assert result is None

    def test_not_cached_auto_download_succeeds(self):
        mock_tokenizer = MagicMock()
        local_path = Path("/not/cached")
        dl_path = Path("/downloaded")

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=local_path),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", side_effect=[False, True]),
            patch("src.utils.tokenizer_utils.TOKENIZER_AUTO_DOWNLOAD", True),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils.download_tokenizer", return_value=dl_path) as mock_dl,
            patch("src.utils.tokenizer_utils.AutoTokenizer") as mock_at,
        ):
            mock_at.from_pretrained.return_value = mock_tokenizer
            get_tokenizer("new-model")
            mock_dl.assert_called_once_with("new-model")
            # Line 314: loads from downloaded local path
            mock_at.from_pretrained.assert_called_once_with(
                str(dl_path), trust_remote_code=True, local_files_only=True
            )

    def test_not_cached_auto_download_fails_falls_back(self):
        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=Path("/x")),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", return_value=False),
            patch("src.utils.tokenizer_utils.TOKENIZER_AUTO_DOWNLOAD", True),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils.download_tokenizer", return_value=None),
        ):
            result = get_tokenizer("new-model")
            assert result is None

    def test_not_cached_no_auto_download(self):
        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=Path("/x")),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", return_value=False),
            patch("src.utils.tokenizer_utils.TOKENIZER_AUTO_DOWNLOAD", False),
        ):
            result = get_tokenizer("new-model")
            assert result is None

    def test_returns_cached_tokenizer_on_second_call(self):
        """Second call should return the same cached object without re-loading."""
        mock_tokenizer = MagicMock()
        dl_path = Path("/downloaded")

        with (
            patch("src.utils.tokenizer_utils.get_local_tokenizer_path", return_value=Path("/x")),
            patch("src.utils.tokenizer_utils.is_tokenizer_cached", side_effect=[False, True]),
            patch("src.utils.tokenizer_utils.TOKENIZER_AUTO_DOWNLOAD", True),
            patch("src.utils.tokenizer_utils.TOKENIZER_OFFLINE_MODE", False),
            patch("src.utils.tokenizer_utils.download_tokenizer", return_value=dl_path),
            patch("src.utils.tokenizer_utils.AutoTokenizer") as mock_at,
        ):
            mock_at.from_pretrained.return_value = mock_tokenizer
            r1 = get_tokenizer("cached-model")
            r2 = get_tokenizer("cached-model")
            assert r1 is r2
            # AutoTokenizer.from_pretrained should only be called once
            assert mock_at.from_pretrained.call_count == 1

    def test_special_tiktoken_encoding_returns_none(self):
        assert get_tokenizer("cl100k_base") is None


# ===================================================================
# count_tokens
# ===================================================================
class TestCountTokens:
    def test_empty_text_returns_zero(self):
        assert count_tokens("") == 0

    def test_none_path_uses_default(self):
        mock_tokenizer = MagicMock()
        mock_tokenizer.encode.return_value = [1, 2, 3]

        with patch("src.utils.tokenizer_utils.get_tokenizer", return_value=mock_tokenizer):
            result = count_tokens("hello world")
            assert result == 3
            mock_tokenizer.encode.assert_called_once_with("hello world", add_special_tokens=False)


# ===================================================================
# count_llm_tokens
# ===================================================================
class TestCountLlmTokens:
    def test_empty_text_returns_zero(self):
        assert count_llm_tokens("", "alibaba", "qwen") == 0

    def test_cl100k_base_with_tiktoken(self):
        mock_encoding = MagicMock()
        mock_encoding.encode.return_value = [1, 2, 3, 4, 5]

        with (
            patch("src.utils.tokenizer_utils.get_llm_tokenizer_path", return_value="cl100k_base"),
            patch("tiktoken.get_encoding", return_value=mock_encoding),
        ):
            result = count_llm_tokens("hello world", "openai", "gpt-4")
            assert result == 5

    def test_cl100k_base_without_tiktoken(self):
        with (
            patch("src.utils.tokenizer_utils.get_llm_tokenizer_path", return_value="cl100k_base"),
            patch("tiktoken.get_encoding", side_effect=ImportError),
        ):
            result = count_llm_tokens("hello world", "openai", "gpt-4")
            # Fallback: len(text) / 2
            assert result == int(len("hello world") / 2)

    def test_non_cl100k_uses_transformers(self):
        mock_tokenizer = MagicMock()
        mock_tokenizer.encode.return_value = [10, 20, 30]

        with (
            patch("src.utils.tokenizer_utils.get_llm_tokenizer_path", return_value="THUDM/glm-4-9b-chat"),
            patch("src.utils.tokenizer_utils.get_tokenizer", return_value=mock_tokenizer),
        ):
            result = count_llm_tokens("some text", "zhipuai", "glm-4")
            assert result == 3

    def test_non_cl100k_exception_falls_back_to_tiktoken(self):
        mock_encoding = MagicMock()
        mock_encoding.encode.return_value = [1, 2, 3]

        with (
            patch("src.utils.tokenizer_utils.get_llm_tokenizer_path", return_value="THUDM/glm-4-9b-chat"),
            patch("src.utils.tokenizer_utils.get_tokenizer", side_effect=Exception("fail")),
            patch("src.utils.tokenizer_utils._get_tiktoken_encoding", return_value=mock_encoding),
        ):
            result = count_llm_tokens("some text here", "zhipuai", "glm-4")
            assert result == 3


# ===================================================================
# truncate_by_tokens
# ===================================================================
class TestTruncateByTokens:
    def test_empty_text_returns_empty(self):
        assert truncate_by_tokens("", 100) == ""

    def test_text_under_limit_returned_as_is(self):
        mock_tokenizer = MagicMock()
        mock_tokenizer.encode.return_value = [1, 2, 3]

        with patch("src.utils.tokenizer_utils.get_tokenizer", return_value=mock_tokenizer):
            result = truncate_by_tokens("short text", max_tokens=100)
            assert result == "short text"

    def test_text_over_limit_is_truncated(self):
        mock_tokenizer = MagicMock()
        # Simulate 10 tokens, truncate to 5
        mock_tokenizer.encode.return_value = list(range(10))
        mock_tokenizer.decode.return_value = "truncated"

        with patch("src.utils.tokenizer_utils.get_tokenizer", return_value=mock_tokenizer):
            result = truncate_by_tokens("long text", max_tokens=5)
            mock_tokenizer.decode.assert_called_once_with(
                list(range(5)), skip_special_tokens=False
            )
            assert result == "truncated"

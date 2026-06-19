import json
import os
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

from graphrag_app.utils.tokenizer_util import (
    _estimate_tokens_char_based,
    _is_special_tiktoken_encoding,
    _get_cached_tokenizer_dir,
    _get_tiktoken_encoding,
    _configure_hf_runtime,
    _get_download_endpoints,
    get_llm_tokenizer_path,
    get_local_tokenizer_path,
    is_tokenizer_cached,
    load_tokenizer_index,
    save_tokenizer_index,
    update_tokenizer_index,
    download_tokenizer,
    get_tokenizer,
    prefetch_tokenizer,
    _try_load_tokenizer,
    count_tokens,
    count_llm_tokens,
    truncate_by_tokens,
)


class TestEstimateTokensCharBased:
    def test_empty_string_returns_zero(self):
        assert _estimate_tokens_char_based("") == 0

    def test_none_like_empty_returns_zero(self):
        assert _estimate_tokens_char_based("") == 0

    def test_ascii_text_returns_positive(self):
        result = _estimate_tokens_char_based("hello world")
        assert result > 0

    def test_cjk_text_weighted_higher_than_ascii(self):
        ascii_text = "a" * 10
        cjk_text = "中" * 10
        assert _estimate_tokens_char_based(cjk_text) > _estimate_tokens_char_based(ascii_text)

    def test_single_char_returns_at_least_one(self):
        assert _estimate_tokens_char_based("a") >= 1

    def test_cjk_unified_ideograph_counted(self):
        result = _estimate_tokens_char_based("中文")
        assert result >= 1

    def test_japanese_kana_counted_as_cjk(self):
        result = _estimate_tokens_char_based("あいう")
        assert result >= 1

    def test_hangul_counted_as_cjk(self):
        result = _estimate_tokens_char_based("한국어")
        assert result >= 1

    def test_mixed_cjk_and_ascii(self):
        result = _estimate_tokens_char_based("hello 世界")
        assert result > 0

    @pytest.mark.parametrize("text,expected_min", [
        ("hello", 1),
        ("中文文本", 4),
        ("a" * 100, 20),
    ])
    def test_various_inputs_positive(self, text, expected_min):
        assert _estimate_tokens_char_based(text) >= expected_min


class TestIsSpecialTiktokenEncoding:
    @pytest.mark.parametrize("encoding", ["cl100k_base", "o200k_base", "p50k_base", "r50k_base"])
    def test_known_special_encodings_return_true(self, encoding):
        assert _is_special_tiktoken_encoding(encoding) is True

    def test_hf_model_name_returns_false(self):
        assert _is_special_tiktoken_encoding("Alibaba-NLP/gte-multilingual-base") is False

    def test_none_returns_false(self):
        assert _is_special_tiktoken_encoding(None) is False

    def test_empty_string_returns_false(self):
        assert _is_special_tiktoken_encoding("") is False

    def test_unknown_name_returns_false(self):
        assert _is_special_tiktoken_encoding("some_unknown_encoding") is False


class TestGetCachedTokenizerDir:
    def test_slash_in_model_name_replaced_with_underscore(self):
        result = _get_cached_tokenizer_dir("Alibaba-NLP/gte-multilingual-base")
        assert "/" not in result.name
        assert "Alibaba-NLP_gte-multilingual-base" in str(result)

    def test_returns_path_object(self):
        result = _get_cached_tokenizer_dir("some/model")
        assert isinstance(result, Path)


class TestGetLlmTokenizerPath:
    @pytest.mark.parametrize("provider", ["alibaba", "deepseek", "bytedance", "openai", "zhipuai"])
    def test_known_providers_return_cl100k_base(self, provider):
        result = get_llm_tokenizer_path(provider, "any-model")
        assert result == "cl100k_base"

    def test_unknown_provider_returns_cl100k_base(self):
        result = get_llm_tokenizer_path("unknown_provider", "model")
        assert result == "cl100k_base"

    def test_provider_case_insensitive(self):
        result = get_llm_tokenizer_path("ALIBABA", "qwen-max")
        assert result == "cl100k_base"

    def test_uppercase_provider_normalized(self):
        result = get_llm_tokenizer_path("OpenAI", "gpt-4")
        assert result == "cl100k_base"


class TestGetLocalTokenizerPath:
    def test_returns_path_object(self):
        result = get_local_tokenizer_path("Qwen/Qwen3-Embedding-8B")
        assert isinstance(result, Path)

    def test_slash_replaced_in_path(self):
        result = get_local_tokenizer_path("Org/ModelName")
        assert "/" not in result.name


class TestIsTokenizerCached:
    def test_returns_false_when_dir_does_not_exist(self, tmp_path):
        nonexistent = tmp_path / "no_such_dir"
        assert is_tokenizer_cached(nonexistent) is False

    def test_returns_false_when_only_required_file_present(self, tmp_path):
        model_dir = tmp_path / "model"
        model_dir.mkdir()
        (model_dir / "tokenizer_config.json").write_text("{}")
        assert is_tokenizer_cached(model_dir) is False

    def test_returns_true_when_required_and_optional_files_present(self, tmp_path):
        model_dir = tmp_path / "model"
        model_dir.mkdir()
        (model_dir / "tokenizer_config.json").write_text("{}")
        (model_dir / "tokenizer.json").write_text("{}")
        assert is_tokenizer_cached(model_dir) is True

    def test_returns_true_with_vocab_txt(self, tmp_path):
        model_dir = tmp_path / "model"
        model_dir.mkdir()
        (model_dir / "tokenizer_config.json").write_text("{}")
        (model_dir / "vocab.txt").write_text("token\n")
        assert is_tokenizer_cached(model_dir) is True

    def test_returns_false_when_required_file_missing(self, tmp_path):
        model_dir = tmp_path / "model"
        model_dir.mkdir()
        (model_dir / "tokenizer.json").write_text("{}")
        assert is_tokenizer_cached(model_dir) is False


class TestLoadTokenizerIndex:
    def test_returns_default_when_file_does_not_exist(self, tmp_path):
        with patch("graphrag_app.utils.tokenizer_util.TOKENIZER_INDEX_FILE", tmp_path / "nonexistent.json"):
            result = load_tokenizer_index()
        assert result == {"tokenizers": {}, "version": "1.0.0"}

    def test_loads_valid_json(self, tmp_path):
        index_file = tmp_path / "models.json"
        data = {"tokenizers": {"model_a": {"status": "ready"}}, "version": "1.0.0"}
        index_file.write_text(json.dumps(data), encoding="utf-8")
        with patch("graphrag_app.utils.tokenizer_util.TOKENIZER_INDEX_FILE", index_file):
            result = load_tokenizer_index()
        assert result["tokenizers"]["model_a"]["status"] == "ready"

    def test_returns_default_on_invalid_json(self, tmp_path):
        index_file = tmp_path / "models.json"
        index_file.write_text("not_valid_json{{{", encoding="utf-8")
        with patch("graphrag_app.utils.tokenizer_util.TOKENIZER_INDEX_FILE", index_file):
            result = load_tokenizer_index()
        assert result == {"tokenizers": {}, "version": "1.0.0"}


class TestSaveTokenizerIndex:
    def test_creates_file_and_adds_updated_at(self, tmp_path):
        index_file = tmp_path / "subdir" / "models.json"
        data = {"tokenizers": {}, "version": "1.0.0"}
        with patch("graphrag_app.utils.tokenizer_util.TOKENIZER_INDEX_FILE", index_file):
            save_tokenizer_index(data)
        assert index_file.exists()
        content = json.loads(index_file.read_text(encoding="utf-8"))
        assert "updated_at" in content

    def test_saves_tokenizer_data(self, tmp_path):
        index_file = tmp_path / "models.json"
        data = {"tokenizers": {"mymodel": {"status": "ready"}}, "version": "1.0.0"}
        with patch("graphrag_app.utils.tokenizer_util.TOKENIZER_INDEX_FILE", index_file):
            save_tokenizer_index(data)
        content = json.loads(index_file.read_text(encoding="utf-8"))
        assert content["tokenizers"]["mymodel"]["status"] == "ready"


class TestUpdateTokenizerIndex:
    def test_adds_entry_to_index(self, tmp_path):
        index_file = tmp_path / "models.json"
        local_path = tmp_path / "model_cache"
        local_path.mkdir()
        with patch("graphrag_app.utils.tokenizer_util.TOKENIZER_INDEX_FILE", index_file):
            update_tokenizer_index("Org/Model", local_path, size_bytes=1024)
        content = json.loads(index_file.read_text(encoding="utf-8"))
        assert "Org/Model" in content["tokenizers"]
        assert content["tokenizers"]["Org/Model"]["size_bytes"] == 1024
        assert content["tokenizers"]["Org/Model"]["status"] == "ready"


class TestCountTokens:
    def test_empty_string_returns_zero(self):
        assert count_tokens("") == 0

    def test_tiktoken_encoding_used_for_cl100k_base(self):
        result = count_tokens("hello world", tokenizer_path="cl100k_base")
        assert result > 0

    def test_count_returns_positive_for_normal_text(self):
        result = count_tokens("The quick brown fox jumps over the lazy dog")
        assert result > 0

    def test_cjk_text_counted(self):
        result = count_tokens("今天天气很好")
        assert result > 0

    def test_special_tiktoken_encoding_name_dispatched_correctly(self):
        result_cl100k = count_tokens("hello", tokenizer_path="cl100k_base")
        result_o200k = count_tokens("hello", tokenizer_path="o200k_base")
        assert result_cl100k > 0
        assert result_o200k > 0

    def test_fallback_to_char_estimate_when_all_tokenizers_unavailable(self):
        with patch("graphrag_app.utils.tokenizer_util._get_tiktoken_encoding", return_value=None):
            with patch("graphrag_app.utils.tokenizer_util.get_tokenizer", return_value=None):
                result = count_tokens("hello world")
        assert result > 0

    def test_hf_tokenizer_used_when_available(self):
        mock_tokenizer = MagicMock()
        mock_tokenizer.encode.return_value = [1, 2, 3, 4, 5]
        with patch("graphrag_app.utils.tokenizer_util.get_tokenizer", return_value=mock_tokenizer):
            result = count_tokens("some text", tokenizer_path="some/local/model")
        assert result == 5


class TestCountLlmTokens:
    def test_empty_text_returns_zero(self):
        assert count_llm_tokens("", provider="alibaba", model_name="qwen-max") == 0

    def test_returns_positive_for_normal_text(self):
        result = count_llm_tokens("hello world", provider="alibaba", model_name="qwen-max")
        assert result > 0

    def test_explicit_tokenizer_path_used_over_mapping(self):
        with patch("graphrag_app.utils.tokenizer_util.count_tokens") as mock_count:
            mock_count.return_value = 42
            count_llm_tokens("text", provider="alibaba", model_name="qwen-max", tokenizer_path="cl100k_base")
            mock_count.assert_called_once_with("text", tokenizer_path="cl100k_base")

    def test_mapping_fallback_used_when_no_explicit_path(self):
        with patch("graphrag_app.utils.tokenizer_util.count_tokens") as mock_count:
            mock_count.return_value = 10
            count_llm_tokens("text", provider="openai", model_name="gpt-4")
            args, kwargs = mock_count.call_args
            assert kwargs.get("tokenizer_path") == "cl100k_base"


class TestTruncateByTokens:
    def test_empty_string_returned_unchanged(self):
        assert truncate_by_tokens("", max_tokens=10) == ""

    def test_short_text_not_truncated(self):
        text = "short"
        result = truncate_by_tokens(text, max_tokens=1000, tokenizer_path="cl100k_base")
        assert result == text

    def test_long_text_truncated_within_token_limit(self):
        long_text = "word " * 200
        result = truncate_by_tokens(long_text, max_tokens=10, tokenizer_path="cl100k_base")
        truncated_count = count_tokens(result, tokenizer_path="cl100k_base")
        assert truncated_count <= 10

    def test_truncated_result_is_substring_of_original(self):
        original = "hello world this is a test sentence with many tokens to truncate"
        result = truncate_by_tokens(original, max_tokens=3, tokenizer_path="cl100k_base")
        assert original.startswith(result) or result in original

    def test_fallback_char_estimate_when_tiktoken_unavailable(self):
        with patch("graphrag_app.utils.tokenizer_util._get_tiktoken_encoding", return_value=None):
            with patch("graphrag_app.utils.tokenizer_util.get_tokenizer", return_value=None):
                text = "a" * 500
                result = truncate_by_tokens(text, max_tokens=10)
        assert len(result) < len(text)

    def test_hf_tokenizer_truncation(self):
        mock_tokenizer = MagicMock()
        mock_tokenizer.encode.return_value = list(range(100))
        mock_tokenizer.decode.return_value = "truncated text"
        with patch("graphrag_app.utils.tokenizer_util.get_tokenizer", return_value=mock_tokenizer):
            result = truncate_by_tokens("long text here", max_tokens=5, tokenizer_path="some/model")
        assert result == "truncated text"
        mock_tokenizer.decode.assert_called_once()

    def test_hf_tokenizer_within_limit_returns_original(self):
        mock_tokenizer = MagicMock()
        mock_tokenizer.encode.return_value = [1, 2, 3]
        with patch("graphrag_app.utils.tokenizer_util.get_tokenizer", return_value=mock_tokenizer):
            result = truncate_by_tokens("short text", max_tokens=10, tokenizer_path="some/model")
        assert result == "short text"

    def test_tiktoken_within_limit_returns_original(self):
        result = truncate_by_tokens("hi", max_tokens=1000, tokenizer_path="cl100k_base")
        assert result == "hi"

    def test_char_estimate_within_limit_returns_original(self):
        with patch("graphrag_app.utils.tokenizer_util._get_tiktoken_encoding", return_value=None):
            with patch("graphrag_app.utils.tokenizer_util.get_tokenizer", return_value=None):
                result = truncate_by_tokens("short", max_tokens=100)
        assert result == "short"


class TestConfigureHfRuntime:
    def test_sets_hf_endpoint_env(self):
        with patch.dict(os.environ, {}, clear=False):
            _configure_hf_runtime("https://custom.endpoint.com")
            assert os.environ.get("HF_ENDPOINT") == "https://custom.endpoint.com"

    def test_sets_offline_mode_env(self):
        with patch.dict(os.environ, {}, clear=False):
            with patch("graphrag_app.utils.tokenizer_util.TOKENIZER_OFFLINE_MODE", True):
                _configure_hf_runtime("https://endpoint.com")
                assert os.environ.get("HF_HUB_OFFLINE") == "1"


class TestGetDownloadEndpoints:
    def test_returns_list_with_default_endpoint(self):
        with patch.dict(os.environ, {"HF_ENDPOINT": "", "HF_MIRROR": ""}, clear=False):
            endpoints = _get_download_endpoints()
        assert len(endpoints) >= 1
        assert all(ep.startswith("http") for ep in endpoints)

    def test_primary_endpoint_from_hf_endpoint_env(self):
        with patch.dict(os.environ, {"HF_ENDPOINT": "https://hf-mirror.com"}, clear=False):
            endpoints = _get_download_endpoints()
        assert "https://hf-mirror.com" in endpoints

    def test_no_duplicate_endpoints(self):
        endpoints = _get_download_endpoints()
        assert len(endpoints) == len(set(endpoints))

    def test_trailing_slash_removed(self):
        with patch.dict(os.environ, {"HF_ENDPOINT": "https://custom.com/"}, clear=False):
            endpoints = _get_download_endpoints()
        assert "https://custom.com" in endpoints


class TestGetTiktokenEncoding:
    def test_returns_encoding_for_cl100k_base(self):
        mock_enc = MagicMock()
        with patch("tiktoken.get_encoding", return_value=mock_enc):
            # 清除缓存确保本次调用走 tiktoken
            if hasattr(_get_tiktoken_encoding, "_cache"):
                _get_tiktoken_encoding._cache.pop("cl100k_base", None)
            enc = _get_tiktoken_encoding("cl100k_base")
        assert enc is not None

    def test_returns_none_for_invalid_encoding(self):
        enc = _get_tiktoken_encoding("nonexistent_encoding_xyz")
        assert enc is None

    def test_caches_encoding_on_second_call(self):
        mock_enc = MagicMock()
        with patch("tiktoken.get_encoding", return_value=mock_enc):
            if hasattr(_get_tiktoken_encoding, "_cache"):
                _get_tiktoken_encoding._cache.pop("cl100k_base", None)
            enc1 = _get_tiktoken_encoding("cl100k_base")
        enc2 = _get_tiktoken_encoding("cl100k_base")
        assert enc1 is enc2


class TestDownloadTokenizer:
    def test_returns_local_path_when_already_cached(self, tmp_path):
        model_dir = tmp_path / "some_model"
        model_dir.mkdir()
        (model_dir / "tokenizer_config.json").write_text("{}")
        (model_dir / "tokenizer.json").write_text("{}")

        with patch("graphrag_app.utils.tokenizer_util._resolve_local_tokenizer_dir", return_value=model_dir):
            result = download_tokenizer("some/model", force=False)

        assert result == model_dir

    def test_returns_none_in_offline_mode(self, tmp_path):
        empty_dir = tmp_path / "empty_model"

        with (
            patch("graphrag_app.utils.tokenizer_util._resolve_local_tokenizer_dir", return_value=empty_dir),
            patch("graphrag_app.utils.tokenizer_util.TOKENIZER_OFFLINE_MODE", True),
            patch("graphrag_app.utils.tokenizer_util.is_tokenizer_cached", return_value=False),
        ):
            result = download_tokenizer("some/model", force=False)

        assert result is None

    def test_returns_none_on_download_failure(self, tmp_path):
        empty_dir = tmp_path / "empty_model"

        with (
            patch("graphrag_app.utils.tokenizer_util._resolve_local_tokenizer_dir", return_value=empty_dir),
            patch("graphrag_app.utils.tokenizer_util.TOKENIZER_OFFLINE_MODE", False),
            patch("graphrag_app.utils.tokenizer_util.is_tokenizer_cached", return_value=False),
            patch("graphrag_app.utils.tokenizer_util._get_download_endpoints", return_value=["https://hf.co"]),
            patch("graphrag_app.utils.tokenizer_util._configure_hf_runtime"),
        ):
            with patch.dict("sys.modules", {"huggingface_hub": None}):
                result = download_tokenizer("nonexistent/model", force=False)

        assert result is None

    def test_cleans_empty_dir_on_failure(self, tmp_path):
        empty_dir = tmp_path / "empty_model"
        empty_dir.mkdir()

        def mock_snapshot_download(**kwargs):
            raise RuntimeError("download failed")

        mock_hub = MagicMock()
        mock_hub.snapshot_download = mock_snapshot_download

        with (
            patch("graphrag_app.utils.tokenizer_util._resolve_local_tokenizer_dir", return_value=empty_dir),
            patch("graphrag_app.utils.tokenizer_util.TOKENIZER_OFFLINE_MODE", False),
            patch("graphrag_app.utils.tokenizer_util.is_tokenizer_cached", return_value=False),
            patch("graphrag_app.utils.tokenizer_util._get_download_endpoints", return_value=["https://hf.co"]),
            patch("graphrag_app.utils.tokenizer_util._configure_hf_runtime"),
            patch.dict("sys.modules", {"huggingface_hub": mock_hub}),
        ):
            result = download_tokenizer("some/model", force=False)

        assert result is None
        assert not empty_dir.exists()


class TestGetTokenizer:
    def test_returns_none_when_not_cached(self, tmp_path):
        nonexistent = tmp_path / "no_model"
        with patch("graphrag_app.utils.tokenizer_util._resolve_local_tokenizer_dir", return_value=nonexistent):
            result = get_tokenizer("some/uncached/model")
        assert result is None

    def test_returns_cached_tokenizer_on_second_call(self, tmp_path):
        import graphrag_app.utils.tokenizer_util as tok_mod
        original_cache = tok_mod._tokenizer_cache.copy()
        tok_mod._tokenizer_cache.clear()

        try:
            nonexistent = tmp_path / "no_model"
            with patch("graphrag_app.utils.tokenizer_util._resolve_local_tokenizer_dir", return_value=nonexistent):
                result1 = get_tokenizer("uncached_model_xyz")
                result2 = get_tokenizer("uncached_model_xyz")
            assert result1 is result2
        finally:
            tok_mod._tokenizer_cache.clear()
            tok_mod._tokenizer_cache.update(original_cache)


class TestTryLoadTokenizer:
    def test_returns_none_when_local_path_not_cached(self, tmp_path):
        nonexistent = tmp_path / "no_model"
        with patch("graphrag_app.utils.tokenizer_util._resolve_local_tokenizer_dir", return_value=nonexistent):
            result = _try_load_tokenizer("some/model", True)
        assert result is None

    def test_returns_none_when_transformers_fails(self, tmp_path):
        model_dir = tmp_path / "model"
        model_dir.mkdir()
        (model_dir / "tokenizer_config.json").write_text("{}")
        (model_dir / "tokenizer.json").write_text("{}")

        with (
            patch("graphrag_app.utils.tokenizer_util._resolve_local_tokenizer_dir", return_value=model_dir),
            patch("graphrag_app.utils.tokenizer_util.is_tokenizer_cached", return_value=True),
        ):
            with patch.dict("sys.modules", {"transformers": MagicMock(
                AutoTokenizer=MagicMock(from_pretrained=MagicMock(side_effect=OSError("load failed")))
            )}):
                result = _try_load_tokenizer("some/model", True)
        assert result is None


class TestPrefetchTokenizer:
    def test_calls_download_tokenizer(self, tmp_path):
        with patch("graphrag_app.utils.tokenizer_util.download_tokenizer", return_value=tmp_path) as mock_dl:
            result = prefetch_tokenizer("some/model", force=True)
        mock_dl.assert_called_once_with("some/model", force=True)
        assert result == tmp_path

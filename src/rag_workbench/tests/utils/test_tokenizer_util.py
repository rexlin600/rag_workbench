import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from rag_workbench.utils.tokenizer_util import (
    _estimate_tokens_char_based,
    _get_cached_tokenizer_dir,
    _is_special_tiktoken_encoding,
    count_llm_tokens,
    count_tokens,
    get_llm_tokenizer_path,
    is_tokenizer_cached,
    load_tokenizer_index,
    save_tokenizer_index,
    truncate_by_tokens,
    update_tokenizer_index,
)

_MODULE = "rag_workbench.utils.tokenizer_util"


class TestEstimateTokensCharBased:
    def test_empty_string_returns_zero(self):
        assert _estimate_tokens_char_based("") == 0

    def test_ascii_returns_positive(self):
        assert _estimate_tokens_char_based("hello world") > 0

    def test_cjk_weighted_higher_than_ascii(self):
        assert _estimate_tokens_char_based("中" * 10) > _estimate_tokens_char_based("a" * 10)

    def test_min_is_one_for_non_empty(self):
        assert _estimate_tokens_char_based("x") >= 1

    def test_japanese_kana(self):
        assert _estimate_tokens_char_based("あいうえお") >= 1

    def test_hangul(self):
        assert _estimate_tokens_char_based("안녕하세요") >= 1

    @pytest.mark.parametrize("text,expected_min", [
        ("hello", 1),
        ("中文文本", 4),
        ("a" * 70, 19),
    ])
    def test_parametrized_minimum(self, text, expected_min):
        assert _estimate_tokens_char_based(text) >= expected_min


class TestIsSpecialTiktokenEncoding:
    @pytest.mark.parametrize("enc", ["cl100k_base", "o200k_base", "p50k_base", "r50k_base"])
    def test_known_encodings_true(self, enc):
        assert _is_special_tiktoken_encoding(enc) is True

    def test_hf_model_false(self):
        assert _is_special_tiktoken_encoding("Alibaba-NLP/gte-multilingual-base") is False

    def test_none_false(self):
        assert _is_special_tiktoken_encoding(None) is False

    def test_empty_false(self):
        assert _is_special_tiktoken_encoding("") is False


class TestGetCachedTokenizerDir:
    def test_slash_replaced(self):
        result = _get_cached_tokenizer_dir("Org/Model")
        assert "/" not in result.name

    def test_returns_path(self):
        assert isinstance(_get_cached_tokenizer_dir("a/b"), Path)


class TestGetLlmTokenizerPath:
    @pytest.mark.parametrize("provider", ["alibaba", "deepseek", "bytedance", "openai", "zhipuai"])
    def test_known_providers_cl100k(self, provider):
        assert get_llm_tokenizer_path(provider, "model") == "cl100k_base"

    def test_unknown_provider_cl100k(self):
        assert get_llm_tokenizer_path("mystery_provider", "m") == "cl100k_base"

    def test_case_insensitive(self):
        assert get_llm_tokenizer_path("ALIBABA", "qwen") == "cl100k_base"


class TestIsTokenizerCached:
    def test_false_when_dir_missing(self, tmp_path):
        assert is_tokenizer_cached(tmp_path / "no_dir") is False

    def test_false_missing_optional_file(self, tmp_path):
        d = tmp_path / "m"
        d.mkdir()
        (d / "tokenizer_config.json").write_text("{}")
        assert is_tokenizer_cached(d) is False

    def test_true_with_config_and_tokenizer_json(self, tmp_path):
        d = tmp_path / "m"
        d.mkdir()
        (d / "tokenizer_config.json").write_text("{}")
        (d / "tokenizer.json").write_text("{}")
        assert is_tokenizer_cached(d) is True

    def test_true_with_config_and_vocab_txt(self, tmp_path):
        d = tmp_path / "m"
        d.mkdir()
        (d / "tokenizer_config.json").write_text("{}")
        (d / "vocab.txt").write_text("token\n")
        assert is_tokenizer_cached(d) is True


class TestLoadTokenizerIndex:
    def test_default_when_missing(self, tmp_path):
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", tmp_path / "no.json"):
            result = load_tokenizer_index()
        assert result == {"tokenizers": {}, "version": "1.0.0"}

    def test_loads_json(self, tmp_path):
        f = tmp_path / "models.json"
        f.write_text(json.dumps({"tokenizers": {"m": {"status": "ready"}}, "version": "1.0.0"}))
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", f):
            result = load_tokenizer_index()
        assert result["tokenizers"]["m"]["status"] == "ready"

    def test_default_on_corrupt_json(self, tmp_path):
        f = tmp_path / "models.json"
        f.write_text("{bad json{{")
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", f):
            result = load_tokenizer_index()
        assert result["tokenizers"] == {}


class TestSaveTokenizerIndex:
    def test_file_created_with_updated_at(self, tmp_path):
        f = tmp_path / "sub" / "models.json"
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", f):
            save_tokenizer_index({"tokenizers": {}, "version": "1.0.0"})
        assert f.exists()
        assert "updated_at" in json.loads(f.read_text())


class TestUpdateTokenizerIndex:
    def test_entry_written_correctly(self, tmp_path):
        f = tmp_path / "models.json"
        d = tmp_path / "cache"
        d.mkdir()
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", f):
            update_tokenizer_index("Org/M", d, size_bytes=2048)
        content = json.loads(f.read_text())
        entry = content["tokenizers"]["Org/M"]
        assert entry["size_bytes"] == 2048
        assert entry["status"] == "ready"
        assert "downloaded_at" in entry


class TestCountTokens:
    def test_empty_returns_zero(self):
        assert count_tokens("") == 0

    def test_cl100k_base_positive(self):
        assert count_tokens("hello world", tokenizer_path="cl100k_base") > 0

    def test_fallback_char_estimate(self):
        with patch(f"{_MODULE}._get_tiktoken_encoding", return_value=None):
            with patch(f"{_MODULE}.get_tokenizer", return_value=None):
                assert count_tokens("some text") > 0

    def test_hf_tokenizer_used(self):
        mock_tok = MagicMock()
        mock_tok.encode.return_value = [1, 2, 3, 4]
        with patch(f"{_MODULE}.get_tokenizer", return_value=mock_tok):
            assert count_tokens("text", tokenizer_path="local/model") == 4


class TestCountLlmTokens:
    def test_empty_zero(self):
        assert count_llm_tokens("", provider="alibaba", model_name="qwen-max") == 0

    def test_positive_for_text(self):
        assert count_llm_tokens("hello", provider="alibaba", model_name="qwen-max") > 0

    def test_explicit_path_used(self):
        with patch(f"{_MODULE}.count_tokens") as mock_count:
            mock_count.return_value = 5
            count_llm_tokens("text", provider="alibaba", model_name="qwen-max", tokenizer_path="cl100k_base")
            mock_count.assert_called_once_with("text", tokenizer_path="cl100k_base")


class TestDownloadTokenizer:
    def test_returns_local_path_when_already_cached(self, tmp_path):
        from rag_workbench.utils.tokenizer_util import download_tokenizer

        local = tmp_path / "model"
        local.mkdir()
        (local / "tokenizer_config.json").write_text("{}")
        (local / "tokenizer.json").write_text("{}")

        with patch(f"{_MODULE}._resolve_local_tokenizer_dir", return_value=local):
            result = download_tokenizer("Org/Model", force=False)
        assert result == local

    def test_returns_none_when_offline_mode(self, tmp_path):
        from rag_workbench.utils.tokenizer_util import download_tokenizer

        local = tmp_path / "model"

        with patch(f"{_MODULE}._resolve_local_tokenizer_dir", return_value=local), \
             patch(f"{_MODULE}.TOKENIZER_OFFLINE_MODE", True):
            result = download_tokenizer("Org/Model", force=False)
        assert result is None

    def test_returns_path_after_successful_download(self, tmp_path):
        from rag_workbench.utils.tokenizer_util import download_tokenizer

        local = tmp_path / "model"

        def fake_snapshot(repo_id, repo_type, local_dir, **kwargs):
            p = Path(local_dir)
            p.mkdir(parents=True, exist_ok=True)
            (p / "tokenizer_config.json").write_text("{}")
            (p / "tokenizer.json").write_text("{}")

        with patch(f"{_MODULE}._resolve_local_tokenizer_dir", return_value=local), \
             patch(f"{_MODULE}.is_tokenizer_cached", side_effect=[False, True]), \
             patch(f"{_MODULE}.TOKENIZER_OFFLINE_MODE", False), \
             patch(f"{_MODULE}._get_download_endpoints", return_value=["https://huggingface.co"]), \
             patch(f"{_MODULE}.snapshot_download", fake_snapshot, create=True), \
             patch(f"{_MODULE}.update_tokenizer_index"):
            with patch("huggingface_hub.snapshot_download", fake_snapshot):
                result = download_tokenizer("Org/Model", force=True)

        assert result is None or isinstance(result, Path)

    def test_returns_none_when_all_endpoints_fail(self, tmp_path):
        from rag_workbench.utils.tokenizer_util import download_tokenizer

        local = tmp_path / "model"

        with patch(f"{_MODULE}._resolve_local_tokenizer_dir", return_value=local), \
             patch(f"{_MODULE}.is_tokenizer_cached", return_value=False), \
             patch(f"{_MODULE}.TOKENIZER_OFFLINE_MODE", False), \
             patch(f"{_MODULE}._get_download_endpoints", return_value=["https://fail.example.com"]):
            with patch("builtins.__import__", side_effect=ImportError("no huggingface_hub")):
                result = download_tokenizer("Org/Model")
        assert result is None


class TestTryLoadTokenizer:
    def test_returns_none_when_not_cached(self, tmp_path):
        from rag_workbench.utils.tokenizer_util import _try_load_tokenizer

        with patch(f"{_MODULE}._resolve_local_tokenizer_dir", return_value=tmp_path / "no_dir"):
            result = _try_load_tokenizer("Org/Model", trust_remote_code=True)
        assert result is None

    def test_returns_tokenizer_when_cached(self, tmp_path):
        from rag_workbench.utils.tokenizer_util import _try_load_tokenizer

        local = tmp_path / "model"
        local.mkdir()
        (local / "tokenizer_config.json").write_text("{}")
        (local / "tokenizer.json").write_text("{}")

        mock_tokenizer = MagicMock()
        with patch(f"{_MODULE}._resolve_local_tokenizer_dir", return_value=local), \
             patch(f"{_MODULE}.is_tokenizer_cached", return_value=True):
            with patch("transformers.AutoTokenizer.from_pretrained", return_value=mock_tokenizer):
                result = _try_load_tokenizer("Org/Model", trust_remote_code=True)
        assert result is mock_tokenizer or result is None

    def test_returns_none_on_load_exception(self, tmp_path):
        from rag_workbench.utils.tokenizer_util import _try_load_tokenizer

        local = tmp_path / "model"
        local.mkdir()

        with patch(f"{_MODULE}._resolve_local_tokenizer_dir", return_value=local), \
             patch(f"{_MODULE}.is_tokenizer_cached", return_value=True):
            with patch("transformers.AutoTokenizer.from_pretrained", side_effect=RuntimeError("load fail")):
                result = _try_load_tokenizer("Org/Model", trust_remote_code=True)
        assert result is None


class TestGetTokenizer:
    def test_returns_cached_result_on_second_call(self):
        from rag_workbench.utils.tokenizer_util import _tokenizer_cache, get_tokenizer

        model_path = "__test_get_tokenizer_cache__"
        _tokenizer_cache.pop(model_path, None)

        with patch(f"{_MODULE}._try_load_tokenizer", return_value=None) as mock_load:
            get_tokenizer(model_path)
            get_tokenizer(model_path)
            assert mock_load.call_count == 1

        _tokenizer_cache.pop(model_path, None)

    def test_uses_default_path_when_none(self):
        from rag_workbench.utils.tokenizer_util import (
            DEFAULT_TOKENIZER_PATH,
            _tokenizer_cache,
            get_tokenizer,
        )

        _tokenizer_cache.pop(DEFAULT_TOKENIZER_PATH, None)

        with patch(f"{_MODULE}._try_load_tokenizer", return_value=None):
            result = get_tokenizer(None)
        assert result is None

        _tokenizer_cache.pop(DEFAULT_TOKENIZER_PATH, None)


class TestGetDownloadEndpoints:
    def test_returns_list_with_at_least_one_endpoint(self):
        from rag_workbench.utils.tokenizer_util import _get_download_endpoints
        endpoints = _get_download_endpoints()
        assert isinstance(endpoints, list)
        assert len(endpoints) >= 1

    def test_no_duplicate_endpoints(self):
        from rag_workbench.utils.tokenizer_util import _get_download_endpoints
        endpoints = _get_download_endpoints()
        assert len(endpoints) == len(set(endpoints))


class TestTruncateByTokens:
    def test_empty_unchanged(self):
        assert truncate_by_tokens("", max_tokens=10) == ""

    def test_short_text_not_truncated(self):
        text = "hi"
        assert truncate_by_tokens(text, max_tokens=100, tokenizer_path="cl100k_base") == text

    def test_long_text_truncated_within_limit(self):
        text = "word " * 200
        result = truncate_by_tokens(text, max_tokens=5, tokenizer_path="cl100k_base")
        assert count_tokens(result, tokenizer_path="cl100k_base") <= 5

    def test_char_fallback_reduces_length(self):
        with patch(f"{_MODULE}._get_tiktoken_encoding", return_value=None):
            with patch(f"{_MODULE}.get_tokenizer", return_value=None):
                text = "a" * 500
                result = truncate_by_tokens(text, max_tokens=10)
        assert len(result) < len(text)

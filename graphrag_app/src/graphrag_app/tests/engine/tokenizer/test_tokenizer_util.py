import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

from graphrag_app.engine.tokenizer.tokenizer_util import (
    _estimate_tokens_char_based,
    _is_special_tiktoken_encoding,
    _get_cached_tokenizer_dir,
    get_llm_tokenizer_path,
    get_local_tokenizer_path,
    is_tokenizer_cached,
    load_tokenizer_index,
    save_tokenizer_index,
    update_tokenizer_index,
    count_tokens,
    count_llm_tokens,
    truncate_by_tokens,
)

_MODULE = "graphrag_app.engine.tokenizer.tokenizer_util"


class TestEstimateTokensCharBased:
    def test_empty_string_returns_zero(self):
        assert _estimate_tokens_char_based("") == 0

    def test_ascii_text_returns_positive(self):
        assert _estimate_tokens_char_based("hello world") > 0

    def test_cjk_text_weighted_higher(self):
        ascii_result = _estimate_tokens_char_based("a" * 10)
        cjk_result = _estimate_tokens_char_based("中" * 10)
        assert cjk_result > ascii_result

    def test_single_char_at_least_one(self):
        assert _estimate_tokens_char_based("a") >= 1

    def test_japanese_kana_counted(self):
        assert _estimate_tokens_char_based("あいう") >= 1

    def test_hangul_counted(self):
        assert _estimate_tokens_char_based("한국어") >= 1


class TestIsSpecialTiktokenEncoding:
    @pytest.mark.parametrize("encoding", ["cl100k_base", "o200k_base", "p50k_base", "r50k_base"])
    def test_known_encodings_return_true(self, encoding):
        assert _is_special_tiktoken_encoding(encoding) is True

    def test_hf_model_name_returns_false(self):
        assert _is_special_tiktoken_encoding("Alibaba-NLP/gte-multilingual-base") is False

    def test_none_returns_false(self):
        assert _is_special_tiktoken_encoding(None) is False

    def test_empty_string_returns_false(self):
        assert _is_special_tiktoken_encoding("") is False


class TestGetCachedTokenizerDir:
    def test_slash_replaced_with_underscore(self):
        result = _get_cached_tokenizer_dir("Org/Model")
        assert "/" not in result.name

    def test_returns_path_object(self):
        assert isinstance(_get_cached_tokenizer_dir("x/y"), Path)


class TestGetLlmTokenizerPath:
    @pytest.mark.parametrize("provider", ["alibaba", "deepseek", "openai", "zhipuai", "bytedance"])
    def test_known_providers_return_cl100k_base(self, provider):
        assert get_llm_tokenizer_path(provider, "any-model") == "cl100k_base"

    def test_unknown_provider_returns_cl100k_base(self):
        assert get_llm_tokenizer_path("unknown", "model") == "cl100k_base"

    def test_case_insensitive(self):
        assert get_llm_tokenizer_path("OPENAI", "gpt-4") == "cl100k_base"


class TestIsTokenizerCached:
    def test_false_when_dir_missing(self, tmp_path):
        assert is_tokenizer_cached(tmp_path / "missing") is False

    def test_false_when_only_required_file_present(self, tmp_path):
        d = tmp_path / "m"
        d.mkdir()
        (d / "tokenizer_config.json").write_text("{}")
        assert is_tokenizer_cached(d) is False

    def test_true_with_required_and_optional(self, tmp_path):
        d = tmp_path / "m"
        d.mkdir()
        (d / "tokenizer_config.json").write_text("{}")
        (d / "tokenizer.json").write_text("{}")
        assert is_tokenizer_cached(d) is True


class TestLoadTokenizerIndex:
    def test_default_when_file_missing(self, tmp_path):
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", tmp_path / "none.json"):
            result = load_tokenizer_index()
        assert result == {"tokenizers": {}, "version": "1.0.0"}

    def test_loads_valid_json(self, tmp_path):
        f = tmp_path / "models.json"
        f.write_text(json.dumps({"tokenizers": {"m": {"status": "ready"}}, "version": "1.0.0"}))
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", f):
            result = load_tokenizer_index()
        assert result["tokenizers"]["m"]["status"] == "ready"

    def test_default_on_invalid_json(self, tmp_path):
        f = tmp_path / "models.json"
        f.write_text("{{invalid}}")
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", f):
            result = load_tokenizer_index()
        assert result["tokenizers"] == {}


class TestSaveTokenizerIndex:
    def test_creates_file_with_updated_at(self, tmp_path):
        f = tmp_path / "sub" / "models.json"
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", f):
            save_tokenizer_index({"tokenizers": {}, "version": "1.0.0"})
        assert f.exists()
        assert "updated_at" in json.loads(f.read_text())


class TestUpdateTokenizerIndex:
    def test_entry_added_with_correct_fields(self, tmp_path):
        f = tmp_path / "models.json"
        d = tmp_path / "cache"
        d.mkdir()
        with patch(f"{_MODULE}.TOKENIZER_INDEX_FILE", f):
            update_tokenizer_index("Org/M", d, size_bytes=512)
        content = json.loads(f.read_text())
        assert content["tokenizers"]["Org/M"]["size_bytes"] == 512
        assert content["tokenizers"]["Org/M"]["status"] == "ready"


class TestCountTokens:
    def test_empty_string_returns_zero(self):
        assert count_tokens("") == 0

    def test_cl100k_base_returns_positive(self):
        assert count_tokens("hello world", tokenizer_path="cl100k_base") > 0

    def test_fallback_to_char_estimate(self):
        with patch(f"{_MODULE}._get_tiktoken_encoding", return_value=None):
            with patch(f"{_MODULE}.get_tokenizer", return_value=None):
                assert count_tokens("hello") > 0

    def test_hf_tokenizer_encode_called(self):
        mock_tok = MagicMock()
        mock_tok.encode.return_value = [1, 2, 3]
        with patch(f"{_MODULE}.get_tokenizer", return_value=mock_tok):
            result = count_tokens("text", tokenizer_path="some/model")
        assert result == 3


class TestCountLlmTokens:
    def test_empty_text_returns_zero(self):
        assert count_llm_tokens("", provider="alibaba", model_name="qwen-max") == 0

    def test_normal_text_returns_positive(self):
        assert count_llm_tokens("hello", provider="openai", model_name="gpt-4") > 0


class TestTruncateByTokens:
    def test_empty_string_unchanged(self):
        assert truncate_by_tokens("", max_tokens=10) == ""

    def test_short_text_not_truncated(self):
        text = "short text"
        result = truncate_by_tokens(text, max_tokens=1000, tokenizer_path="cl100k_base")
        assert result == text

    def test_long_text_within_limit_after_truncation(self):
        text = "word " * 200
        result = truncate_by_tokens(text, max_tokens=5, tokenizer_path="cl100k_base")
        assert count_tokens(result, tokenizer_path="cl100k_base") <= 5

    def test_char_fallback_truncation(self):
        with patch(f"{_MODULE}._get_tiktoken_encoding", return_value=None):
            with patch(f"{_MODULE}.get_tokenizer", return_value=None):
                text = "a" * 500
                result = truncate_by_tokens(text, max_tokens=10)
        assert len(result) < len(text)

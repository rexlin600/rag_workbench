from pathlib import Path

from rag_workbench.engine.sparse_encoder import (
    VOCAB_SIZE,
    _hash_token,
    _tokenize,
    encode_sparse_tf,
    pick_quota_terms,
)


class TestEncodeSparseBasic:
    def test_encode_returns_dict(self):
        result = encode_sparse_tf("hello world")
        assert isinstance(result, dict)

    def test_encode_non_empty_text_returns_non_empty_dict(self):
        result = encode_sparse_tf("hello world")
        assert len(result) > 0

    def test_encode_empty_string_returns_empty_dict(self):
        result = encode_sparse_tf("")
        assert result == {}

    def test_encode_none_equivalent_empty(self):
        result = encode_sparse_tf("")
        assert result == {}

    def test_encode_keys_are_integers(self):
        result = encode_sparse_tf("test text")
        for k in result.keys():
            assert isinstance(k, int)

    def test_encode_values_are_floats(self):
        result = encode_sparse_tf("test text")
        for v in result.values():
            assert isinstance(v, float)

    def test_encode_values_sum_to_one(self):
        result = encode_sparse_tf("hello world foo bar")
        total = sum(result.values())
        assert abs(total - 1.0) < 1e-9

    def test_encode_keys_within_vocab_size(self):
        result = encode_sparse_tf("hello world test encoding")
        for k in result.keys():
            assert 0 <= k < VOCAB_SIZE


class TestEncodeSparseChineseText:
    def test_encode_chinese_text_returns_non_empty(self):
        result = encode_sparse_tf("这是一段中文测试文本")
        assert len(result) > 0

    def test_encode_mixed_chinese_english_returns_non_empty(self):
        result = encode_sparse_tf("Hello 世界 World")
        assert len(result) > 0

    def test_encode_chinese_values_sum_to_one(self):
        result = encode_sparse_tf("深度学习自然语言处理")
        total = sum(result.values())
        assert abs(total - 1.0) < 1e-9

    def test_encode_long_chinese_text(self):
        text = "这是一段比较长的中文文本，用于测试稀疏编码器的性能和正确性，包含多个词语和标点符号。"
        result = encode_sparse_tf(text)
        assert len(result) > 0
        total = sum(result.values())
        assert abs(total - 1.0) < 1e-9


class TestEncodeSparsePunctuation:
    def test_punctuation_only_returns_empty(self):
        result = encode_sparse_tf("!@#$%^&*()")
        assert result == {}

    def test_mixed_punctuation_and_words(self):
        result = encode_sparse_tf("hello, world!")
        assert len(result) > 0

    def test_newlines_and_spaces(self):
        result = encode_sparse_tf("hello\nworld\t foo")
        assert len(result) > 0


class TestEncodeSparseTfNormalization:
    def test_repeated_token_increases_weight(self):
        single = encode_sparse_tf("hello world")
        repeated = encode_sparse_tf("hello hello world")

        hello_idx = _hash_token("hello")
        if hello_idx in single and hello_idx in repeated:
            assert repeated[hello_idx] > single[hello_idx]

    def test_single_token_weight_is_one(self):
        result = encode_sparse_tf("uniquetokenxyz")
        assert len(result) == 1
        assert abs(list(result.values())[0] - 1.0) < 1e-9


class TestHashToken:
    def test_hash_token_returns_int(self):
        result = _hash_token("hello")
        assert isinstance(result, int)

    def test_hash_token_within_vocab_size(self):
        for token in ["hello", "world", "test", "中文", "abc123"]:
            assert 0 <= _hash_token(token) < VOCAB_SIZE

    def test_hash_token_deterministic(self):
        assert _hash_token("hello") == _hash_token("hello")

    def test_hash_token_different_tokens_likely_different(self):
        results = {_hash_token(t) for t in ["hello", "world", "foo", "bar", "baz"]}
        assert len(results) > 1


class TestTokenize:
    def test_tokenize_returns_list(self):
        result = _tokenize("hello world")
        assert isinstance(result, list)

    def test_tokenize_lowercases_tokens(self):
        result = _tokenize("Hello World")
        for token in result:
            assert token == token.lower()

    def test_tokenize_filters_empty_and_punctuation(self):
        result = _tokenize("!!! ??? ---")
        assert result == []

    def test_tokenize_chinese_splits_words(self):
        result = _tokenize("自然语言处理")
        assert len(result) >= 1

    def test_tokenize_empty_string_returns_empty_list(self):
        result = _tokenize("")
        assert result == []


class TestVocabSize:
    def test_vocab_size_is_power_of_two(self):
        assert VOCAB_SIZE == 2 ** 20

    def test_vocab_size_is_positive(self):
        assert VOCAB_SIZE > 0


class TestPickQuotaTerms:
    """锚点只取自查询本身，不依赖集合级语料统计。"""

    def test_selects_target_query_anchors(self):
        assert pick_quota_terms(
            "韩立是如何击杀天哭的", "韩立击杀天哭的过程", 3
        ) == ["韩立", "击杀", "天哭"]

    def test_drops_low_information_and_duplicates(self):
        assert pick_quota_terms(
            "天哭 天哭 是 如何 死亡 的", "天哭 死亡 过程", 3
        ) == ["天哭", "死亡"]

    def test_prefers_terms_preserved_by_rewrite(self):
        assert pick_quota_terms(
            "罕见长词 韩立 天哭", "韩立 天哭", 2
        ) == ["韩立", "天哭"]

    def test_blank_or_disabled_returns_empty(self):
        assert pick_quota_terms("", None, 3) == []
        assert pick_quota_terms("韩立天哭", None, 0) == []

    def test_default_max_terms_is_two(self):
        assert pick_quota_terms("韩立 击杀 天哭") == ["韩立", "击杀"]


def test_runtime_source_has_no_sparse_stats_dependency():
    source_root = Path(__file__).parents[2]
    forbidden = ("SparseCorpusStats", "SparseStatsService", "sparse_stats=")
    offenders = []
    for path in source_root.rglob("*.py"):
        relative_path = path.relative_to(source_root)
        if any(part in {".venv", "tests"} for part in relative_path.parts):
            continue
        text = path.read_text(encoding="utf-8")
        if any(marker in text for marker in forbidden):
            offenders.append(relative_path.as_posix())
    assert offenders == []


class TestDashTextSparseEncoder:
    def test_document_and_query_differ_for_same_text(self):
        from rag_workbench.engine.sparse_encoder import get_dashvector_sparse_encoder

        enc = get_dashvector_sparse_encoder()
        text = "韩立是如何击杀天哭的"
        doc = enc.encode_document(text)
        qry = enc.encode_query(text)
        assert isinstance(doc, dict) and isinstance(qry, dict)
        assert len(doc) > 0 and len(qry) > 0
        assert all(isinstance(k, int) and isinstance(v, float) for k, v in doc.items())
        assert doc != qry

    def test_empty_text_returns_empty(self):
        from rag_workbench.engine.sparse_encoder import get_dashvector_sparse_encoder

        enc = get_dashvector_sparse_encoder()
        assert enc.encode_document("") == {}
        assert enc.encode_query("   ") == {}

    def test_encoder_metadata(self):
        from rag_workbench.engine.sparse_encoder import (
            DASHTEXT_ENCODER_ID,
            DASHTEXT_ENCODER_VERSION,
            get_dashvector_sparse_encoder,
        )

        enc = get_dashvector_sparse_encoder()
        assert enc.encoder_id == DASHTEXT_ENCODER_ID
        assert enc.encoder_version == DASHTEXT_ENCODER_VERSION


class TestDashTextModelCache:
    def test_uses_local_cache_without_network(self, tmp_path, monkeypatch):
        from rag_workbench.engine import sparse_encoder as se

        cache = tmp_path / "bm25_zh_default.json"
        cache.write_text('{"ok": true}', encoding="utf-8")

        calls = {"load": [], "dump": []}

        class FakeEncoder:
            def load(self, path):
                calls["load"].append(path)

            def dump(self, path):
                calls["dump"].append(path)

        monkeypatch.setattr(
            "dashtext.SparseVectorEncoder",
            lambda: FakeEncoder(),
        )
        monkeypatch.setattr(se, "dashtext_cache_path", lambda: cache)

        enc = se.load_dashtext_vector_encoder(
            source="https://example.com/should-not-fetch.json",
            cache_path=cache,
        )
        assert isinstance(enc, FakeEncoder)
        assert calls["load"] == [str(cache)]
        assert calls["dump"] == []

    def test_downloads_then_dumps_to_cache(self, tmp_path, monkeypatch):
        from rag_workbench.engine import sparse_encoder as se

        cache = tmp_path / "sparse_encoders" / "bm25_zh_default.json"
        source = "https://example.com/bm25_zh_default.json"
        calls = {"load": [], "dump": []}

        class FakeEncoder:
            def load(self, path):
                calls["load"].append(path)

            def dump(self, path):
                calls["dump"].append(path)
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_bytes(b"cached-model")

        monkeypatch.setattr(
            "dashtext.SparseVectorEncoder",
            lambda: FakeEncoder(),
        )

        enc = se.load_dashtext_vector_encoder(source=source, cache_path=cache)
        assert isinstance(enc, FakeEncoder)
        assert calls["load"] == [source]
        assert calls["dump"] == [str(cache)]
        assert cache.is_file()
        assert cache.read_bytes() == b"cached-model"

    def test_local_source_copied_into_cache(self, tmp_path, monkeypatch):
        from rag_workbench.engine import sparse_encoder as se

        source_file = tmp_path / "upstream.json"
        source_file.write_text("upstream", encoding="utf-8")
        cache = tmp_path / "cache" / "bm25_zh_default.json"
        calls = {"load": [], "dump": []}

        class FakeEncoder:
            def load(self, path):
                calls["load"].append(path)

            def dump(self, path):
                calls["dump"].append(path)
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_text("cached", encoding="utf-8")

        monkeypatch.setattr(
            "dashtext.SparseVectorEncoder",
            lambda: FakeEncoder(),
        )

        se.load_dashtext_vector_encoder(source=str(source_file), cache_path=cache)
        assert calls["load"] == [str(source_file.resolve())]
        assert calls["dump"] == [str(cache)]
        assert cache.read_text(encoding="utf-8") == "cached"

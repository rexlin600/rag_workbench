import pytest
from unittest.mock import patch


class TestSparseEncoder:
    def test_encode_empty_text_returns_empty(self):
        from graphrag_app.engine.search.sparse_encoder import encode_sparse_tf
        result = encode_sparse_tf("")
        assert result == {}

    def test_encode_text_returns_dict(self):
        from graphrag_app.engine.search.sparse_encoder import encode_sparse_tf
        result = encode_sparse_tf("hello world test")
        assert isinstance(result, dict)
        assert len(result) > 0

    def test_encode_l1_normalized(self):
        from graphrag_app.engine.search.sparse_encoder import encode_sparse_tf
        result = encode_sparse_tf("apple banana cherry")
        total = sum(result.values())
        assert abs(total - 1.0) < 1e-6

    def test_encode_values_positive(self):
        from graphrag_app.engine.search.sparse_encoder import encode_sparse_tf
        result = encode_sparse_tf("test text encoding")
        for v in result.values():
            assert v > 0.0

    def test_encode_keys_within_vocab_size(self):
        from graphrag_app.engine.search.sparse_encoder import encode_sparse_tf, VOCAB_SIZE
        result = encode_sparse_tf("test sentence")
        for k in result.keys():
            assert 0 <= k < VOCAB_SIZE

    def test_encode_chinese_text(self):
        from graphrag_app.engine.search.sparse_encoder import encode_sparse_tf
        result = encode_sparse_tf("深度学习自然语言处理")
        assert len(result) > 0
        total = sum(result.values())
        assert abs(total - 1.0) < 1e-6

    def test_encode_same_text_reproducible(self):
        from graphrag_app.engine.search.sparse_encoder import encode_sparse_tf
        r1 = encode_sparse_tf("consistent result test")
        r2 = encode_sparse_tf("consistent result test")
        assert r1 == r2

    def test_encode_punctuation_only_empty(self):
        from graphrag_app.engine.search.sparse_encoder import encode_sparse_tf
        result = encode_sparse_tf("!!! ??? ...")
        assert isinstance(result, dict)

    def test_hash_token_deterministic(self):
        from graphrag_app.engine.search.sparse_encoder import _hash_token
        h1 = _hash_token("hello")
        h2 = _hash_token("hello")
        h3 = _hash_token("world")
        assert h1 == h2
        assert h1 != h3

    def test_vocab_size_value(self):
        from graphrag_app.engine.search.sparse_encoder import VOCAB_SIZE
        assert VOCAB_SIZE == 2 ** 20

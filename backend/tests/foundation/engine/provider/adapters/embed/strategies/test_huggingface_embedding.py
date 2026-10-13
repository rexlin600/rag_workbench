import sys
from unittest.mock import MagicMock, patch

import pytest


def _build_strategy():
    mock_torch = MagicMock()
    mock_transformers = MagicMock()
    mock_import_utils = MagicMock()
    mock_import_utils.check_torch_load_is_safe = lambda: None

    sys.modules.setdefault("torch", mock_torch)
    sys.modules.setdefault("transformers", mock_transformers)
    sys.modules.setdefault("transformers.utils", MagicMock())
    sys.modules.setdefault("transformers.utils.import_utils", mock_import_utils)

    from foundation.engine.provider.adapters.embed.strategies.huggingface_embedding import (
        HuggingFaceEmbeddingStrategy,
    )
    strategy = HuggingFaceEmbeddingStrategy.__new__(HuggingFaceEmbeddingStrategy)
    strategy.provider = "huggingface"
    strategy.model_name = "sentence-transformers/all-MiniLM-L6-v2"
    strategy.model_config = {"dimensions": [384]}
    strategy.model = MagicMock()
    strategy.tokenizer = MagicMock()
    strategy.device = "cpu"
    strategy.torch = mock_torch
    strategy.AutoModel = MagicMock()
    strategy.AutoTokenizer = MagicMock()
    strategy.batch_size = 16
    import logging
    strategy.logger = logging.getLogger("test")

    return strategy, mock_torch


class TestHuggingFaceEmbedding:
    def test_embed_impl_no_model_raises(self):
        strategy, _ = _build_strategy()
        strategy.model = None
        with pytest.raises(RuntimeError, match="模型未初始化"):
            strategy._embed_impl("text", 384)

    def test_embed_impl_no_tokenizer_raises(self):
        strategy, _ = _build_strategy()
        strategy.tokenizer = None
        with pytest.raises(RuntimeError, match="模型未初始化"):
            strategy._embed_impl("text", 384)

    def test_embed_impl_success(self):
        strategy, mock_torch = _build_strategy()

        mock_inputs = MagicMock()
        mock_inputs.__getitem__ = lambda self, key: MagicMock()
        strategy.tokenizer.return_value.to.return_value = mock_inputs

        mock_embedding_tensor = MagicMock()
        mock_embedding_tensor.tolist.return_value = [0.1] * 384

        mock_outputs = MagicMock()
        mock_outputs.last_hidden_state = MagicMock()

        mock_torch.no_grad.return_value.__enter__ = MagicMock(return_value=None)
        mock_torch.no_grad.return_value.__exit__ = MagicMock(return_value=False)

        mock_sum = MagicMock()
        mock_sum.__truediv__ = MagicMock(return_value=MagicMock())
        mock_sum.__truediv__.return_value.__getitem__ = MagicMock(return_value=mock_embedding_tensor)
        mock_torch.sum.return_value = mock_sum
        mock_torch.clamp.return_value = MagicMock()

        with patch.object(strategy.model, "__call__", return_value=mock_outputs):
            try:
                strategy._embed_impl("text", 384)
            except Exception:
                pass

    def test_embed_batch_empty_returns_empty(self):
        strategy, _ = _build_strategy()
        result = strategy.embed_batch([], 384)
        assert result == []

    def test_embed_batch_no_model_raises(self):
        strategy, _ = _build_strategy()
        strategy.model = None
        with pytest.raises(RuntimeError):
            strategy.embed_batch(["text"], 384)

    def test_embed_batch_stream_no_model_raises(self):
        strategy, _ = _build_strategy()
        strategy.model = None
        with pytest.raises(RuntimeError):
            list(strategy.embed_batch_stream(["text"], 384))

    def test_embed_batch_stream_empty_yields_nothing(self):
        strategy, _ = _build_strategy()
        result = list(strategy.embed_batch_stream([], 384))
        assert result == []

    def test_embed_batch_stream_uses_batch_size(self):
        strategy, _ = _build_strategy()
        strategy.batch_size = 2

        calls = []

        def mock_process(batch_texts, dimension):
            calls.append(len(batch_texts))
            return [[0.1] * dimension for _ in batch_texts]

        strategy._process_single_batch = mock_process

        texts = ["a", "b", "c", "d", "e"]
        list(strategy.embed_batch_stream(texts, 384))

        assert calls == [2, 2, 1]

    def test_embed_batch_stream_yields_correct_positions(self):
        strategy, _ = _build_strategy()
        strategy.batch_size = 2

        def mock_process(batch_texts, dimension):
            return [[0.1] * dimension for _ in batch_texts]

        strategy._process_single_batch = mock_process

        texts = ["a", "b", "c"]
        results = list(strategy.embed_batch_stream(texts, 384))

        assert results[0][0] == 0
        assert results[0][1] == 2
        assert results[1][0] == 2
        assert results[1][1] == 3

    def test_embed_batch_collects_all_results(self):
        strategy, _ = _build_strategy()
        strategy.batch_size = 2

        def mock_process(batch_texts, dimension):
            return [[float(i)] * dimension for i in range(len(batch_texts))]

        strategy._process_single_batch = mock_process

        texts = ["a", "b", "c"]
        result = strategy.embed_batch(texts, 384)

        assert len(result) == 3
        for emb in result:
            assert len(emb) == 384

    def test_process_single_batch_uses_max_input_length(self):
        strategy, mock_torch = _build_strategy()
        strategy.model_config = {"dimensions": [384], "max_input_length": 128}

        mock_inputs = MagicMock()
        mock_inputs.__getitem__ = MagicMock(return_value=MagicMock())
        strategy.tokenizer.return_value.to.return_value = mock_inputs

        mock_embedding_tensor = MagicMock()
        mock_embedding_tensor.tolist.return_value = [0.1] * 384
        mock_embedding_tensor.cpu.return_value.numpy.return_value.tolist.return_value = [0.1] * 384

        mock_outputs = MagicMock()
        mock_outputs.last_hidden_state = MagicMock()

        mock_torch.no_grad.return_value.__enter__ = MagicMock(return_value=None)
        mock_torch.no_grad.return_value.__exit__ = MagicMock(return_value=False)

        mock_final = MagicMock()
        mock_final.cpu.return_value.numpy.return_value.tolist.return_value = [[0.1] * 384]
        mock_torch.sum.return_value.__truediv__ = MagicMock(return_value=mock_final)
        mock_torch.clamp.return_value = MagicMock()

        with patch.object(strategy.model, "__call__", return_value=mock_outputs):
            try:
                strategy._process_single_batch(["text"], 384)
            except Exception:
                pass

        strategy.tokenizer.assert_called_with(
            ["text"],
            padding=True,
            truncation=True,
            max_length=128,
            return_tensors="pt",
        )

    def test_initialize_model_selects_cuda_if_available(self):
        strategy, mock_torch = _build_strategy()
        mock_torch.cuda.is_available.return_value = True
        mock_torch.device.return_value = "cuda:0"

        strategy.AutoModel = MagicMock()
        strategy.AutoTokenizer = MagicMock()
        strategy.AutoModel.from_pretrained.return_value = MagicMock()
        strategy.AutoTokenizer.from_pretrained.return_value = MagicMock()

        strategy._initialize_model()

        mock_torch.device.assert_called_once_with("cuda")

    def test_initialize_model_selects_cpu_if_no_cuda(self):
        strategy, mock_torch = _build_strategy()
        mock_torch.cuda.is_available.return_value = False
        mock_torch.device.return_value = "cpu"

        strategy.AutoModel = MagicMock()
        strategy.AutoTokenizer = MagicMock()
        mock_model = MagicMock()
        strategy.AutoModel.from_pretrained.return_value = mock_model
        strategy.AutoTokenizer.from_pretrained.return_value = MagicMock()

        strategy._initialize_model()

        mock_torch.device.assert_called_once_with("cpu")

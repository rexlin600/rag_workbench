"""
Embedding 策略集成测试

测试不同 Embedding 策略的归一化行为
"""

import os

import numpy as np
import pytest

# 跳过需要真实 API 的测试，除非设置了环境变量
pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_INTEGRATION_TESTS"),
    reason="需要设置 RUN_INTEGRATION_TESTS=1 环境变量来运行集成测试"
)


class TestEmbeddingNormalization:
    """Embedding 策略归一化集成测试"""

    def test_huggingface_embedding_normalized(self):
        """测试 HuggingFace 嵌入是否被正确归一化

        注意：此测试需要本地安装 torch 和模型，耗时较长
        """
        pytest.importorskip("torch")

        from src.services.workflow.embedding.strategies.huggingface_embedding import (
            HuggingFaceEmbeddingStrategy,
        )

        # 使用一个小的测试模型
        strategy = HuggingFaceEmbeddingStrategy(
            provider="huggingface",
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            model_config={
                "dimensions": [384],
                "is_local": True,
                "max_input_length": 256,
                "tokenizer_path": "sentence-transformers/all-MiniLM-L6-v2"
            }
        )

        # 生成嵌入
        text = "这是一段测试文本"
        embedding = strategy.embed(text, dimension=384)

        # 验证嵌入已归一化
        norm = np.linalg.norm(embedding)
        assert abs(norm - 1.0) < 1e-4, f"向量范数={norm:.6f}，期望=1.0"

        # 验证维度
        assert len(embedding) == 384, f"向量维度={len(embedding)}，期望=384"

    def test_huggingface_batch_embedding_normalized(self):
        """测试 HuggingFace 批量嵌入是否被正确归一化"""
        pytest.importorskip("torch")

        from src.services.workflow.embedding.strategies.huggingface_embedding import (
            HuggingFaceEmbeddingStrategy,
        )

        strategy = HuggingFaceEmbeddingStrategy(
            provider="huggingface",
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            model_config={
                "dimensions": [384],
                "is_local": True,
                "max_input_length": 256,
                "tokenizer_path": "sentence-transformers/all-MiniLM-L6-v2"
            }
        )

        # 批量生成嵌入
        texts = ["测试文本1", "测试文本2", "测试文本3"]
        embeddings = strategy.embed_batch(texts, dimension=384)

        # 验证所有嵌入都已归一化
        assert len(embeddings) == 3
        for i, embedding in enumerate(embeddings):
            norm = np.linalg.norm(embedding)
            assert abs(norm - 1.0) < 1e-4, f"向量{i}范数={norm:.6f}，期望=1.0"
            assert len(embedding) == 384

    @pytest.mark.skipif(
        not os.getenv("DASHSCOPE_API_KEY"),
        reason="需要设置 DASHSCOPE_API_KEY 环境变量"
    )
    def test_alibaba_cloud_embedding_normalized(self):
        """测试阿里云嵌入是否被正确归一化"""
        from src.services.workflow.embedding.strategies.alibaba_cloud_embedding import (
            AlibabaCloudEmbeddingStrategy,
        )

        strategy = AlibabaCloudEmbeddingStrategy(
            provider="alibaba",
            model_name="text-embedding-v3",
            model_config={
                "dimensions": [1024, 768, 512],
                "is_local": False,
                "max_input_length": 2048
            }
        )

        # 生成嵌入
        text = "这是一段测试文本"
        embedding = strategy.embed(text, dimension=1024)

        # 验证嵌入已归一化（通过基类的归一化处理）
        norm = np.linalg.norm(embedding)
        assert abs(norm - 1.0) < 1e-4, f"向量范数={norm:.6f}，期望=1.0"

        # 验证维度
        assert len(embedding) == 1024

    @pytest.mark.skipif(
        not os.getenv("ZAI_API_KEY"),
        reason="需要设置 ZAI_API_KEY 环境变量"
    )
    def test_zhipuai_embedding_normalized(self):
        """测试智谱AI嵌入是否被正确归一化"""
        from src.services.workflow.embedding.strategies.zhipuai_embedding import (
            ZhipuAIEmbeddingStrategy,
        )

        strategy = ZhipuAIEmbeddingStrategy(
            provider="zhipuai",
            model_name="embedding-3",
            model_config={
                "dimensions": [1024, 768, 512],
                "is_local": False,
                "max_input_length": 8192,
                "tokenizer_path": None
            }
        )

        # 生成嵌入
        text = "这是一段测试文本"
        embedding = strategy.embed(text, dimension=1024)

        # 验证嵌入已归一化（通过基类的归一化处理）
        norm = np.linalg.norm(embedding)
        assert abs(norm - 1.0) < 1e-4, f"向量范数={norm:.6f}，期望=1.0"

        # 验证维度
        assert len(embedding) == 1024

    def test_embedding_values_valid(self):
        """测试嵌入值的有效性（无 NaN 或 Inf）"""
        pytest.importorskip("torch")

        from src.services.workflow.embedding.strategies.huggingface_embedding import (
            HuggingFaceEmbeddingStrategy,
        )

        strategy = HuggingFaceEmbeddingStrategy(
            provider="huggingface",
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            model_config={
                "dimensions": [384],
                "is_local": True,
                "max_input_length": 256,
                "tokenizer_path": "sentence-transformers/all-MiniLM-L6-v2"
            }
        )

        # 测试各种输入
        test_cases = [
            "正常中文文本",
            "Normal English text",
            "混合 Mixed 文本 Text",
            "数字 123 数字",
            "",  # 空文本
            "   ",  # 只有空格
        ]

        for text in test_cases:
            embedding = strategy.embed(text, dimension=384)

            # 验证无 NaN 或 Inf
            assert all(np.isfinite(embedding)), f"文本 '{text}' 的嵌入包含 NaN 或 Inf"

            # 验证已归一化
            norm = np.linalg.norm(embedding)
            assert abs(norm - 1.0) < 1e-4, f"文本 '{text}' 的向量未归一化，范数={norm:.6f}"

    def test_cosine_similarity_works(self):
        """测试归一化后的向量可以正确计算余弦相似度"""
        pytest.importorskip("torch")

        from src.services.workflow.embedding.strategies.huggingface_embedding import (
            HuggingFaceEmbeddingStrategy,
        )

        strategy = HuggingFaceEmbeddingStrategy(
            provider="huggingface",
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            model_config={
                "dimensions": [384],
                "is_local": True,
                "max_input_length": 256,
                "tokenizer_path": "sentence-transformers/all-MiniLM-L6-v2"
            }
        )

        # 生成两个不同文本的嵌入
        text1 = "机器学习是人工智能的一个分支"
        text2 = "机器学习是实现人工智能的重要方法"
        text3 = "今天天气很好"

        emb1 = strategy.embed(text1, dimension=384)
        emb2 = strategy.embed(text2, dimension=384)
        emb3 = strategy.embed(text3, dimension=384)

        # 计算余弦相似度（对于归一化向量，等于点积）
        sim_12 = np.dot(emb1, emb2)
        sim_13 = np.dot(emb1, emb3)

        # 相似文本的相似度应该更高
        assert sim_12 > sim_13, f"相似文本的相似度({sim_12:.4f})应该大于不相似文本({sim_13:.4f})"

        # 余弦相似度应该在 [-1, 1] 范围内
        assert -1 <= sim_12 <= 1
        assert -1 <= sim_13 <= 1


class TestEmbeddingEdgeCases:
    """边缘情况测试"""

    def test_empty_text(self):
        """测试空文本的处理"""
        pytest.importorskip("torch")

        from src.services.workflow.embedding.strategies.huggingface_embedding import (
            HuggingFaceEmbeddingStrategy,
        )

        strategy = HuggingFaceEmbeddingStrategy(
            provider="huggingface",
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            model_config={
                "dimensions": [384],
                "is_local": True,
                "max_input_length": 256,
                "tokenizer_path": "sentence-transformers/all-MiniLM-L6-v2"
            }
        )

        # 空文本应该能处理（可能会生成一个向量）
        embedding = strategy.embed("", dimension=384)

        # 验证返回了有效的嵌入
        assert len(embedding) == 384
        assert all(np.isfinite(embedding))

    def test_very_long_text(self):
        """测试超长文本的截断处理"""
        pytest.importorskip("torch")

        from src.services.workflow.embedding.strategies.huggingface_embedding import (
            HuggingFaceEmbeddingStrategy,
        )

        strategy = HuggingFaceEmbeddingStrategy(
            provider="huggingface",
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            model_config={
                "dimensions": [384],
                "is_local": True,
                "max_input_length": 50,  # 设置一个很小的限制
                "tokenizer_path": "sentence-transformers/all-MiniLM-L6-v2"
            }
        )

        # 超长文本
        long_text = "这是一个测试文本。" * 100  # 远超 50 tokens

        # 应该被截断而不是报错
        embedding = strategy.embed(long_text, dimension=384)

        # 验证返回了有效的嵌入且已归一化
        assert len(embedding) == 384
        assert all(np.isfinite(embedding))
        norm = np.linalg.norm(embedding)
        assert abs(norm - 1.0) < 1e-4


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

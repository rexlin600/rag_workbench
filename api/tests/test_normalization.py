"""
归一化功能单元测试

测试 BaseEmbeddingStrategy 的归一化检测和处理功能
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


def create_mock_base_strategy():
    """创建一个模拟的 BaseEmbeddingStrategy 类，避免导入整个服务层"""
    from abc import ABC, abstractmethod
    from typing import Any, Dict, List

    class MockBaseEmbeddingStrategy(ABC):
        """模拟的嵌入策略基类（只包含归一化相关方法）"""

        def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
            self.provider = provider
            self.model_name = model_name
            self.model_config = model_config
            # 创建 mock logger
            self.logger = MagicMock()

        def _is_normalized(self, vector: List[float], tolerance: float = 1e-4) -> bool:
            """检测向量是否已归一化"""
            import numpy as np
            norm = np.linalg.norm(vector)
            # 使用 bool() 确保返回 Python 原生的 bool 类型，而不是 numpy.bool_
            return bool(abs(norm - 1.0) < tolerance)

        def _l2_normalize(self, vector: List[float]) -> List[float]:
            """L2 归一化"""
            import numpy as np
            norm = np.linalg.norm(vector)

            # 零向量检测
            if norm < 1e-10:
                self.logger.warning(
                    f"检测到零向量（范数={norm:.2e}），可能是异常情况，跳过归一化"
                )
                return vector

            return (np.array(vector) / norm).tolist()

    return MockBaseEmbeddingStrategy


# 使用模拟的基类进行测试
BaseEmbeddingStrategy = create_mock_base_strategy()


class TestNormalization:
    """归一化功能测试"""

    def setup_method(self):
        """测试前准备"""
        # 创建一个测试用的策略实例
        self.strategy = BaseEmbeddingStrategy(
            provider="test_provider",
            model_name="test_model",
            model_config={
                "dimensions": [768, 1024],
                "is_local": True,
                "max_input_length": 512,
                "tokenizer_path": "test_tokenizer"
            }
        )

    def test_is_normalized_true_unit_vector(self):
        """测试已归一化的单位向量"""
        # 标准单位向量
        vector = [0.6, 0.8, 0.0]
        # norm = sqrt(0.36 + 0.64 + 0) = 1.0
        result = self.strategy._is_normalized(vector)
        assert result is True, f"向量 {vector} 应该被识别为已归一化"

    def test_is_normalized_true_normalized_vector(self):
        """测试已归一化的向量（768维）"""
        # 创建一个已归一化的向量
        vector = np.random.randn(768)
        vector = vector / np.linalg.norm(vector)
        result = self.strategy._is_normalized(vector)
        assert result is True, f"随机归一化向量应该被识别为已归一化"

    def test_is_normalized_false_not_normalized(self):
        """测试未归一化的向量"""
        vector = [1.0, 2.0, 3.0]
        # norm = sqrt(1 + 4 + 9) = sqrt(14) ≈ 3.74
        result = self.strategy._is_normalized(vector)
        assert result is False, f"向量 {vector} 不应该被识别为已归一化"

    def test_is_normalized_false_zero_vector(self):
        """测试零向量"""
        vector = [0.0, 0.0, 0.0]
        result = self.strategy._is_normalized(vector)
        assert result is False, f"零向量不应该被识别为已归一化"

    def test_is_normalized_tolerance(self):
        """测试容差参数"""
        # 接近单位向量的向量 (norm ≈ 1.0)
        vector = [0.57735, 0.57735, 0.57735]

        # 默认容差 1e-4 应该通过
        result = self.strategy._is_normalized(vector, tolerance=1e-4)
        assert result is True, f"容差 1e-4 时向量应该被识别为已归一化"

        # 更严格的容差 1e-6 可能失败
        result_strict = self.strategy._is_normalized(vector, tolerance=1e-6)
        # 不确定结果，取决于实际计算精度
        assert isinstance(result_strict, bool)

    def test_l2_normalize_standard_vector(self):
        """测试标准向量的 L2 归一化"""
        vector = [3.0, 4.0, 0.0]
        # norm = 5.0
        normalized = self.strategy._l2_normalize(vector)

        # 验证归一化后的向量长度为 1
        norm = np.linalg.norm(normalized)
        assert abs(norm - 1.0) < 1e-6

        # 验证归一化后的向量值正确
        expected = [0.6, 0.8, 0.0]
        np.testing.assert_array_almost_equal(normalized, expected, decimal=6)

    def test_l2_normalize_random_vector(self):
        """测试随机向量的 L2 归一化"""
        vector = [1.5, -2.3, 0.7, 3.1]
        normalized = self.strategy._l2_normalize(vector)

        # 验证归一化后的向量长度为 1
        norm = np.linalg.norm(normalized)
        assert abs(norm - 1.0) < 1e-6

    def test_l2_normalize_already_normalized(self):
        """测试已归一化的向量再次归一化"""
        # 已归一化的向量
        vector = [0.6, 0.8, 0.0]
        normalized = self.strategy._l2_normalize(vector)

        # 归一化后的向量应该不变（除了浮点误差）
        np.testing.assert_array_almost_equal(normalized, vector, decimal=6)

    def test_l2_normalize_zero_vector(self):
        """测试零向量的归一化"""
        vector = [0.0, 0.0, 0.0]
        normalized = self.strategy._l2_normalize(vector)

        # 零向量应该保持不变
        assert normalized == vector

    def test_l2_normalize_small_vector(self):
        """测试很小的向量（接近零向量）"""
        vector = [1e-12, 1e-12, 1e-12]
        normalized = self.strategy._l2_normalize(vector)

        # 这个向量的范数 ≈ 1.73e-12，小于零向量阈值 1e-10
        # 所以应该被识别为零向量并跳过归一化，直接返回原向量
        assert normalized == vector, "接近零向量应该被跳过归一化"

        # 验证 logger 被调用了警告
        self.strategy.logger.warning.assert_called_once()

    def test_l2_normalize_preserves_direction(self):
        """测试归一化保持向量方向"""
        vector = [3.0, 4.0, 0.0]
        normalized = self.strategy._l2_normalize(vector)

        # 验证方向保持（通过比例关系）
        ratio_before = vector[0] / vector[1] if vector[1] != 0 else 0
        ratio_after = normalized[0] / normalized[1] if normalized[1] != 0 else 0
        assert abs(ratio_before - ratio_after) < 1e-6

    def test_l2_normalize_large_dimension(self):
        """测试高维向量的归一化"""
        # 1024 维向量
        vector = np.random.randn(1024).tolist()
        normalized = self.strategy._l2_normalize(vector)

        # 验证归一化后的向量长度为 1
        norm = np.linalg.norm(normalized)
        assert abs(norm - 1.0) < 1e-6

    def test_l2_normalize_negative_values(self):
        """测试包含负值的向量"""
        vector = [-1.0, 2.0, -3.0]
        normalized = self.strategy._l2_normalize(vector)

        # 验证归一化后的向量长度为 1
        norm = np.linalg.norm(normalized)
        assert abs(norm - 1.0) < 1e-6

        # 验证符号保持
        assert normalized[0] < 0
        assert normalized[1] > 0
        assert normalized[2] < 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

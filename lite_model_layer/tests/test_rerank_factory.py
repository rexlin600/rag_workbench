"""
Rerank 工厂单元测试

验证场景：
- RerankStrategyFactory 供应商别名解析正确
- create() 对不支持的 provider 抛出 ValueError
- clear_cache() 清除实例缓存
- _normalize_provider() 大小写不敏感别名映射
"""

import pytest
from unittest.mock import MagicMock, patch


class TestRerankStrategyFactory:
    """测试 RerankStrategyFactory 工厂类"""

    def test_factory_import(self):
        """测试工厂类可以正常导入"""
        from lite_model_layer.providers.rerank.factory import RerankStrategyFactory
        assert RerankStrategyFactory is not None

    def test_provider_alias_normalization(self):
        """测试供应商别名映射大小写不敏感"""
        from lite_model_layer.providers.rerank.factory import RerankStrategyFactory

        # 手动设置策略，避免触发真实导入
        RerankStrategyFactory._strategies = {
            "Alibaba": MagicMock(),
            "ZhipuAI": MagicMock(),
            "Local": MagicMock(),
        }

        assert RerankStrategyFactory._normalize_provider("alibaba") == "Alibaba"
        assert RerankStrategyFactory._normalize_provider("ALIBABA") == "Alibaba"
        assert RerankStrategyFactory._normalize_provider("zhipuai") == "ZhipuAI"
        assert RerankStrategyFactory._normalize_provider("z.ai") == "ZhipuAI"
        assert RerankStrategyFactory._normalize_provider("local") == "Local"
        assert RerankStrategyFactory._normalize_provider("huggingface") == "Local"

    def test_create_raises_for_unknown_provider(self):
        """测试不支持的 provider 抛出 ValueError"""
        from lite_model_layer.providers.rerank.factory import RerankStrategyFactory

        RerankStrategyFactory._strategies = {
            "Alibaba": MagicMock(),
            "ZhipuAI": MagicMock(),
            "Local": MagicMock(),
        }

        with pytest.raises(ValueError, match="不支持的 Rerank 供应商"):
            RerankStrategyFactory.create(
                provider="unknown_provider_xyz",
                model_name="rerank-1",
                model_config={}
            )

    def test_clear_cache(self):
        """测试 clear_cache() 清除实例缓存"""
        from lite_model_layer.providers.rerank.factory import RerankStrategyFactory

        RerankStrategyFactory._instances["test_key"] = MagicMock()
        assert len(RerankStrategyFactory._instances) > 0

        RerankStrategyFactory.clear_cache()
        assert len(RerankStrategyFactory._instances) == 0

    def test_cache_key_uniqueness(self):
        """测试不同配置生成不同缓存键"""
        from lite_model_layer.providers.rerank.factory import RerankStrategyFactory

        key1 = RerankStrategyFactory._get_cache_key("Alibaba", "gte-rerank", {})
        key2 = RerankStrategyFactory._get_cache_key("ZhipuAI", "rerank-2", {})
        key3 = RerankStrategyFactory._get_cache_key("Alibaba", "gte-rerank", {"timeout": 60})

        assert key1 != key2
        assert key1 != key3


class TestRerankTypes:
    """测试 RerankResult 和 RerankResponse 数据类"""

    def test_rerank_result_creation(self):
        """测试 RerankResult 数据类创建"""
        from lite_model_layer.providers.rerank.types import RerankResult

        result = RerankResult(
            id="doc-1",
            original_rank=1,
            original_score=0.8,
            original_raw_score=0.8,
            content="测试文档内容",
            rerank_score=0.95,
            rerank_rank=1,
            score_delta=0.15,
            rank_delta=0,
        )

        assert result.id == "doc-1"
        assert result.rerank_score == 0.95
        assert result.metadata == {}
        assert result.custom_fields == {}
        assert result.provider_raw_data is None

    def test_rerank_response_creation(self):
        """测试 RerankResponse 数据类创建"""
        from lite_model_layer.providers.rerank.types import RerankResult, RerankResponse

        result = RerankResult(
            id="doc-1",
            original_rank=1,
            original_score=0.8,
            original_raw_score=0.8,
            content="测试文档",
            rerank_score=0.9,
            rerank_rank=1,
            score_delta=0.1,
            rank_delta=0,
        )
        response = RerankResponse(
            results=[result],
            total=1,
            query="测试查询",
            model_used="gte-rerank",
            execution_time=100.0,
            provider="Alibaba",
        )

        assert response.total == 1
        assert response.query == "测试查询"
        assert response.recall_count is None
        assert len(response.results) == 1

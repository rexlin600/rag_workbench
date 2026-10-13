from unittest.mock import MagicMock, patch

import pytest


def _get_factory():
    from foundation.engine.provider.vector.collection.factory import CollectionStrategyFactory
    return CollectionStrategyFactory


class TestCollectionStrategyFactory:
    def setup_method(self):
        factory = _get_factory()
        factory._strategies = None

    def test_get_strategy_milvus(self):
        with patch("foundation.utils.datahub.vector_db_env_util.build_vector_db_config", return_value={}):
            factory = _get_factory()
            factory._strategies = None

            mock_pgvector_cls = MagicMock()
            mock_dashvector_cls = MagicMock()
            mock_milvus_cls = MagicMock()
            mock_instance = MagicMock()
            mock_milvus_cls.return_value = mock_instance

            with patch(
                "foundation.engine.provider.vector.collection.strategies.milvus_standalone.MilvusStandaloneCollectionStrategy",
                mock_milvus_cls,
            ):
                factory._strategies = {
                    "Milvus": mock_milvus_cls,
                    "PostgreSQL": mock_pgvector_cls,
                    "DashVector": mock_dashvector_cls,
                }
                result = factory.get_strategy("Milvus", {"host": "localhost"})

        assert result is mock_instance

    def test_get_strategy_pgvector(self):
        with patch("foundation.utils.datahub.vector_db_env_util.build_vector_db_config", return_value={}):
            factory = _get_factory()
            mock_pgvector_cls = MagicMock()
            mock_instance = MagicMock()
            mock_pgvector_cls.return_value = mock_instance
            factory._strategies = {
                "Milvus": MagicMock(),
                "PostgreSQL": mock_pgvector_cls,
                "DashVector": MagicMock(),
            }

            result = factory.get_strategy("PostgreSQL", {"host": "localhost"})

        assert result is mock_instance

    def test_get_strategy_dashvector(self):
        with patch("foundation.utils.datahub.vector_db_env_util.build_vector_db_config", return_value={}):
            factory = _get_factory()
            mock_dv_cls = MagicMock()
            mock_instance = MagicMock()
            mock_dv_cls.return_value = mock_instance
            factory._strategies = {
                "Milvus": MagicMock(),
                "PostgreSQL": MagicMock(),
                "DashVector": mock_dv_cls,
            }

            result = factory.get_strategy("DashVector", {"api_key": "key"})

        assert result is mock_instance

    def test_get_strategy_unsupported_raises(self):
        with patch("foundation.utils.datahub.vector_db_env_util.build_vector_db_config", return_value={}):
            factory = _get_factory()
            factory._strategies = {
                "Milvus": MagicMock(),
                "PostgreSQL": MagicMock(),
                "DashVector": MagicMock(),
            }

            with pytest.raises(ValueError, match="不支持的向量数据库集合管理"):
                factory.get_strategy("UnknownDB", {})

    def test_get_strategy_merges_env_config(self):
        env_extra = {"timeout": 60}
        captured = {}

        with patch("foundation.utils.datahub.vector_db_env_util.build_vector_db_config", return_value=env_extra):
            factory = _get_factory()
            mock_cls = MagicMock()

            def capture_config(cfg):
                captured["config"] = cfg
                return MagicMock()

            mock_cls.side_effect = capture_config
            factory._strategies = {
                "Milvus": mock_cls,
                "PostgreSQL": MagicMock(),
                "DashVector": MagicMock(),
            }

            factory.get_strategy("Milvus", {"host": "myhost"})

        assert captured["config"].get("timeout") == 60
        assert captured["config"].get("host") == "myhost"

    def test_init_strategies_idempotent(self):
        factory = _get_factory()
        factory._strategies = None

        with patch(
            "foundation.engine.provider.vector.collection.strategies.pgvector.PgVectorCollectionStrategy"
        ), patch(
            "foundation.engine.provider.vector.collection.strategies.dashvector.DashVectorCollectionStrategy"
        ), patch(
            "foundation.engine.provider.vector.collection.strategies.milvus_standalone.MilvusStandaloneCollectionStrategy"
        ):
            factory._init_strategies()
            strategies_first = factory._strategies

            factory._init_strategies()
            strategies_second = factory._strategies

        assert strategies_first is strategies_second

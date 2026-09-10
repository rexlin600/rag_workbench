"""graphrag_app Mem0Service 单元测试（不依赖 mem0 实例，仅覆盖纯逻辑）。"""
from rag_workbench.rag.services.memory.mem0_service import Mem0Service


class TestHasMemoryChanges:
    """增量画像刷新的变更判定。"""

    def test_empty_or_none_returns_false(self):
        assert Mem0Service.has_memory_changes([]) is False
        assert Mem0Service.has_memory_changes(None) is False

    def test_only_none_events_returns_false(self):
        events = [{"id": "1", "memory": "x", "event": "NONE"}]
        assert Mem0Service.has_memory_changes(events) is False

    def test_add_event_returns_true(self):
        events = [{"id": "1", "memory": "用户偏好 Python", "event": "ADD"}]
        assert Mem0Service.has_memory_changes(events) is True

    def test_update_and_delete_return_true(self):
        assert Mem0Service.has_memory_changes([{"event": "UPDATE"}]) is True
        assert Mem0Service.has_memory_changes([{"event": "DELETE"}]) is True

    def test_case_insensitive(self):
        assert Mem0Service.has_memory_changes([{"event": "add"}]) is True

    def test_mixed_events_any_change_returns_true(self):
        events = [{"event": "NONE"}, {"event": "NONE"}, {"event": "ADD"}]
        assert Mem0Service.has_memory_changes(events) is True

    def test_missing_event_key_is_safe(self):
        assert Mem0Service.has_memory_changes([{"memory": "x"}]) is False


class TestResolveApiKey:
    """_resolve_api_key 的环境变量推断与读取判定。"""

    def test_resolve_with_explicit_env(self, monkeypatch):
        monkeypatch.setenv("CUSTOM_ENV_KEY", "custom_value")
        from rag_workbench.rag.services.memory.mem0_service import _resolve_api_key
        assert _resolve_api_key("CUSTOM_ENV_KEY") == "custom_value"
        assert _resolve_api_key("CUSTOM_ENV_KEY", "Alibaba") == "custom_value"

    def test_resolve_with_provider_fallback(self, monkeypatch):
        monkeypatch.setenv("DASHSCOPE_API_KEY", "dashscope_value")
        from rag_workbench.rag.services.memory.mem0_service import _resolve_api_key
        # api_key_env 为空或 None 时，根据 provider 兜底推断
        assert _resolve_api_key(None, "Alibaba") == "dashscope_value"
        assert _resolve_api_key("", "Alibaba_Cloud") == "dashscope_value"

    def test_resolve_missing_returns_none(self):
        from rag_workbench.rag.services.memory.mem0_service import _resolve_api_key
        assert _resolve_api_key(None) is None
        assert _resolve_api_key("", "unknown_provider") is None


class TestResolveVectorStore:
    """_resolve_vector_store 的内置 pgvector 映射判定。"""

    import pytest

    @pytest.mark.asyncio
    async def test_resolve_vector_store_always_returns_pgvector(self):
        from unittest.mock import AsyncMock
        session = AsyncMock()
        service = Mem0Service(session)

        # 验证任意输入最终都映射到本地 pgvector，且 collection_name 带上维度
        config = await service._resolve_vector_store(
            provider="milvus",
            vector_db_name="test_db",
            vector_db_override=None,
            dim=1536,
        )

        assert config["provider"] == "pgvector"
        assert config["config"]["collection_name"] == "graphrag_mem0_1536"
        assert config["config"]["embedding_model_dims"] == 1536
        assert "dbname" in config["config"]
        assert "user" in config["config"]
        assert "password" in config["config"]
        assert "host" in config["config"]
        assert "port" in config["config"]

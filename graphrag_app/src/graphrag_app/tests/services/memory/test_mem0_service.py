"""graphrag_app Mem0Service 单元测试（不依赖 mem0 实例，仅覆盖纯逻辑）。"""
from graphrag_app.services.memory.mem0_service import Mem0Service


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

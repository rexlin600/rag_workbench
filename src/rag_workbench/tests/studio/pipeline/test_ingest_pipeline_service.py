"""
测试文档摄入管道服务

验证场景：
- run_pipeline 正常调用：返回统计信息字典，包含 loaded/chunked/embedded/stored 键
- run_pipeline 返回 stats 字典中所有键初始值为 0（当前实现）
- IngestService 正常构造
"""

from unittest.mock import AsyncMock

import pytest


class TestIngestService:
    def test_ingest_service_instantiation(self):
        from rag_workbench.studio.services.pipeline.ingest_pipeline_service import IngestService

        mock_session = AsyncMock()
        svc = IngestService(session=mock_session)
        assert svc.session is mock_session

    @pytest.mark.asyncio
    async def test_run_pipeline_returns_stats_dict(self):
        from rag_workbench.studio.services.pipeline.ingest_pipeline_service import IngestService

        mock_session = AsyncMock()
        svc = IngestService(session=mock_session)

        stats = await svc.run_pipeline(
            collection_id=1,
            file_paths=["/tmp/test.txt"],
            loader_id="plain_text",
            chunk_strategy_code="fixed_size",
        )

        assert isinstance(stats, dict)
        assert "loaded" in stats
        assert "chunked" in stats
        assert "embedded" in stats
        assert "stored" in stats

    @pytest.mark.asyncio
    async def test_run_pipeline_stats_initial_values(self):
        from rag_workbench.studio.services.pipeline.ingest_pipeline_service import IngestService

        mock_session = AsyncMock()
        svc = IngestService(session=mock_session)

        stats = await svc.run_pipeline(
            collection_id=1,
            file_paths=[],
            loader_id="plain_text",
            chunk_strategy_code="fixed_size",
        )

        assert stats["loaded"] == 0
        assert stats["chunked"] == 0
        assert stats["embedded"] == 0
        assert stats["stored"] == 0

    @pytest.mark.asyncio
    async def test_run_pipeline_accepts_optional_params(self):
        from rag_workbench.studio.services.pipeline.ingest_pipeline_service import IngestService

        mock_session = AsyncMock()
        svc = IngestService(session=mock_session)

        stats = await svc.run_pipeline(
            collection_id=42,
            file_paths=["/a.txt", "/b.txt"],
            loader_id="plain_text",
            chunk_strategy_code="sentence_split",
            chunk_params={"chunk_size": 512},
            embed_fn=AsyncMock(),
        )

        assert isinstance(stats, dict)

"""默认知识库绑定与会话 kb_snapshot。"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag_workbench.rag.services.chat.kb_snapshot import (
    KnowledgeBaseUnavailable,
    KbSnapshotService,
    apply_snapshot_to_request,
    is_complete_snapshot,
    normalize_binding,
)


def _binding(**overrides):
    data = {
        "provider": "Milvus",
        "vector_db_name": "default",
        "collection_name": "candidate_resume",
        "embedding_config_id": 1,
        "dimension": 1024,
    }
    data.update(overrides)
    return data


def _snapshot(**overrides):
    data = {
        "qa_config_id": 3,
        "captured_at": "2026-09-09T08:00:00Z",
        "provider": "Milvus",
        "vector_db_name": "default",
        "collection_name": "candidate_resume",
        "embedding_config_id": 1,
        "embedding_provider": "Alibaba",
        "embedding_model": "text-embedding-v4",
        "dimension": 1024,
        "metric_type": "COSINE",
        "retrieve_n": 200,
        "top_k": 100,
        "similarity_threshold": 0.35,
        "enable_rerank": True,
        "rerank_provider": "Alibaba",
        "rerank_model": "gte-rerank",
        "rerank_top_n": 5,
        "rerank_threshold": 0.5,
    }
    data.update(overrides)
    return data


class TestNormalizeBinding:
    def test_empty_is_unbound(self):
        assert normalize_binding(None) is None
        assert normalize_binding({}) is None
        assert normalize_binding({
            "provider": "",
            "vector_db_name": "",
            "collection_name": "",
            "embedding_config_id": None,
            "dimension": None,
        }) is None

    def test_partial_raises(self):
        with pytest.raises(ValueError, match="不完整"):
            normalize_binding({"provider": "Milvus", "vector_db_name": "default"})

    def test_complete_normalized(self):
        result = normalize_binding(_binding(dimension="1024"))
        assert result["dimension"] == 1024
        assert result["embedding_config_id"] == 1


class TestApplySnapshot:
    def test_request_collection_is_overwritten(self):
        request = SimpleNamespace(
            provider="Other",
            vector_db_name="other",
            collection_name="hacked",
            embedding_provider="X",
            embedding_model="y",
            dimension=8,
            metric_type="L2",
            top_k=3,
            recall_top_k=10,
            threshold=0.1,
            rerank_provider="Z",
            rerank_model="z",
            rerank_top_n=1,
            rerank_threshold=0.2,
        )
        apply_snapshot_to_request(request, _snapshot())
        assert request.collection_name == "candidate_resume"
        assert request.provider == "Milvus"
        assert request.embedding_model == "text-embedding-v4"
        assert request.top_k == 3
        assert request.recall_top_k == 10
        assert request.rerank_model == "z"
        assert request.threshold == 0.1

    def test_request_retrieval_strategy_is_not_frozen(self):
        """旧快照里即便带 N/K/Rerank，也不能覆盖当次请求的检索策略。"""
        request = SimpleNamespace(
            provider="Other",
            vector_db_name="other",
            collection_name="hacked",
            embedding_provider="X",
            embedding_model="y",
            dimension=8,
            metric_type="L2",
            top_k=3,
            recall_top_k=10,
            threshold=0.1,
            rerank_provider="Z",
            rerank_model="z",
            rerank_top_n=1,
            rerank_threshold=0.2,
        )
        apply_snapshot_to_request(request, _snapshot(enable_rerank=False, top_k=100, retrieve_n=200))
        assert request.collection_name == "candidate_resume"
        assert request.top_k == 3
        assert request.recall_top_k == 10
        assert request.rerank_provider == "Z"
        assert request.rerank_model == "z"


class TestValidateBinding:
    async def test_dimension_mismatch_rejected(self):
        session = AsyncMock()
        svc = KbSnapshotService(session)
        metadata = {"embedding_models": {"primary": {"dimension": 768}}}
        embedding = SimpleNamespace(deleted_flag=False, is_enabled=True, dimensions=[1024])

        with patch(
            "rag_workbench.rag.services.chat.kb_snapshot.VectorDatabaseCRUDService"
        ) as mock_vdb, patch(
            "rag_workbench.rag.services.chat.kb_snapshot.CollectionMetadataService"
        ) as mock_col, patch(
            "rag_workbench.rag.services.chat.kb_snapshot.EmbeddingConfigCRUDService"
        ) as mock_emb, patch.object(
            svc, "_get_live_collection", new=AsyncMock(return_value=SimpleNamespace(dimension=768, metric_type="COSINE"))
        ):
            mock_vdb.return_value.get_by_provider_and_name = AsyncMock(
                return_value=SimpleNamespace(enable=True)
            )
            mock_col.return_value.get_collection_metadata = AsyncMock(return_value=metadata)
            mock_emb.return_value.get_by_id = AsyncMock(return_value=embedding)
            with pytest.raises(ValueError, match="维度不一致"):
                await svc.validate_binding(_binding())

    async def test_missing_collection_raises_unavailable(self):
        session = AsyncMock()
        svc = KbSnapshotService(session)
        with patch(
            "rag_workbench.rag.services.chat.kb_snapshot.VectorDatabaseCRUDService"
        ) as mock_vdb, patch.object(
            svc, "_get_live_collection", new=AsyncMock(return_value=None)
        ):
            mock_vdb.return_value.get_by_provider_and_name = AsyncMock(
                return_value=SimpleNamespace(enable=True)
            )
            with pytest.raises(KnowledgeBaseUnavailable, match="集合 candidate_resume 不存在"):
                await svc.validate_binding(_binding())

    async def test_live_collection_without_metadata_is_valid(self):
        session = AsyncMock()
        svc = KbSnapshotService(session)
        embedding = SimpleNamespace(
            deleted_flag=False, is_enabled=True, dimensions=[1024],
        )
        with patch(
            "rag_workbench.rag.services.chat.kb_snapshot.VectorDatabaseCRUDService"
        ) as mock_vdb, patch(
            "rag_workbench.rag.services.chat.kb_snapshot.CollectionMetadataService"
        ) as mock_col, patch(
            "rag_workbench.rag.services.chat.kb_snapshot.EmbeddingConfigCRUDService"
        ) as mock_emb, patch.object(
            svc, "_get_live_collection", new=AsyncMock(return_value=SimpleNamespace(dimension=1024, metric_type="COSINE"))
        ):
            mock_vdb.return_value.get_by_provider_and_name = AsyncMock(
                return_value=SimpleNamespace(enable=True)
            )
            mock_col.return_value.get_collection_metadata = AsyncMock(return_value=None)
            mock_emb.return_value.get_by_id = AsyncMock(return_value=embedding)
            result = await svc.validate_binding(_binding())
        assert result["collection_name"] == "candidate_resume"


class TestEnsureSessionSnapshot:
    async def test_existing_snapshot_unchanged_when_defaults_change(self):
        session = AsyncMock()
        svc = KbSnapshotService(session)
        frozen = _snapshot()
        chat_session = SimpleNamespace(
            id=9,
            metadata_json={"kb_snapshot": frozen, "title_source": "manual"},
        )

        with patch.object(
            svc,
            "build_snapshot_from_active_config",
            new=AsyncMock(return_value=_snapshot(collection_name="newer")),
        ):
            result = await svc.ensure_session_snapshot(chat_session)

        assert result["collection_name"] == "candidate_resume"
        assert chat_session.metadata_json["title_source"] == "manual"

    async def test_legacy_kb_config_upgrades_without_picking_another_collection(self):
        session = AsyncMock()
        svc = KbSnapshotService(session)
        chat_session = SimpleNamespace(
            id=9,
            metadata_json={
                "kb_config": {
                    "provider": "Milvus",
                    "vector_db_name": "default",
                    "collection_name": "gone_collection",
                    "embedding_provider": "Alibaba",
                    "embedding_model": "text-embedding-v4",
                    "dimension": 1024,
                    "recall_top_k": 80,
                    "top_k": 12,
                },
                "title_source": "auto_generated",
            },
        )

        with patch.object(
            svc, "_upgrade_kb_config", new=AsyncMock(return_value=_snapshot(collection_name="gone_collection"))
        ), patch.object(svc, "_persist_snapshot", new=AsyncMock()) as persist:
            result = await svc.ensure_session_snapshot(chat_session)

        assert result["collection_name"] == "gone_collection"
        persist.assert_awaited()

    async def test_apply_for_qa_raises_when_collection_missing(self):
        session = AsyncMock()
        svc = KbSnapshotService(session)
        request = SimpleNamespace(collection_name="hacked", session_id=1)
        chat_session = SimpleNamespace(id=1, metadata_json={"kb_snapshot": _snapshot()})

        with patch.object(svc, "_load_session", new=AsyncMock(return_value=chat_session)), patch.object(
            svc, "ensure_session_snapshot", new=AsyncMock(return_value=_snapshot())
        ), patch.object(
            svc,
            "validate_snapshot_live",
            new=AsyncMock(side_effect=KnowledgeBaseUnavailable("集合 candidate_resume 不存在")),
        ):
            with pytest.raises(KnowledgeBaseUnavailable, match="集合 candidate_resume 不存在"):
                await svc.apply_for_qa(1, request)
        assert request.collection_name == "hacked"

    def test_complete_snapshot_requires_resolved_model_names(self):
        assert is_complete_snapshot(_snapshot()) is True
        assert is_complete_snapshot({"provider": "Milvus", "collection_name": "x"}) is False


class TestQAConfigKnowledgeBaseSave:
    async def test_update_config_rejects_dimension_mismatch(self):
        from rag_workbench.rag.services.configuration.qa_config_defaults_service import (
            QAConfigDefaultsService,
        )

        db = AsyncMock()
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        db.rollback = AsyncMock()
        service = QAConfigDefaultsService(db)
        qa_cfg = MagicMock()
        qa_cfg.answer_llm_config = {"llm_config_id": 1, "prompt_template_mode": "system"}
        qa_cfg.retrieval_config = {
            "retrieve_n": 100, "top_k": 10, "similarity_threshold": 0.0,
            "enable_rerank": False, "rerank_top_n": 5, "rerank_threshold": 0.0,
            "enable_hybrid_search": False, "hybrid_fallback_strategy": "dense_only",
        }
        qa_cfg.memory_config = {"enabled": True, "related_top_n": 3, "scan_limit_turns": 3}
        qa_cfg.fast_llm_config = {}
        qa_cfg.rewrite_scene = {"enabled": True, "llm_config_id": 4, "llm_parameters": {}}
        qa_cfg.knowledge_base = None
        qa_cfg.name = "默认配置"
        qa_cfg.description = None
        qa_cfg.is_active = True

        result = MagicMock()
        result.scalar_one_or_none.return_value = qa_cfg
        db.execute = AsyncMock(return_value=result)

        with patch.object(service, "_validate_refs", new=AsyncMock()), patch.object(
            service,
            "_normalize_knowledge_base",
            new=AsyncMock(side_effect=ValueError("维度不一致：集合为 768，绑定为 1024")),
        ):
            with pytest.raises(ValueError, match="维度不一致"):
                await service.update_config({"knowledge_base": _binding()})

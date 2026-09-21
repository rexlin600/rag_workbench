"""RAG chat smoke: 问答服务可导入、可实例化。"""

from unittest.mock import AsyncMock, MagicMock

from rag_workbench.rag.services.chat.qa_service import DocumentQAService


def test_qa_service_instantiates():
    session = AsyncMock()
    session.add = MagicMock()
    assert DocumentQAService(session)

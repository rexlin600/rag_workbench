"""RAG chat smoke: 会话与问答服务可导入、可实例化。"""

from unittest.mock import AsyncMock, MagicMock

from rag_workbench.rag.services.chat.chat_service import ChatService
from rag_workbench.rag.services.chat.qa_service import DocumentQAService


def test_chat_and_qa_services_instantiate():
    session = AsyncMock()
    session.add = MagicMock()
    assert ChatService(session)
    assert DocumentQAService(session)

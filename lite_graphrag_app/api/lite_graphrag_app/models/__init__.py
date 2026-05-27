"""
lite_graph_rag_app 数据库模型
"""

from lite_graphrag_app.models.chat_session import ChatSession
from lite_graphrag_app.models.knowledge_base import KnowledgeBase
from lite_graphrag_app.models.message import Message
from lite_graphrag_app.models.message_retrieval_detail import MessageRetrievalDetail
from lite_graphrag_app.models.prompt_template import PromptTemplate, PromptTemplateBase
from lite_graphrag_app.models.qa_config_defaults import QAConfigDefaults, QAConfigDefaultsBase
import lite_graphrag_app.models.platform  # noqa: F401 — 注册 platform schema ORM 表

__all__ = [
    "ChatSession",
    "KnowledgeBase",
    "Message",
    "MessageRetrievalDetail",
    "PromptTemplate",
    "PromptTemplateBase",
    "QAConfigDefaults",
    "QAConfigDefaultsBase",
]

"""
lite_graph_rag_app 数据库模型
"""

from models.chat_session import ChatSession
from models.knowledge_base import KnowledgeBase
from models.message import Message
from models.message_retrieval_detail import MessageRetrievalDetail
from models.prompt_template import PromptTemplate, PromptTemplateBase
from models.qa_config_defaults import QAConfigDefaults, QAConfigDefaultsBase
import models.platform  # noqa: F401 — 注册 platform schema ORM 表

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

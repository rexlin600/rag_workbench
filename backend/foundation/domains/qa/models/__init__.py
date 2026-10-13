"""问答领域：问答配置、检索与生成编排契约、会话与消息、问答模版。（本包聚合全部 ORM 模型，供建表注册）"""

from foundation.domains.qa.models.chat_session import ChatMessage, ChatSession
from foundation.domains.qa.models.qa_config_defaults import (
    QAConfigDefaults,
    QAConfigDefaultsBase,
)
from foundation.domains.qa.models.qa_preset import QaPreset

__all__ = [
    'ChatMessage', 'ChatSession',
    'QAConfigDefaults', 'QAConfigDefaultsBase',
    'QaPreset',
]

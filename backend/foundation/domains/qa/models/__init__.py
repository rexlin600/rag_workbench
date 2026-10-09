"""问答领域：问答配置、检索与生成编排契约。（本包聚合全部 ORM 模型，供建表注册）"""

from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults, QAConfigDefaultsBase

__all__ = [
    'QAConfigDefaults', 'QAConfigDefaultsBase',
]

"""能力适配器层：llm（chat）/ embed / rerank 三类模型适配器。

每个能力子包内含 工厂（factory）+ 策略基类（base）+ 厂商策略实现
（strategies）；chat 能力另含 runnable 门面与类型。业务层不经本包直接
调用厂商 SDK，统一走 ``foundation.engine.core.registry`` 或本层工厂。
"""

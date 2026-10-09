"""评测领域：评测集与评测 run。（本包聚合全部 ORM 模型，供建表注册）"""

from foundation.domains.eval.models.eval_run import EvalRun, EvalRunItem
from foundation.domains.eval.models.eval_set import EvalSet, EvalSetItem

__all__ = [
    'EvalRun', 'EvalRunItem',
    'EvalSet', 'EvalSetItem',
]

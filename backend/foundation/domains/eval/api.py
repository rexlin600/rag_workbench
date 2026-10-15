"""eval 域门面（跨域与 server 访问本域的唯一入口）。

架构约定（tests/architecture 强制）：域间互引与 server 只准 import
``foundation.domains.eval.api`` + ``foundation.contracts``；本模块聚合：

- 公开操作：服务公开方法的一行委托门面（``eval_api.xxx(db, ...)``，签名等价）；
- 契约视图：server 路由签名所需的 schema / 模型 / 异常 / 常量再导出；
- 事件接线：``register_event_handlers(bus)``（订阅关系见 ``eval.events``）。

本域 services 的既有实现不变；新增跨域操作先在这里挂门面再使用。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.eval.models.eval_run import EvalRun  # noqa: F401
from foundation.domains.eval.models.eval_run import EvalRunItem  # noqa: F401
from foundation.domains.eval.schemas.eval_run_schema import (  # noqa: F401
    EvalRunCreateReq,
)
from foundation.domains.eval.schemas.eval_set_schema import (  # noqa: F401
    BulkAddItemsReq,
    EvalSetCreateReq,
)
from foundation.domains.eval.services.eval_run_service import (
    EvalJudgeNotConfiguredError,  # noqa: F401
    EvalRunNotCancelableError,  # noqa: F401
    EvalRunNotRetryableError,  # noqa: F401
    EvalRunWithMeta,  # noqa: F401
    build_sample_config,
    resolve_judge_config,
)
from foundation.domains.eval.services.eval_run_service import EvalRunService
from foundation.domains.eval.services.eval_set_service import EvalSetService
from foundation.domains.eval.events import register_event_handlers  # noqa: F401

# ─── 评测运行（/eval/runs）──────────────────────────────────────────────────


async def list_runs_page(
    db: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 20,
    retrieval_mode: Any | None = None,
    eval_set_id: int | None = None,
) -> tuple[list[Any], int]:
    """分页列表（D9 评测任务页数据源）。"""
    return await EvalRunService(db).list_runs_page(
        page=page,
        page_size=page_size,
        retrieval_mode=retrieval_mode,
        eval_set_id=eval_set_id,
    )


async def create_run(db: AsyncSession, **kwargs: Any) -> EvalRun:
    """创建评测运行（只落库 pending，由独立 eval worker 认领执行）。"""
    return await EvalRunService(db).create_run(**kwargs)


async def get_run(db: AsyncSession, run_id: int) -> EvalRun | None:
    return await EvalRunService(db).get_run(run_id)


async def get_run_with_meta(db: AsyncSession, run_id: int) -> EvalRunWithMeta | None:
    """详情含 judge_model 展示名与归档检索快照。"""
    return await EvalRunService(db).get_run_with_meta(run_id)


async def get_run_items(
    db: AsyncSession,
    *,
    run_id: int,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    order_by: list[Any] | None = None,
) -> tuple[list[Any], int]:
    """逐题评测结果分页（order_by：路由层白名单排序表达式）。"""
    return await EvalRunService(db).get_run_items(
        run_id=run_id, page=page, page_size=page_size, status=status, order_by=order_by
    )


async def get_run_item(
    db: AsyncSession, run_id: int, item_id: int
) -> Any | None:
    """单题详情（含 retrieved_contexts，逐题弹窗展开命中分块时按需拉取）。"""
    return await EvalRunService(db).get_run_item(run_id, item_id)


async def delete_run(db: AsyncSession, run_id: int) -> bool:
    """软删评测运行。"""
    return await EvalRunService(db).delete_run(run_id)


async def retry_run(db: AsyncSession, run_id: int) -> EvalRun | None:
    """复用同一条 run 记录重跑（清空答案与分数，保留题目明细）。"""
    return await EvalRunService(db).retry_run(run_id)


async def cancel_run(db: AsyncSession, run_id: int) -> EvalRun | None:
    """取消评测运行（pending 立即 canceled；running 置 cancel_requested 由 worker 落终态）。"""
    return await EvalRunService(db).cancel_run(run_id)


async def list_runs(db: AsyncSession, eval_set_id: int | None = None) -> list[EvalRun]:
    return await EvalRunService(db).list_runs(eval_set_id=eval_set_id)


async def resolve_judge(db: AsyncSession) -> tuple[int, dict[str, Any], int]:
    """Judge 配置收口（问答编排 → 工具配置 → 评测 LLM）。"""
    return await resolve_judge_config(db)


def sample_config(method: str = "random", size: int = 10) -> dict[str, Any]:
    return build_sample_config(method, size)


# ─── 评测题集（/eval/sets）──────────────────────────────────────────────────


async def list_sets(db: AsyncSession) -> list[Any]:
    return await EvalSetService(db).list_sets()


async def get_set(db: AsyncSession, set_id: int) -> Any | None:
    return await EvalSetService(db).get_set(set_id)


async def create_set(
    db: AsyncSession, name: str, description: str | None = None
) -> Any:
    return await EvalSetService(db).create_set(name=name, description=description)


async def upload_set(
    db: AsyncSession,
    *,
    name: str,
    rows: list[dict[str, Any]],
    description: str | None = None,
) -> Any:
    """文件导入建集（同名覆盖，行为同旧 upload）。"""
    return await EvalSetService(db).upload_set(
        name=name, description=description, rows=rows
    )


async def delete_set(db: AsyncSession, set_id: int) -> bool:
    return await EvalSetService(db).delete_set(set_id)


async def list_set_items(
    db: AsyncSession,
    *,
    set_id: int,
    page: int = 1,
    page_size: int = 20,
    status: str = "all",
) -> tuple[list[Any], int]:
    return await EvalSetService(db).list_items(
        set_id=set_id, page=page, page_size=page_size, status=status
    )


async def bulk_add_items(
    db: AsyncSession, *, set_id: int, items: list[dict[str, Any]]
) -> int:
    return await EvalSetService(db).bulk_add_items(set_id=set_id, items=items)


async def delete_item_in_set(db: AsyncSession, set_id: int, item_id: int) -> bool:
    return await EvalSetService(db).delete_item_in_set(set_id, item_id)


def parse_set_file(file_bytes: bytes, filename: str) -> list[dict[str, Any]]:
    """题集导入文件解析（xlsx/xls/csv/jsonl）。"""
    return EvalSetService._parse_file(file_bytes, filename)


def build_set_template_xlsx() -> bytes:
    """题集导入模板（xlsx，中文表头）。"""
    return EvalSetService.build_template_xlsx()


# 门面对象：模块自身（消费方 ``eval_api.xxx`` 属性访问与模块函数同源，避免重复维护清单）
import sys as _sys

eval_api = _sys.modules[__name__]

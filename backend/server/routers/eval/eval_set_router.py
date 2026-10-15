"""评测题集路由（eval 域 · 目标契约路径 /eval/sets，7 操作）。

行为来源：``server/routers_legacy/eval/eval_set_router.py``（校验、同名覆盖、
软删、item_count 维护全部保留），差异点按目标契约 ``openapi-draft.json``：

- ``POST /eval/sets`` 合并旧 create + upload 两个端点为双内容类型
  （application/json 建集 / multipart 导入文件建集，orval 生成两个函数）；
- ``POST /eval/sets/{set_id}/items`` 合并旧 bulk + upload 为双内容类型；
- 删除操作成功返回 204 无响应体；错误统一走 ``server/bootstrap/errors.py``；
- 题集/题目列表改为统一分页信封（items/total/page/size）。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from foundation.domains.eval import api as eval_api
from foundation.domains.eval.api import (
    BulkAddItemsReq,
    EvalSetCreateReq,
)
from foundation.infra.database import get_session
from server.routers.eval.schemas import (
    ERROR_RESPONSES,
    EvalItemsImportResult,
    EvalSetItemView,
    EvalSetView,
    eval_set_item_view,
    eval_set_view,
    json_payload,
    validation_detail,
)
from server.bootstrap.errors import invalid_request, not_found
from server.web.pagination import Page, PaginationParams, pagination_deps

router = APIRouter(prefix="/eval/sets", tags=["eval"])

# 列表排序白名单（集合数量级小，服务层全量返回后内存排序）
_SET_SORT_FIELDS = ("created_at", "name", "id")

# 导入文件格式：xlsx/xls/csv（旧口径）+ jsonl/ndjson/json（新契约 CSV/JSONL 口径）
_UPLOAD_SUFFIXES = (".xlsx", ".xls", ".csv", ".jsonl", ".ndjson", ".json")
_MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def _sort_rows(rows: list[Any], sort_specs: list[Any]) -> list[Any]:
    """按排序规格做多键稳定排序（None 值升序排最后）。"""
    result = list(rows)
    for spec in reversed(sort_specs):
        result = sorted(
            result,
            key=lambda row, f=spec.field: (
                getattr(row, f, None) is None,
                getattr(row, f, None),
            ),
            reverse=spec.descending,
        )
    return result


async def _parse_upload_rows(file: UploadFile) -> list[dict[str, Any]]:
    """校验并解析导入文件（后缀/大小/内容），失败抛统一 422。"""
    if not file.filename:
        raise invalid_request("文件名不能为空")
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower()
    if suffix not in _UPLOAD_SUFFIXES:
        raise invalid_request(
            f"仅支持 {' / '.join(_UPLOAD_SUFFIXES)} 格式文件",
        )
    file_bytes = await file.read()
    if len(file_bytes) > _MAX_UPLOAD_BYTES:
        raise invalid_request("文件大小不能超过 10 MB")
    try:
        return eval_api.parse_set_file(file_bytes, file.filename)
    except Exception as exc:
        raise invalid_request(f"文件解析失败：{exc}") from exc


@router.get(
    "/template",
    operation_id="downloadEvalSetTemplate",
    responses=ERROR_RESPONSES,
    summary="下载题集模板（xlsx，中文表头）",
)
async def download_eval_set_template() -> Response:
    """题集导入模板（含示例行）；沿用旧实现的 openpyxl 生成逻辑。"""
    return Response(
        content=eval_api.build_set_template_xlsx(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="eval_set_template.xlsx"'},
    )


@router.get(
    "",
    operation_id="listEvalSets",
    response_model=Page[EvalSetView],
    responses=ERROR_RESPONSES,
    summary="评测题集列表",
)
async def list_eval_sets(
    paging: PaginationParams = Depends(pagination_deps(list(_SET_SORT_FIELDS))),
    session: AsyncSession = Depends(get_session),
) -> Page[EvalSetView]:
    rows = await eval_api.list_sets(session)
    rows = _sort_rows(rows, paging.sort_specs)
    total = len(rows)
    page_rows = rows[paging.offset : paging.offset + paging.size]
    return Page.build([eval_set_view(r) for r in page_rows], total, paging)


@router.post(
    "",
    operation_id="createEvalSet",
    response_model=EvalSetView,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
    summary="创建或导入评测题集",
)
async def create_eval_set(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> EvalSetView:
    """双内容类型：JSON 建空集 / multipart 文件导入（同名覆盖，行为同旧 upload）。"""
    content_type = (request.headers.get("content-type") or "").lower()
    if content_type.startswith("multipart/form-data"):
        es = await _create_set_from_upload(request, session)
    else:
        es = await _create_set_from_json(request, session)
    return eval_set_view(es)


async def _create_set_from_json(request: Request, session: AsyncSession):
    payload = await json_payload(request)
    try:
        data = EvalSetCreateReq.model_validate(payload)
    except ValidationError as exc:
        raise invalid_request(
            "创建评测集参数非法", detail=validation_detail(exc)
        ) from exc
    return await eval_api.create_set(session, name=data.name, description=data.description)


async def _create_set_from_upload(request: Request, session: AsyncSession):
    form = await request.form()
    file = form.get("file")
    name = str(form.get("name") or "").strip()
    description = form.get("description")
    if not isinstance(file, UploadFile):
        raise invalid_request("导入评测集必须提供 file 文件字段")
    if not name:
        raise invalid_request("导入评测集必须提供 name 表单字段（同名则覆盖）")
    if len(name) > 128:
        raise invalid_request("数据集名称长度不能超过 128 字符")
    rows = await _parse_upload_rows(file)
    description_text = str(description).strip() if description else ""
    es, _added, _overwritten = await eval_api.upload_set(
        session,
        name=name,
        description=description_text or None,
        rows=rows,
    )
    return es


@router.delete(
    "/{set_id}",
    operation_id="deleteEvalSet",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ERROR_RESPONSES,
    summary="删除评测题集",
)
async def delete_eval_set(
    set_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
) -> None:
    """软删评测集（沿用旧口径：不级联软删题目行，item_count 随集合一起隐藏）。"""
    if not await eval_api.delete_set(session, set_id):
        raise not_found("评测集", set_id)


@router.get(
    "/{set_id}/items",
    operation_id="listEvalSetItems",
    response_model=Page[EvalSetItemView],
    responses=ERROR_RESPONSES,
    summary="评测题目列表",
)
async def list_eval_set_items(
    set_id: int = Path(ge=1),
    status_query: str = Query(
        "all",
        alias="status",
        pattern="^(all|valid|invalid)$",
        description="题目状态筛选：all 全部 / valid 有效 / invalid 无效（无效题在运行评测时跳过）",
    ),
    paging: PaginationParams = Depends(pagination_deps()),
    session: AsyncSession = Depends(get_session),
) -> Page[EvalSetItemView]:
    if not await eval_api.get_set(session, set_id):
        raise not_found("评测集", set_id)
    rows, total = await eval_api.list_set_items(
        session, set_id=set_id, page=paging.page, page_size=paging.size,
        status=status_query,
    )
    return Page.build([eval_set_item_view(r) for r in rows], total, paging)


@router.post(
    "/{set_id}/items",
    operation_id="addEvalSetItems",
    response_model=EvalItemsImportResult,
    responses=ERROR_RESPONSES,
    summary="添加或导入评测题目",
)
async def add_eval_set_items(
    request: Request,
    set_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
) -> EvalItemsImportResult:
    """双内容类型：JSON 批量添加 / multipart 文件导入（xlsx/xls/csv/jsonl）。"""
    if not await eval_api.get_set(session, set_id):
        raise not_found("评测集", set_id)

    content_type = (request.headers.get("content-type") or "").lower()
    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise invalid_request("导入题目必须提供 file 文件字段")
        rows = await _parse_upload_rows(file)
        added = await eval_api.bulk_add_items(session, set_id=set_id, items=rows)
    else:
        payload = await json_payload(request)
        try:
            data = BulkAddItemsReq.model_validate(payload)
        except ValidationError as exc:
            raise invalid_request(
                "批量导入评测题目参数非法", detail=validation_detail(exc)
            ) from exc
        added = await eval_api.bulk_add_items(
            session, set_id=set_id, items=[i.model_dump() for i in data.items]
        )
    return EvalItemsImportResult(added=added)


@router.delete(
    "/{set_id}/items/{item_id}",
    operation_id="deleteEvalSetItem",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ERROR_RESPONSES,
    summary="删除评测题目",
)
async def delete_eval_set_item(
    set_id: int = Path(ge=1),
    item_id: int = Path(ge=1),
    session: AsyncSession = Depends(get_session),
) -> None:
    """软删题目并同步扣减集合 item_count；题目不属于该集合视为不存在。"""
    if not await eval_api.delete_item_in_set(session, set_id, item_id):
        raise not_found("评测题目", item_id)

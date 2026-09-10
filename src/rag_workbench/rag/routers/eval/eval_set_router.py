"""评测集路由"""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session
from rag_workbench.schemas.eval.eval_set_schema import (
    BulkAddItemsReq,
    EvalSetCreateReq,
    EvalSetResp,
    PaginatedItemsResp,
    UpdateItemDocsReq,
)
from rag_workbench.rag.services.eval.eval_set_service import EvalSetService

router = APIRouter(prefix="/eval/sets", tags=["评测集管理"])


@router.get("/template", summary="下载数据集模版（xlsx，中文表头）")
async def download_template():
    xlsx_bytes = EvalSetService.build_template_xlsx()
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="eval_set_template.xlsx"'},
    )


@router.get("", summary="评测集列表", response_model=List[EvalSetResp])
async def list_eval_sets(session: AsyncSession = Depends(get_session)):
    svc = EvalSetService(session)
    return await svc.list_sets()


@router.post("", summary="创建评测集", status_code=201, response_model=EvalSetResp)
async def create_eval_set(
    data: EvalSetCreateReq,
    session: AsyncSession = Depends(get_session),
):
    svc = EvalSetService(session)
    return await svc.create_set(name=data.name, description=data.description)


@router.post("/upload", summary="上传文件创建/覆盖评测集", status_code=201)
async def upload_eval_set(
    file: UploadFile = File(..., description="xlsx 或 csv 文件"),
    name: str = Form(..., description="数据集名称，同名则覆盖"),
    description: Optional[str] = Form(default=None),
    session: AsyncSession = Depends(get_session),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    allowed = {".xlsx", ".xls", ".csv"}
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower()
    if suffix not in allowed:
        raise HTTPException(status_code=400, detail="仅支持 xlsx / xls / csv 格式")
    file_bytes = await file.read()
    if len(file_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件大小不能超过 10 MB")
    try:
        rows = EvalSetService._parse_file(file_bytes, file.filename)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"文件解析失败：{e}")
    svc = EvalSetService(session)
    es, added, overwritten = await svc.upload_set(
        name=name.strip(),
        description=description,
        rows=rows,
    )
    return {"success": True, "id": es.id, "name": es.name, "added": added, "overwritten": overwritten}


@router.delete("/{set_id}", summary="删除评测集")
async def delete_eval_set(set_id: int, session: AsyncSession = Depends(get_session)):
    svc = EvalSetService(session)
    ok = await svc.delete_set(set_id)
    if not ok:
        raise HTTPException(status_code=404, detail="评测集不存在")
    return {"success": True}


@router.get("/{set_id}/items", summary="题目列表（分页）", response_model=PaginatedItemsResp)
async def list_items(
    set_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    category: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    svc = EvalSetService(session)
    items, total = await svc.list_items(
        set_id=set_id, page=page, page_size=page_size,
        category=category, difficulty=difficulty,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/{set_id}/items/bulk", summary="批量导入题目")
async def bulk_add_items(
    set_id: int,
    data: BulkAddItemsReq,
    session: AsyncSession = Depends(get_session),
):
    svc = EvalSetService(session)
    added = await svc.bulk_add_items(
        set_id=set_id,
        items=[i.model_dump() for i in data.items],
    )
    return {"success": True, "added": added}


@router.post("/{set_id}/items/upload", summary="上传文件批量导入题目", status_code=200)
async def upload_items_to_set(
    set_id: int,
    file: UploadFile = File(..., description="xlsx 或 csv 文件"),
    session: AsyncSession = Depends(get_session),
):
    svc = EvalSetService(session)
    es = await svc.get_set(set_id)
    if not es:
        raise HTTPException(status_code=404, detail="评测集不存在")
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    allowed = {".xlsx", ".xls", ".csv"}
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower()
    if suffix not in allowed:
        raise HTTPException(status_code=400, detail="仅支持 xlsx / xls / csv 格式")
    file_bytes = await file.read()
    if len(file_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件大小不能超过 10 MB")
    try:
        rows = EvalSetService._parse_file(file_bytes, file.filename)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"文件解析失败：{e}")
    added = await svc.bulk_add_items(set_id, rows)
    return {"success": True, "added": added}


@router.delete("/{set_id}/items/{item_id}", summary="删除题目")
async def delete_item(
    set_id: int,
    item_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = EvalSetService(session)
    ok = await svc.delete_item(item_id)
    if not ok:
        raise HTTPException(status_code=404, detail="题目不存在")
    return {"success": True}


@router.put("/{set_id}/items/{item_id}/docs", summary="更新题目关联文档")
async def update_item_docs(
    set_id: int,
    item_id: int,
    data: UpdateItemDocsReq,
    session: AsyncSession = Depends(get_session),
):
    svc = EvalSetService(session)
    ok = await svc.update_item_docs(item_id, data.document_ids)
    if not ok:
        raise HTTPException(status_code=404, detail="题目不存在")
    return {"success": True}


@router.get("/{set_id}/filter-options", summary="获取评测集去重后的分类和难度列表")
async def get_filter_options(
    set_id: int,
    session: AsyncSession = Depends(get_session),
):
    svc = EvalSetService(session)
    cats, diffs = await svc.get_filter_options(set_id)
    return {"categories": cats, "difficulties": diffs}


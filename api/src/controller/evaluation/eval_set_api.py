"""
评估数据集 API
提供 EvalSet 和 EvalQuestion 的 CRUD，以及 CSV/Excel 导入导出接口。
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.schemas.evaluation.req.eval_set_req import EvalQuestionCreate, EvalQuestionUpdate, EvalSetCreate, EvalSetUpdate
from src.schemas.evaluation.resp.eval_set_resp import EvalQuestionInfo, EvalQuestionListResponse, EvalSetInfo, EvalSetListResponse
from src.services.evaluation.eval_set_service import EvalSetService

router = APIRouter(prefix="/eval-sets", tags=["EvalSet"])


# ── 模板下载（必须在 /{eval_set_id} 之前注册） ─────────────────────────────────

@router.get("/template/download")
async def download_template(session: AsyncSession = Depends(get_session)):
    service = EvalSetService(session)
    data = service.generate_template()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="eval_template.xlsx"'},
    )


# ── EvalSet CRUD ──────────────────────────────────────────────────────────────

@router.get("", response_model=EvalSetListResponse)
async def list_eval_sets(
    page: int = 1,
    page_size: int = 50,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    items, total = await service.list_sets(page, page_size)
    return {"items": items, "total": total}


@router.post("", response_model=EvalSetInfo)
async def create_eval_set(
    payload: EvalSetCreate,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    return await service.create_set(payload)


@router.get("/{eval_set_id}", response_model=EvalSetInfo)
async def get_eval_set(
    eval_set_id: int,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    info = await service.get_set_info(eval_set_id)
    if not info:
        raise HTTPException(status_code=404, detail="评估集不存在")
    return info


@router.put("/{eval_set_id}", response_model=EvalSetInfo)
async def update_eval_set(
    eval_set_id: int,
    payload: EvalSetUpdate,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    info = await service.update_set(eval_set_id, payload)
    if not info:
        raise HTTPException(status_code=404, detail="评估集不存在")
    return info


@router.delete("/{eval_set_id}")
async def delete_eval_set(
    eval_set_id: int,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    ok = await service.delete_set(eval_set_id)
    if not ok:
        raise HTTPException(status_code=404, detail="评估集不存在")
    return {"success": True}


# ── EvalQuestion CRUD ─────────────────────────────────────────────────────────

@router.get("/{eval_set_id}/questions", response_model=EvalQuestionListResponse)
async def list_questions(
    eval_set_id: int,
    page: int = 1,
    page_size: int = 100,
    category: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    if not await service.get_set(eval_set_id):
        raise HTTPException(status_code=404, detail="评估集不存在")
    rows, total = await service.list_questions(eval_set_id, page, page_size, category)
    return {
        "items": [EvalQuestionInfo.model_validate(r) for r in rows],
        "total": total,
    }


@router.get("/{eval_set_id}/categories")
async def list_eval_set_categories(
    eval_set_id: int,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    if not await service.get_set(eval_set_id):
        raise HTTPException(status_code=404, detail="璇勪及闆嗕笉瀛樺湪")
    return {"items": await service.list_categories(eval_set_id)}


@router.post("/{eval_set_id}/questions", response_model=EvalQuestionInfo)
async def create_question(
    eval_set_id: int,
    payload: EvalQuestionCreate,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    if not await service.get_set(eval_set_id):
        raise HTTPException(status_code=404, detail="评估集不存在")
    obj = await service.create_question(eval_set_id, payload)
    return EvalQuestionInfo.model_validate(obj)


@router.put("/{eval_set_id}/questions/{question_id}", response_model=EvalQuestionInfo)
async def update_question(
    eval_set_id: int,
    question_id: int,
    payload: EvalQuestionUpdate,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    obj = await service.update_question(eval_set_id, question_id, payload)
    if not obj:
        raise HTTPException(status_code=404, detail="题目不存在")
    return EvalQuestionInfo.model_validate(obj)


@router.delete("/{eval_set_id}/questions/{question_id}")
async def delete_question(
    eval_set_id: int,
    question_id: int,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    ok = await service.delete_question(eval_set_id, question_id)
    if not ok:
        raise HTTPException(status_code=404, detail="题目不存在")
    return {"success": True}


# ── 批量导入 ──────────────────────────────────────────────────────────────────

@router.post("/{eval_set_id}/import/csv")
async def import_csv(
    eval_set_id: int,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    if not await service.get_set(eval_set_id):
        raise HTTPException(status_code=404, detail="评估集不存在")
    content = await file.read()
    try:
        count, errors = await service.import_csv(eval_set_id, content)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"CSV 解析失败：{e}")
    return {"imported": count, "errors": errors}


@router.post("/{eval_set_id}/import/excel")
async def import_excel(
    eval_set_id: int,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    if not await service.get_set(eval_set_id):
        raise HTTPException(status_code=404, detail="评估集不存在")
    content = await file.read()
    try:
        count, errors = await service.import_excel(eval_set_id, content)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Excel 解析失败：{e}")
    return {"imported": count, "errors": errors}


@router.get("/{eval_set_id}/export/csv")
async def export_csv(
    eval_set_id: int,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    if not await service.get_set(eval_set_id):
        raise HTTPException(status_code=404, detail="评估集不存在")
    data = await service.export_csv(eval_set_id)
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8-sig",
        headers={"Content-Disposition": f'attachment; filename="eval_set_{eval_set_id}.csv"'},
    )


@router.get("/{eval_set_id}/export/excel")
async def export_excel(
    eval_set_id: int,
    session: AsyncSession = Depends(get_session),
):
    service = EvalSetService(session)
    if not await service.get_set(eval_set_id):
        raise HTTPException(status_code=404, detail="评估集不存在")
    data = await service.export_excel(eval_set_id)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="eval_set_{eval_set_id}.xlsx"'},
    )

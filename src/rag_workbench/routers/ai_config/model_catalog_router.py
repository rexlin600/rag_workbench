"""模型目录路由：对外提供厂商与模型元数据（含内置模型清单与图标）。"""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from rag_workbench.services.model_catalog import get_model_catalog_service
from rag_workbench.services.model_catalog.catalog_service import normalize_model_type

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/models", tags=["模型目录"])


@router.get("/providers", summary="获取模型厂商列表（含内置模型目录）")
async def list_model_providers(
    model_type: Optional[str] = Query(None, description="按模型类型过滤: chat / embedding / rerank"),
):
    """返回厂商定义与目录模型，前端据此渲染「服务商 → 模型」级联选择。

    每个厂商自带默认 Base URL、官方平台地址、认证方式、默认环境变量名与
    目录模型清单（上下文窗口 / 最大输出 / 视觉与思考能力 / 向量维度 / 文档出处）。
    """
    svc = get_model_catalog_service()
    if model_type and not normalize_model_type(model_type):
        raise HTTPException(status_code=400, detail=f"未知模型类型: {model_type}")
    data = svc.list_providers(model_type)
    return {"success": True, "data": data}


@router.get("/providers/{provider_id}/icon", summary="获取厂商图标（SVG）")
async def get_provider_icon(provider_id: str):
    svc = get_model_catalog_service()
    provider = svc.get_provider(provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="厂商不存在")
    icon_path = svc.data_dir / "icons" / f"{provider['value']}.svg"
    if not icon_path.is_file():
        raise HTTPException(status_code=404, detail="图标不存在")
    content = icon_path.read_bytes()
    return Response(
        content=content,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )

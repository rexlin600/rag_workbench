"""问答流程路由：当前生效/指定预设的链路拓扑只读预览（配置态）。"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa import api as qa_api
from foundation.domains.qa.api import QaFlowResponse
from foundation.infra.database import get_session
from server.routers.qa._common import translate_qa_errors

router = APIRouter(prefix="/qa", tags=["qa"])

_404 = {"404": {"description": "问答预设不存在"}}
_422 = {"422": {"description": "校验失败"}}


@router.get(
    "/flow",
    response_model=QaFlowResponse,
    operation_id="getQaFlow",
    summary="问答流程拓扑（配置态）",
    description=(
        "按当前生效预设（is_current && enabled，缺省）或指定预设 id 解析问答链路，"
        "返回可直接渲染的 nodes/edges/groups（含每节点模型/提示词/参数徽标与灰显原因）、"
        "检索模式双口径与真实执行计划。配置意图视角：图路径可用性执行时按知识库产物复核。"
    ),
    responses={**_404, **_422},
)
async def get_qa_flow(
    preset_id: int | None = None,
    db: AsyncSession = Depends(get_session),
) -> dict:
    with translate_qa_errors():
        return await qa_api.build_qa_flow(db, preset_id)

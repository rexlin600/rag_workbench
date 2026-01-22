from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.database import get_session
from src.core.logging import setup_logger
from src.schemas.document.collection import CollectionCreate
from src.services.workflow.collection_func_service import CollectionFuncService
from src.core.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/collections-func", tags=["集合功能调试"])

@router.post("/{provider}/{vector_db_name}", summary="新增集合")
@log_api_call
async def create_collection(
    provider: str,
    vector_db_name: str,
    data: CollectionCreate,
    session: AsyncSession = Depends(get_session)
):
    """
    在指定向量数据库中新增一个集合（功能调试）
    """
    try:
        service = CollectionFuncService(session)
        # 从 parameters 中提取 index_type
        index_type = data.parameters.get("index_type")
        result = await service.create_collection(provider, vector_db_name, data, index_type=index_type)
        return {"success": True, "data": result, "message": "集合创建成功"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"创建集合失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")

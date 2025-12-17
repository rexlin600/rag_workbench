"""
文档加载功能 API 路由
"""

import json
import shutil
import traceback
from typing import Dict, Any, Optional
from pathlib import Path
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query, Depends
from sqlalchemy.orm import Session
from app.config import TEMP_DIR, get_db
from app.services.function import LoadingService
from app.utils.logger import setup_logger

logger = setup_logger(__name__)

router = APIRouter()
loading_service = LoadingService()


@router.post("/function/load/document")
async def load_document(
    file: UploadFile = File(...),
    loader_id: str = Form(...),
    splitter_id: str = Form(...),
    splitter_params: str = Form(default="{}"),
    loader_params: str = Form(default="{}"),
    db: Session = Depends(get_db),
):
    """
    加载文档

    Args:
        file: 上传的文件
        loader_id: 加载器ID
        splitter_id: 切分策略ID
        splitter_params: 切分策略参数（JSON字符串，可选）
        loader_params: 加载器参数（JSON字符串，可选）
        db: 数据库会话

    Returns:
        Dict[str, Any]: 加载结果
    """
    try:
        # 1. 验证文件
        if not file.filename:
            raise ValueError("文件名不能为空")

        # 2. 解析切分策略参数
        try:
            splitter_params_dict = (
                json.loads(splitter_params) if splitter_params else {}
            )
        except json.JSONDecodeError as e:
            logger.warning(f"JSON解析错误: {e}, splitter_params: {splitter_params}")
            splitter_params_dict = {}

        # 3. 解析加载器参数
        try:
            loader_params_dict = json.loads(loader_params) if loader_params else {}
        except json.JSONDecodeError as e:
            logger.warning(f"JSON解析错误: {e}, loader_params: {loader_params}")
            loader_params_dict = {}

        # 4. 保存上传的文件到临时目录
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
        temp_file_path = TEMP_DIR / file.filename

        logger.info(f"保存文件到: {temp_file_path}")
        with open(temp_file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        logger.info(f"文件保存成功，大小: {temp_file_path.stat().st_size} bytes")

        try:
            # 5. 调用加载服务
            logger.info(
                f"调用加载服务: loader_id={loader_id}, splitter_id={splitter_id}, "
                f"splitter_params={splitter_params_dict}, loader_params={loader_params_dict}"
            )
            result = loading_service.load_document(
                file_path=str(temp_file_path),
                loader_id=loader_id,
                splitter_id=splitter_id,
                splitter_params=splitter_params_dict,
                loader_params=loader_params_dict,
                db=db,
            )
            logger.info(f"加载成功，生成 {len(result.get('chunks', []))} 个块")

            return {
                "success": True,
                "data": result,
            }
        finally:
            # 5. 清理临时文件
            if temp_file_path.exists():
                temp_file_path.unlink()
                logger.debug(f"已清理临时文件: {temp_file_path}")

    except ValueError as e:
        error_detail = f"参数错误: {str(e)}\n{traceback.format_exc()}"
        logger.error(f"ValueError: {error_detail}")
        raise HTTPException(status_code=400, detail=str(e))
    except ImportError as e:
        error_detail = f"缺少依赖库: {str(e)}\n{traceback.format_exc()}"
        logger.error(f"ImportError: {error_detail}")
        raise HTTPException(status_code=500, detail=f"缺少依赖库: {str(e)}")
    except Exception as e:
        error_detail = f"加载失败: {str(e)}\n{traceback.format_exc()}"
        logger.error(f"Exception: {error_detail}")
        raise HTTPException(status_code=500, detail=f"加载失败: {str(e)}")


@router.get("/function/load/loaders")
async def get_file_type_loaders(
    file_type: Optional[str] = Query(None, alias="file_type"),
    include_disabled: bool = Query(False, alias="include_disabled"),
    db: Session = Depends(get_db),
):
    """
    根据文件类型获取加载器列表

    Args:
        file_type: 文件类型（可选），如果提供则只返回该文件类型的加载器
        include_disabled: 是否包含禁用的加载器
        db: 数据库会话

    Returns:
        Dict[str, Any]: 加载器列表
    """
    try:
        result = loading_service.get_file_type_loaders(file_type, include_disabled, db)
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"获取加载器列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

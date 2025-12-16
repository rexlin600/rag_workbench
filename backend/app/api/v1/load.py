"""
文档加载 API 路由
"""

import json
import shutil
import traceback
from typing import Dict, Any, Optional
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query, UploadFile, File, Form
from app.config import LOAD_DIR, TEMP_DIR
from app.utils.file_utils import get_file_list
from app.services.loading_service import LoadingService

router = APIRouter()
loading_service = LoadingService()


@router.post("/load/document")
async def load_document(
    file: UploadFile = File(...),
    loader_id: str = Form(...),
    splitter_id: str = Form(...),
    splitter_params: str = Form(default="{}"),
):
    """
    加载文档

    Args:
        file: 上传的文件
        loader_id: 加载器ID
        splitter_id: 切分策略ID
        splitter_params: 切分策略参数（JSON字符串，可选）

    Returns:
        Dict[str, Any]: 加载结果
    """
    try:
        # 1. 验证文件
        if not file.filename:
            raise ValueError("文件名不能为空")

        # 2. 解析切分策略参数
        try:
            params_dict = json.loads(splitter_params) if splitter_params else {}
        except json.JSONDecodeError as e:
            print(f"JSON解析错误: {e}, splitter_params: {splitter_params}")
            params_dict = {}

        # 3. 保存上传的文件到临时目录
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
        temp_file_path = TEMP_DIR / file.filename

        print(f"保存文件到: {temp_file_path}")
        with open(temp_file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        print(f"文件保存成功，大小: {temp_file_path.stat().st_size} bytes")

        try:
            # 4. 调用加载服务
            print(
                f"调用加载服务: loader_id={loader_id}, splitter_id={splitter_id}, params={params_dict}"
            )
            result = loading_service.load_document(
                file_path=str(temp_file_path),
                loader_id=loader_id,
                splitter_id=splitter_id,
                splitter_params=params_dict,
            )
            print(f"加载成功，生成 {len(result.get('chunks', []))} 个块")

            return {
                "success": True,
                "data": result,
            }
        finally:
            # 4. 清理临时文件
            if temp_file_path.exists():
                temp_file_path.unlink()

    except ValueError as e:
        error_detail = f"参数错误: {str(e)}\n{traceback.format_exc()}"
        print(f"ValueError: {error_detail}")
        raise HTTPException(status_code=400, detail=str(e))
    except ImportError as e:
        error_detail = f"缺少依赖库: {str(e)}\n{traceback.format_exc()}"
        print(f"ImportError: {error_detail}")
        raise HTTPException(status_code=500, detail=f"缺少依赖库: {str(e)}")
    except Exception as e:
        error_detail = f"加载失败: {str(e)}\n{traceback.format_exc()}"
        print(f"Exception: {error_detail}")
        raise HTTPException(status_code=500, detail=f"加载失败: {str(e)}")


@router.get("/load/files")
async def get_loaded_files(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=1000)
):
    """获取已加载的文件列表（分页）"""
    try:
        return get_file_list(LOAD_DIR, "*.json", page, page_size)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/load/file/{file_name}")
async def get_loaded_file(file_name: str):
    """获取已加载文件的完整内容"""
    try:
        from app.utils.file_utils import read_json_file

        file_path = LOAD_DIR / file_name
        if not file_path.exists():
            raise HTTPException(status_code=404, detail=f"文件不存在: {file_name}")

        if not file_path.suffix == ".json":
            raise HTTPException(status_code=400, detail="只能查看JSON文件")

        data = read_json_file(file_path)

        return {
            "success": True,
            "data": data,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"读取文件失败: {str(e)}")


@router.delete("/load/file/{file_name}")
async def delete_loaded_file(file_name: str):
    """删除已加载的文件"""
    try:
        file_path = LOAD_DIR / file_name
        if not file_path.exists():
            raise HTTPException(status_code=404, detail=f"文件不存在: {file_name}")

        if not file_path.suffix == ".json":
            raise HTTPException(status_code=400, detail="只能删除JSON文件")

        # 删除文件
        file_path.unlink()

        return {
            "success": True,
            "message": f"文件 {file_name} 已删除",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除文件失败: {str(e)}")

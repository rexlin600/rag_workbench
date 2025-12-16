"""
配置管理 API 路由
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Body, Query
from app.api.deps import get_config_service

router = APIRouter()
config_handler = get_config_service()


# ==================== 查询接口 ====================


@router.get("/config/document-types")
async def get_document_types(
    include_disabled: bool = Query(False, alias="include_disabled")
):
    """获取文档类型配置"""
    try:
        return config_handler.get_document_types(include_disabled)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config/parsing-tools")
async def get_parsing_tools(
    file_type: Optional[str] = Query(None, alias="file_type"),
    include_disabled: bool = Query(False, alias="include_disabled"),
):
    """获取文档解析工具配置"""
    try:
        return config_handler.get_parsing_tools(file_type, include_disabled)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config/chunking-strategies")
async def get_chunking_strategies(
    include_disabled: bool = Query(False, alias="include_disabled")
):
    """获取文档分片策略配置"""
    try:
        return config_handler.get_chunking_strategies(include_disabled)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config/embedding-models")
async def get_embedding_models(
    provider: Optional[str] = Query(None),
    include_disabled: bool = Query(False, alias="include_disabled"),
):
    """获取嵌入模型配置"""
    try:
        return config_handler.get_embedding_models(provider, include_disabled)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config/rerank-models")
async def get_rerank_models(
    provider: Optional[str] = Query(None),
    include_disabled: bool = Query(False, alias="include_disabled"),
):
    """获取重排序模型配置"""
    try:
        return config_handler.get_rerank_models(provider, include_disabled)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config/vector-databases")
async def get_vector_databases(
    include_disabled: bool = Query(False, alias="include_disabled")
):
    """获取向量数据库配置"""
    try:
        return config_handler.get_vector_databases(include_disabled)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config/loading-config")
async def get_loading_config(
    include_disabled: bool = Query(False, alias="include_disabled")
):
    """获取文档加载配置"""
    try:
        return config_handler.get_loading_config(include_disabled)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config/file-type-loaders")
async def get_file_type_loaders(
    file_type: Optional[str] = Query(None, alias="file_type"),
    include_disabled: bool = Query(False, alias="include_disabled"),
):
    """获取文件类型的可用加载器列表"""
    try:
        return config_handler.get_file_type_loaders(file_type, include_disabled)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config/file-type-splitters")
async def get_file_type_splitters(
    file_type: Optional[str] = Query(None, alias="file_type"),
    loader_id: Optional[str] = Query(None, alias="loader_id"),
    include_disabled: bool = Query(False, alias="include_disabled"),
):
    """获取文件类型的可用切分器列表"""
    try:
        return config_handler.get_file_type_splitters(
            file_type, loader_id, include_disabled
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 启用/禁用接口 ====================


@router.post("/config/document-types/enable")
async def enable_document_type(data: Dict[str, Any] = Body(...)):
    """启用文档类型（已废弃，保留兼容性）"""
    result = config_handler.get_document_types(include_disabled=True)
    return {
        "success": True,
        "data": result,
        "message": "文档类型现在由加载器决定，无法单独启用/禁用。请通过启用/禁用加载器来控制文档类型的可用性。",
    }


@router.post("/config/document-types/disable")
async def disable_document_type(data: Dict[str, Any] = Body(...)):
    """禁用文档类型（已废弃，保留兼容性）"""
    result = config_handler.get_document_types(include_disabled=True)
    return {
        "success": True,
        "data": result,
        "message": "文档类型现在由加载器决定，无法单独启用/禁用。请通过启用/禁用加载器来控制文档类型的可用性。",
    }


@router.post("/config/parsing-tools/enable")
async def enable_parsing_tool(data: Dict[str, Any] = Body(...)):
    """启用解析工具"""
    try:
        if not data.get("file_type") or not data.get("tool_name"):
            raise HTTPException(
                status_code=400, detail="缺少必要参数: file_type, tool_name"
            )
        result = config_handler.enable_parsing_tool(
            data.get("file_type"), data.get("tool_name")
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/parsing-tools/disable")
async def disable_parsing_tool(data: Dict[str, Any] = Body(...)):
    """禁用解析工具"""
    try:
        if not data.get("file_type") or not data.get("tool_name"):
            raise HTTPException(
                status_code=400, detail="缺少必要参数: file_type, tool_name"
            )
        result = config_handler.disable_parsing_tool(
            data.get("file_type"), data.get("tool_name")
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/chunking-strategies/enable")
async def enable_chunking_strategy(data: Dict[str, Any] = Body(...)):
    """
    启用分片策略

    支持参数：
    - strategy_id: 策略ID（新格式，推荐使用）
    - strategy_name: 策略名称（旧格式，向后兼容）
    """
    try:
        strategy_id = data.get("strategy_id") or data.get("strategy_name")
        if not strategy_id:
            raise HTTPException(
                status_code=400, detail="缺少必要参数: strategy_id 或 strategy_name"
            )
        result = config_handler.enable_chunking_strategy(strategy_id)
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/chunking-strategies/disable")
async def disable_chunking_strategy(data: Dict[str, Any] = Body(...)):
    """
    禁用分片策略

    支持参数：
    - strategy_id: 策略ID（新格式，推荐使用）
    - strategy_name: 策略名称（旧格式，向后兼容）
    """
    try:
        strategy_id = data.get("strategy_id") or data.get("strategy_name")
        if not strategy_id:
            raise HTTPException(
                status_code=400, detail="缺少必要参数: strategy_id 或 strategy_name"
            )
        result = config_handler.disable_chunking_strategy(strategy_id)
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/embedding-models/enable")
async def enable_embedding_model(data: Dict[str, Any] = Body(...)):
    """启用嵌入模型"""
    try:
        if not data.get("provider") or not data.get("model_name"):
            raise HTTPException(
                status_code=400, detail="缺少必要参数: provider, model_name"
            )
        result = config_handler.enable_embedding_model(
            data.get("provider"), data.get("model_name")
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/embedding-models/disable")
async def disable_embedding_model(data: Dict[str, Any] = Body(...)):
    """禁用嵌入模型"""
    try:
        if not data.get("provider") or not data.get("model_name"):
            raise HTTPException(
                status_code=400, detail="缺少必要参数: provider, model_name"
            )
        result = config_handler.disable_embedding_model(
            data.get("provider"), data.get("model_name")
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/rerank-models/enable")
async def enable_rerank_model(data: Dict[str, Any] = Body(...)):
    """启用重排序模型"""
    try:
        if not data.get("provider") or not data.get("model_name"):
            raise HTTPException(
                status_code=400, detail="缺少必要参数: provider, model_name"
            )
        result = config_handler.enable_rerank_model(
            data.get("provider"), data.get("model_name")
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/rerank-models/disable")
async def disable_rerank_model(data: Dict[str, Any] = Body(...)):
    """禁用重排序模型"""
    try:
        if not data.get("provider") or not data.get("model_name"):
            raise HTTPException(
                status_code=400, detail="缺少必要参数: provider, model_name"
            )
        result = config_handler.disable_rerank_model(
            data.get("provider"), data.get("model_name")
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/vector-databases/enable")
async def enable_vector_database(data: Dict[str, Any] = Body(...)):
    """启用向量数据库"""
    try:
        if not data.get("db_name"):
            raise HTTPException(status_code=400, detail="缺少必要参数: db_name")
        result = config_handler.enable_vector_database(data.get("db_name"))
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/vector-databases/disable")
async def disable_vector_database(data: Dict[str, Any] = Body(...)):
    """禁用向量数据库"""
    try:
        if not data.get("db_name"):
            raise HTTPException(status_code=400, detail="缺少必要参数: db_name")
        result = config_handler.disable_vector_database(data.get("db_name"))
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/loading-config/loaders/enable")
async def enable_loader(data: Dict[str, Any] = Body(...)):
    """启用加载器"""
    try:
        if not data.get("loader_name"):
            raise HTTPException(status_code=400, detail="缺少必要参数: loader_name")
        result = config_handler.enable_loader(
            data.get("loader_name"),
            data.get("file_type"),  # 可选参数
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/loading-config/loaders/disable")
async def disable_loader(data: Dict[str, Any] = Body(...)):
    """禁用加载器"""
    try:
        if not data.get("loader_name"):
            raise HTTPException(status_code=400, detail="缺少必要参数: loader_name")
        result = config_handler.disable_loader(
            data.get("loader_name"),
            data.get("file_type"),  # 可选参数
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/loading-config/loaders/params")
async def update_loader_params(data: Dict[str, Any] = Body(...)):
    """更新加载器参数"""
    try:
        if not data.get("loader_name"):
            raise HTTPException(status_code=400, detail="缺少必要参数: loader_name")
        if data.get("loader_params") is None:
            raise HTTPException(status_code=400, detail="缺少必要参数: loader_params")
        if not isinstance(data.get("loader_params"), dict):
            raise HTTPException(status_code=400, detail="loader_params 必须是字典类型")
        result = config_handler.update_loader_params(
            data.get("loader_name"),
            data.get("loader_params", {}),
            data.get("file_type"),  # 可选参数
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/loading-config/splitters/params")
async def update_splitter_params(data: Dict[str, Any] = Body(...)):
    """更新切分器参数"""
    try:
        if not data.get("splitter_id"):
            raise HTTPException(status_code=400, detail="缺少必要参数: splitter_id")
        if data.get("splitter_params") is None:
            raise HTTPException(status_code=400, detail="缺少必要参数: splitter_params")
        if not isinstance(data.get("splitter_params"), dict):
            raise HTTPException(
                status_code=400, detail="splitter_params 必须是字典类型"
            )
        result = config_handler.update_splitter_params(
            data.get("splitter_id"),
            data.get("splitter_params", {}),
            data.get("file_type"),  # 可选参数
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/loading-config/loaders/chunking-params")
async def update_loader_chunking_params(data: Dict[str, Any] = Body(...)):
    """更新加载器对特定文件类型的分块策略参数（已废弃，请使用 /splitters/params）"""
    try:
        if not data.get("loader_name") or not data.get("file_type"):
            raise HTTPException(
                status_code=400, detail="缺少必要参数: loader_name, file_type"
            )
        if data.get("chunking_params") is None:
            raise HTTPException(status_code=400, detail="缺少必要参数: chunking_params")
        if not isinstance(data.get("chunking_params"), dict):
            raise HTTPException(
                status_code=400, detail="chunking_params 必须是字典类型"
            )
        result = config_handler.update_loader_chunking_params(
            data.get("loader_name"),
            data.get("file_type"),
            data.get("chunking_params", {}),
            data.get("splitter_id"),  # 可选的切分器 ID
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/loading-config/initial-chunking-strategies/enable")
async def enable_initial_chunking_strategy(data: Dict[str, Any] = Body(...)):
    """启用初始分块策略"""
    try:
        if not data.get("strategy_name"):
            raise HTTPException(status_code=400, detail="缺少必要参数: strategy_name")
        result = config_handler.enable_initial_chunking_strategy(
            data.get("strategy_name")
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/config/loading-config/initial-chunking-strategies/disable")
async def disable_initial_chunking_strategy(data: Dict[str, Any] = Body(...)):
    """禁用初始分块策略"""
    try:
        if not data.get("strategy_name"):
            raise HTTPException(status_code=400, detail="缺少必要参数: strategy_name")
        result = config_handler.disable_initial_chunking_strategy(
            data.get("strategy_name")
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
